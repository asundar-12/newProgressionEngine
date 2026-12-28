import math
from typing import Optional
from uuid import UUID
from .base import ProgressionRule, SessionData, Recommendation, StructuredReasoning, EvidencePoint


class RPEBasedRule(ProgressionRule):
    """
    Autoregulation: adjust weight based on how hard the working sets feel (RPE).
    Looks at RPE drift over the most recent N sessions. A session's RPE is the average
    of its working sets (those at its top weight), so easy warm-ups don't dilute it.

    Checked in this order (default thresholds shown):
    1. RPE missing on any set in the window → no recommendation generated
    2. Avg RPE ABOVE target by ≥1.5 points over 2+ sessions → reduce weight by 5%
    3. Prescribed work missed in the latest session → hold, however easy it felt
    4. Avg RPE BELOW target by ≥1 point → increase weight (too easy)
    5. Avg RPE ABOVE target by ≥1 point → hold weight (too hard)
    6. Otherwise → hold weight (on target)

    Weight only changes if the latest session is also ≥1 point off target. Otherwise
    older sessions, often at a different weight, could force a change that the most
    recent session no longer supports.

    Size of an increase:
        points below target × weight_increment,
        limited to the lesser of 2 × weight_increment and 5% of the current weight,
        then rounded DOWN to equipment_increment. If nothing fits, hold.
    "Points below target" is the smaller of the window average and the latest session.

    Size of a reduction: 5% of the current weight, rounded to the nearest
    equipment_increment (ties go lighter), and at least one equipment increment.

    Prescribed work defaults to one top set. See ProgressionRule._missed_work.

    RPE scale: 1 (trivially easy) → 10 (max effort, nothing left in the tank)
    Target RPE 8 means "2 reps left in the tank"

    Best for: advanced lifters who can accurately self-assess effort.
    """

    def __init__(
        self,
        target_rpe: float = 8.0,
        weight_increment: float = 5.0,
        session_window: int = 3,
        required_sets: int = 1,
        required_reps: int = 5,
        backoff_sets: int = 0,
        backoff_reps: Optional[int] = None,
        equipment_increment: float = 5.0,
        max_increase_multiplier: float = 2.0,
        max_increase_percent: float = 5.0,
        reduction_percent: float = 5.0,
        drift_threshold: float = 1.0,
        reduce_threshold: float = 1.5,
        min_sessions_to_reduce: int = 2,
    ):
        """
        weight_increment        — weight added per RPE point below target
        equipment_increment     — smallest weight change the equipment allows
                                  (5 = a pair of 2.5 lb plates)
        max_increase_multiplier — caps an increase at this many weight_increments
        max_increase_percent    — caps an increase at this % of the current weight
        reduction_percent       — size of a reduction as a % of the current weight
        drift_threshold         — RPE points off target before the load is questioned
        reduce_threshold        — RPE points above target before the load is cut
        min_sessions_to_reduce  — sessions needed before a cut, so one hard day isn't enough
        """
        if reduce_threshold < drift_threshold:
            raise ValueError("reduce_threshold must be at least drift_threshold")
        self.target_rpe = target_rpe
        self.weight_increment = weight_increment
        self.session_window = session_window
        self.required_sets = required_sets
        self.required_reps = required_reps
        self.backoff_sets = backoff_sets
        self.backoff_reps = required_reps if backoff_reps is None else backoff_reps
        self.equipment_increment = equipment_increment
        self.max_increase_multiplier = max_increase_multiplier
        self.max_increase_percent = max_increase_percent
        self.reduction_percent = reduction_percent
        self.drift_threshold = drift_threshold
        self.reduce_threshold = reduce_threshold
        self.min_sessions_to_reduce = min_sessions_to_reduce

    def evaluate(self, exercise_id: UUID, user_id: UUID, history: list[SessionData]) -> Recommendation:
        if not history:
            return self._make_recommendation(
                exercise_id, user_id,
                "No history found. Log your first session to get recommendations.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="no_history",
                    current_weight=0.0,
                    recommended_weight=None,
                    confidence=0.0,
                    evidence=[],
                ),
            )

        recent = history[-self.session_window:]
        last_session = history[-1]
        current_weight = max(s.weight for s in last_session.sets)
        evidence = self._build_evidence(recent)

        # Require RPE on every set — a partial average could misrepresent the session
        if any(s.rpe is None for session in recent for s in session.sets):
            return self._make_recommendation(
                exercise_id, user_id,
                "Missing RPE data. Log RPE for all sets to receive autoregulation recommendations.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="missing_rpe_data",
                    current_weight=current_weight,
                    recommended_weight=None,
                    confidence=0.0,
                    evidence=evidence,
                    extra={"target_rpe": self.target_rpe},
                ),
            )

        session_avgs = [self._working_set_rpe(session) for session in recent]
        overall_avg_rpe = sum(session_avgs) / len(session_avgs)
        rpe_drift = overall_avg_rpe - self.target_rpe  # negative = below target (too easy), positive = above (too hard)
        latest_drift = session_avgs[-1] - self.target_rpe

        extra = {
            "target_rpe": self.target_rpe,
            "actual_avg_rpe": round(overall_avg_rpe, 2),
            "rpe_drift": round(rpe_drift, 2),
            "latest_session_drift": round(latest_drift, 2),
            "session_window": self.session_window,
            "drift_threshold": self.drift_threshold,
            "reduce_threshold": self.reduce_threshold,
            "required_sets": self.required_sets,
            "required_reps": self.required_reps,
            "backoff_sets": self.backoff_sets,
            "backoff_reps": self.backoff_reps,
            "equipment_increment": self.equipment_increment,
        }

        # min() lets a deliberate session_window=1 config still reduce
        enough_sessions = len(recent) >= min(self.min_sessions_to_reduce, self.session_window)
        reduced_weight = self._reduce_weight(current_weight, self._size_reduction(current_weight))
        if (
            rpe_drift >= self.reduce_threshold
            and latest_drift >= self.drift_threshold
            and enough_sessions
            and reduced_weight < current_weight
        ):
            extra["reduction_percent"] = self.reduction_percent
            extra["weight_reduction"] = current_weight - reduced_weight
            return self._make_recommendation(
                exercise_id, user_id,
                f"Reduce to {reduced_weight} lbs. Sets are feeling much harder than target RPE {self.target_rpe}.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="rpe_far_above_target",
                    current_weight=current_weight,
                    recommended_weight=reduced_weight,
                    confidence=min(0.95, 0.6 + rpe_drift * 0.1),
                    evidence=evidence,
                    extra=extra,
                ),
            )

        # Missed work outranks a low RPE: never add weight to work that wasn't completed
        missed_work = self._missed_work(
            last_session, current_weight,
            self.required_sets, self.required_reps, self.backoff_sets, self.backoff_reps,
        )
        if missed_work is not None:
            extra["missed_work"] = missed_work
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs. Complete all prescribed work first: {missed_work}.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="incomplete_sets",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=0.85,
                    evidence=evidence,
                    extra=extra,
                ),
            )

        if rpe_drift <= -self.drift_threshold and latest_drift > -self.drift_threshold:
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs. Recent sessions averaged easier than target RPE "
                f"{self.target_rpe}, but the latest one did not.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="rpe_below_target_not_confirmed",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=0.75,
                    evidence=evidence,
                    extra=extra,
                ),
            )

        if rpe_drift <= -self.drift_threshold:
            points_below_target = min(-rpe_drift, -latest_drift)
            max_increase = min(
                self.max_increase_multiplier * self.weight_increment,
                current_weight * self.max_increase_percent / 100,
            )
            allowed_increase = min(points_below_target * self.weight_increment, max_increase)
            increase = self._round_down_to_equipment(allowed_increase)
            extra.update({
                "points_below_target": round(points_below_target, 2),
                "weight_increment": self.weight_increment,
                "max_increase": round(max_increase, 2),
                "allowed_increase": round(allowed_increase, 2),
                "weight_increase": increase,
            })

            if increase == 0:
                return self._make_recommendation(
                    exercise_id, user_id,
                    f"Maintain {current_weight} lbs. Sets are feeling easier than target RPE "
                    f"{self.target_rpe}, but the allowed increase of {allowed_increase:.2f} lbs is less "
                    f"than the smallest equipment jump of {self.equipment_increment} lbs.",
                    StructuredReasoning(
                        rule_name="rpe_based",
                        trigger_condition="no_increment_fits",
                        current_weight=current_weight,
                        recommended_weight=current_weight,
                        confidence=0.85,
                        evidence=evidence,
                        extra=extra,
                    ),
                )

            new_weight = current_weight + increase
            return self._make_recommendation(
                exercise_id, user_id,
                f"Increase to {new_weight} lbs (+{increase}). Sets are feeling about "
                f"{points_below_target:.1f} RPE points easier than target RPE {self.target_rpe}.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="rpe_below_target",
                    current_weight=current_weight,
                    recommended_weight=new_weight,
                    confidence=min(0.95, 0.6 + abs(rpe_drift) * 0.1),
                    evidence=evidence,
                    extra=extra,
                ),
            )

        if rpe_drift >= self.drift_threshold:
            return self._make_recommendation(
                exercise_id, user_id,
                f"Maintain {current_weight} lbs. Sets are feeling harder than target RPE {self.target_rpe}.",
                StructuredReasoning(
                    rule_name="rpe_based",
                    trigger_condition="rpe_above_target",
                    current_weight=current_weight,
                    recommended_weight=current_weight,
                    confidence=min(0.95, 0.6 + rpe_drift * 0.1),
                    evidence=evidence,
                    extra=extra,
                ),
            )

        return self._make_recommendation(
            exercise_id, user_id,
            f"Maintain {current_weight} lbs. RPE is on target.",
            StructuredReasoning(
                rule_name="rpe_based",
                trigger_condition="rpe_on_target",
                current_weight=current_weight,
                recommended_weight=current_weight,
                confidence=0.85,
                evidence=evidence,
                extra=extra,
            ),
        )

    @staticmethod
    def _working_set_rpe(session: SessionData) -> float:
        """Average RPE of the sets at the session's top weight."""
        top_weight = max(s.weight for s in session.sets)
        rpes = [s.rpe for s in session.sets if s.weight == top_weight]
        return sum(rpes) / len(rpes)

    def _equipment_steps(self, change: float) -> float:
        """Express a weight change in equipment increments. round() removes float noise."""
        return round(change / self.equipment_increment, 6)

    def _round_down_to_equipment(self, change: float) -> float:
        """Largest loadable change that doesn't exceed `change`. Zero if none fits."""
        return round(math.floor(self._equipment_steps(change)) * self.equipment_increment, 2)

    def _size_reduction(self, current_weight: float) -> float:
        """reduction_percent of the current weight, to the nearest equipment increment (minimum one)."""
        steps = math.floor(self._equipment_steps(current_weight * self.reduction_percent / 100) + 0.5)
        return round(max(1, steps) * self.equipment_increment, 2)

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
