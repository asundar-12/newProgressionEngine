from uuid import UUID
from .base import ProgressionRule, SessionData, Recommendation, StructuredReasoning, EvidencePoint


class DoubleProgressionRule(ProgressionRule):
    """
    Two-phase progression: first increase reps within a range, then increase weight.
    When the user hits the top of the rep range across all sets, bump weight and
    reset target reps to the bottom of the range.

    Example: 3×8-12 at 100 lbs
      - Session 1: 3×8  → add reps next session
      - Session 4: 3×12 → increase to 105 lbs, target 3×8 again
      - If 2 consecutive sessions can't hit min_reps → reduce weight

    Best for: intermediates who need volume before intensity progression.
    """

    def __init__(self, min_reps: int = 8, max_reps: int = 12, weight_increment: float = 5.0):
        if max_reps <= min_reps:
            raise ValueError("max_reps must be greater than min_reps")
        self.min_reps = min_reps
        self.max_reps = max_reps
        self.weight_increment = weight_increment

    def evaluate(self, exercise_id: UUID, user_id: UUID, history: list[SessionData]) -> Recommendation:
        if not history:
            return self._make_recommendation(
                exercise_id, user_id,
                "No history found. Log your first session to get recommendations.",
                StructuredReasoning(
                    rule_name="double_progression",
                    trigger_condition="no_history",
                    current_weight=0.0,
                    recommended_weight=None,
                    confidence=0.0,
                    evidence=[],
                ),
            )

        last_session = history[-1]
        current_weight = max(s.weight for s in last_session.sets)
        evidence = self._build_evidence(history[-3:])

        all_sets_at_max = all(s.reps >= self.max_reps for s in last_session.sets)
        all_sets_above_min = all(s.reps >= self.min_reps for s in last_session.sets)
        avg_reps = sum(s.reps for s in last_session.sets) / len(last_session.sets)

        # Check for 2 consecutive sessions below min_reps
        if len(history) >= 2:
            prev_session = history[-2]
            last_below_min = not all(s.reps >= self.min_reps for s in last_session.sets)
            prev_below_min = not all(s.reps >= self.min_reps for s in prev_session.sets)
            if last_below_min and prev_below_min:
                reduced_weight = self._reduce_weight(current_weight, self.weight_increment)
                action = "Reduce to" if reduced_weight < current_weight else "Maintain"
                return self._make_recommendation(
                    exercise_id, user_id,
                    f"{action} {reduced_weight} lbs. Unable to complete minimum reps two sessions in a row.",
                    StructuredReasoning(
                        rule_name="double_progression",
                        trigger_condition="consecutive_min_rep_failures",
                        current_weight=current_weight,
                        recommended_weight=reduced_weight,
                        confidence=0.9,
                        evidence=evidence,
                        extra={"min_reps": self.min_reps, "max_reps": self.max_reps, "avg_reps": avg_reps},
                    ),
                )

        if all_sets_at_max:
            new_weight = current_weight + self.weight_increment
            return self._make_recommendation(
                exercise_id, user_id,
                f"Increase to {new_weight} lbs and target {self.min_reps} reps per set.",
                StructuredReasoning(
                    rule_name="double_progression",
                    trigger_condition="max_reps_reached",
                    current_weight=current_weight,
                    recommended_weight=new_weight,
                    confidence=0.95,
                    evidence=evidence,
                    extra={
                        "min_reps": self.min_reps,
                        "max_reps": self.max_reps,
                        "avg_reps": avg_reps,
                        "weight_increment": self.weight_increment,
                    },
                ),
            )

        if all_sets_above_min:
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs and add reps. Target {self.max_reps} reps per set.",
                StructuredReasoning(
                    rule_name="double_progression",
                    trigger_condition="within_rep_range",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=0.9,
                    evidence=evidence,
                    extra={"min_reps": self.min_reps, "max_reps": self.max_reps, "avg_reps": avg_reps},
                ),
            )

        return self._make_recommendation(
            exercise_id, user_id,
            f"Maintain {current_weight} lbs. Focus on hitting {self.min_reps} reps on all sets.",
            StructuredReasoning(
                rule_name="double_progression",
                trigger_condition="below_min_reps",
                current_weight=current_weight,
                recommended_weight=current_weight,
                confidence=0.75,
                evidence=evidence,
                extra={"min_reps": self.min_reps, "max_reps": self.max_reps, "avg_reps": avg_reps},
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
