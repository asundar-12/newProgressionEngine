from uuid import UUID
from .base import ProgressionRule, SessionData, Recommendation, StructuredReasoning, EvidencePoint


class LinearProgressionRule(ProgressionRule):
    """
    Simplest progression rule: add weight every session if all prescribed
    sets and reps were completed. If the user fails twice in a row, hold weight.

    Best for: beginners who can add weight session-to-session.
    """

    def __init__(self, weight_increment: float = 5.0, required_sets: int = 3, required_reps: int = 5):
        self.weight_increment = weight_increment
        self.required_sets = required_sets
        self.required_reps = required_reps

    def evaluate(self, exercise_id: UUID, user_id: UUID, history: list[SessionData]) -> Recommendation:
        if not history:
            return self._make_recommendation(
                exercise_id, user_id,
                "No history found. Log your first session to get recommendations.",
                StructuredReasoning(
                    rule_name="linear",
                    trigger_condition="no_history",
                    current_weight=0.0,
                    recommended_weight=None,
                    confidence=0.0,
                    evidence=[],
                ),
            )

        last_session = history[-1]
        current_weight = max(s.weight for s in last_session.sets)

        completed_last = self._completed_prescribed(last_session)
        evidence = self._build_evidence(history[-3:])  # last 3 sessions as context

        # Check for two consecutive failures
        if len(history) >= 2:
            prev_session = history[-2]
            completed_prev = self._completed_prescribed(prev_session)
            if not completed_last and not completed_prev:
                return self._make_recommendation(
                    exercise_id, user_id,
                    f"Maintain {current_weight} lbs. Failed prescribed work two sessions in a row.",
                    StructuredReasoning(
                        rule_name="linear",
                        trigger_condition="consecutive_failures",
                        current_weight=current_weight,
                        recommended_weight=current_weight,
                        confidence=0.9,
                        evidence=evidence,
                        extra={"required_sets": self.required_sets, "required_reps": self.required_reps},
                    ),
                )

        if completed_last:
            new_weight = current_weight + self.weight_increment
            return self._make_recommendation(
                exercise_id, user_id,
                f"Increase to {new_weight} lbs next session.",
                StructuredReasoning(
                    rule_name="linear",
                    trigger_condition="all_sets_completed",
                    current_weight=current_weight,
                    recommended_weight=new_weight,
                    confidence=0.95,
                    evidence=evidence,
                    extra={
                        "weight_increment": self.weight_increment,
                        "required_sets": self.required_sets,
                        "required_reps": self.required_reps,
                    },
                ),
            )
        else:
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs. Complete all prescribed sets and reps first.",
                StructuredReasoning(
                    rule_name="linear",
                    trigger_condition="incomplete_sets",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=0.85,
                    evidence=evidence,
                    extra={"required_sets": self.required_sets, "required_reps": self.required_reps},
                ),
            )

    def _completed_prescribed(self, session: SessionData) -> bool:
        """Returns True if the user hit or exceeded the required sets × reps."""
        completed = sum(1 for s in session.sets if s.reps >= self.required_reps)
        return completed >= self.required_sets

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
