from typing import Optional
from uuid import UUID
from .base import ProgressionRule, SessionData, Recommendation, StructuredReasoning, EvidencePoint


class StepLoadingRule(ProgressionRule):
    """
    Patience-based progression: hold the same weight for N sessions before increasing.
    Counts consecutive successful sessions at current weight. The count resets if the
    weight changes or a session misses the prescribed work.

    A session is successful when all prescribed work is done: by default one top set of
    `required_reps`, with every other working or back-off set logged also reaching its
    reps. Warm-ups are ignored. See ProgressionRule._missed_work.

    Example with hold_sessions=3:
      - Session 1 @ 100 lbs ✓ → count=1
      - Session 2 @ 100 lbs ✓ → count=2
      - Session 3 @ 100 lbs ✓ → count=3, increase to 105 lbs
      - (if session 3 had missed reps → count=0, hold period is extended)

    Best for: advanced lifters with high recovery demands who need full adaptation
    before each load jump.
    """

    def __init__(
        self,
        hold_sessions: int = 3,
        weight_increment: float = 5.0,
        required_sets: int = 1,
        required_reps: int = 5,
        backoff_sets: int = 0,
        backoff_reps: Optional[int] = None,
    ):
        self.hold_sessions = hold_sessions
        self.weight_increment = weight_increment
        self.required_sets = required_sets
        self.required_reps = required_reps
        self.backoff_sets = backoff_sets
        self.backoff_reps = required_reps if backoff_reps is None else backoff_reps

    def evaluate(self, exercise_id: UUID, user_id: UUID, history: list[SessionData]) -> Recommendation:
        if not history:
            return self._make_recommendation(
                exercise_id, user_id,
                "No history found. Log your first session to get recommendations.",
                StructuredReasoning(
                    rule_name="step_loading",
                    trigger_condition="no_history",
                    current_weight=0.0,
                    recommended_weight=None,
                    confidence=0.0,
                    evidence=[],
                ),
            )

        last_session = history[-1]
        current_weight = max(s.weight for s in last_session.sets)

        # Walk backwards through history, stopping when the weight changes.
        # sessions_at_weight counts every session at this weight; consecutive_count
        # counts only the unbroken run of successful ones ending at the last session.
        sessions_at_weight = 0
        consecutive_count = 0
        streak_unbroken = True
        for session in reversed(history):
            if max(s.weight for s in session.sets) != current_weight:
                break
            sessions_at_weight += 1
            missed = self._missed_work(
                session, current_weight,
                self.required_sets, self.required_reps, self.backoff_sets, self.backoff_reps,
            )
            streak_unbroken = streak_unbroken and missed is None
            if streak_unbroken:
                consecutive_count += 1

        evidence = self._build_evidence(history[-self.hold_sessions:])
        sessions_remaining = max(0, self.hold_sessions - consecutive_count)
        sessions_text = f"{sessions_remaining} more successful session{'' if sessions_remaining == 1 else 's'}"

        extra = {
            "hold_sessions": self.hold_sessions,
            "consecutive_count": consecutive_count,
            "sessions_at_weight": sessions_at_weight,
            "sessions_remaining": sessions_remaining,
            "required_sets": self.required_sets,
            "required_reps": self.required_reps,
            "backoff_sets": self.backoff_sets,
            "backoff_reps": self.backoff_reps,
        }

        if consecutive_count >= self.hold_sessions:
            new_weight = current_weight + self.weight_increment
            return self._make_recommendation(
                exercise_id, user_id,
                f"Increase to {new_weight} lbs. Completed {self.hold_sessions} sessions at {current_weight} lbs.",
                StructuredReasoning(
                    rule_name="step_loading",
                    trigger_condition="hold_period_complete",
                    current_weight=current_weight,
                    recommended_weight=new_weight,
                    confidence=0.95,
                    evidence=evidence,
                    extra=extra,
                ),
            )

        # Enough sessions at this weight, but missed work broke the successful run
        if sessions_at_weight >= self.hold_sessions:
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs. You missed some planned work, so you need "
                f"{sessions_text} in a row before adding weight.",
                StructuredReasoning(
                    rule_name="step_loading",
                    trigger_condition="hold_period_extended",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=0.9,
                    evidence=evidence,
                    extra=extra,
                ),
            )

        return self._make_recommendation(
            exercise_id, user_id,
            f"Maintain {current_weight} lbs. You need {sessions_text} at this weight before adding more.",
            StructuredReasoning(
                rule_name="step_loading",
                trigger_condition="within_hold_period",
                current_weight=current_weight,
                recommended_weight=current_weight,
                confidence=0.95,
                evidence=evidence,
                extra=extra,
            ),
        )

    def _build_evidence(self, sessions: list[SessionData]) -> list[EvidencePoint]:
        points = []
        for session in sessions:
            for s in session.sets:
                points.append(EvidencePoint(
                    session_id=session.session_id,
                    date=session.date,
                    weight=s.weight,
                    reps=s.reps,
                    rpe=s.rpe,
                    set_number=s.set_number,
                ))
        return points
