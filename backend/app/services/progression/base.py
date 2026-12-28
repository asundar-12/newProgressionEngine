from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime, timezone
from uuid import UUID, uuid4

'''
In Base.py we determine all the attributes and types for each entity, define properties for total volume and total rpe, and define a method to calculate the trend.
It is the contract for every rule.
'''
@dataclass
class SetData:
    """A single set from a workout session."""
    set_number: int
    weight: float
    reps: int
    rpe: Optional[float] = None
    rir: Optional[int] = None


@dataclass
class SessionData:
    """A workout session containing sets for one exercise."""
    session_id: UUID
    date: datetime
    sets: list[SetData]

    @property
    def total_volume(self) -> float:
        """Total volume = sum of (weight × reps) across all sets."""
        return sum(s.weight * s.reps for s in self.sets)

    @property
    def avg_rpe(self) -> Optional[float]:
        """Average RPE across sets that have RPE data."""
        rpe_values = [s.rpe for s in self.sets if s.rpe is not None]
        return sum(rpe_values) / len(rpe_values) if rpe_values else None


@dataclass
class EvidencePoint:
    session_id: UUID
    date: datetime
    weight: float
    reps: int
    rpe: Optional[float]
    set_number: int


@dataclass
class StructuredReasoning:
    """
    The raw, machine-readable output of a rule evaluation.
    This gets sent to Claude to generate a natural language explanation.
    It also serves as the fallback display if Claude is unavailable.
    """
    rule_name: str
    trigger_condition: str
    current_weight: float
    recommended_weight: Optional[float]
    confidence: float
    evidence: list[EvidencePoint]
    extra: dict = field(default_factory=dict)  # rule-specific context


@dataclass
class Recommendation:
    """The complete output of the progression engine for one exercise."""
    id: UUID
    exercise_id: UUID
    user_id: UUID
    recommendation_text: str      # short imperative: "Increase to 135 lbs"
    structured_reasoning: StructuredReasoning
    natural_language_explanation: str = ""   # filled in by ExplanationGenerator
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def confidence(self) -> float:
        return self.structured_reasoning.confidence

    @property
    def rule_name(self) -> str:
        return self.structured_reasoning.rule_name


@dataclass
class UserProfile:
    """
    Biographical and training context for the current user.
    All fields are optional — ProfileAdjuster degrades gracefully when absent.
    """
    experience_level: str = "beginner"
    age: Optional[int] = None
    sex: Optional[str] = None                          # "male" | "female" | "other"
    body_weight_kg: Optional[float] = None
    training_frequency_per_week: Optional[int] = None  # sessions per week
    primary_goal: Optional[str] = None                 # "strength" | "hypertrophy" | "endurance"


class ProgressionRule(ABC):
    """
    Abstract base class for all progression rules.
    Each rule receives a history of sessions and produces a Recommendation.
    Rules are pure functions with no DB or HTTP access — easy to unit test.
    """

    @abstractmethod
    def evaluate(
        self,
        exercise_id: UUID,
        user_id: UUID,
        history: list[SessionData],
    ) -> Recommendation:
        """
        Analyze exercise history and generate a progression recommendation.
        `history` is ordered oldest → newest.
        """
        ...

    @staticmethod
    def _missed_work(
        session: SessionData,
        working_weight: float,
        required_sets: int,
        required_reps: int,
        backoff_sets: int = 0,
        backoff_reps: Optional[int] = None,
    ) -> Optional[str]:
        """
        Describe the first piece of prescribed work the session missed, or None if it was all done.

        Working sets  — sets at the session's top weight. At least required_sets are needed,
                        and every one logged must reach required_reps.
        Back-off sets — lighter sets after the first working set. At least backoff_sets are
                        needed, and every one logged must reach backoff_reps
                        (defaults to required_reps).
        Warm-up sets  — lighter sets before the first working set. Ignored.
        """
        if backoff_reps is None:
            backoff_reps = required_reps

        ordered = sorted(session.sets, key=lambda s: s.set_number)
        first_working = next(i for i, s in enumerate(ordered) if s.weight == working_weight)
        working = [s for s in ordered if s.weight == working_weight]
        backoffs = [s for s in ordered[first_working:] if s.weight < working_weight]

        for label, sets, needed_sets, needed_reps in (
            ("working", working, required_sets, required_reps),
            ("back-off", backoffs, backoff_sets, backoff_reps),
        ):
            if len(sets) < needed_sets:
                return f"{len(sets)} of {needed_sets} {label} set(s) logged"
            short = sum(1 for s in sets if s.reps < needed_reps)
            if short:
                return f"{short} {label} set(s) fell short of {needed_reps} reps"
        return None

    @staticmethod
    def _reduce_weight(current_weight: float, decrement: float) -> float:
        """Subtract one decrement, or return current_weight if that would reach zero or below."""
        reduced = current_weight - decrement
        return reduced if reduced > 0 else current_weight

    def _make_recommendation(
        self,
        exercise_id: UUID,
        user_id: UUID,
        text: str,
        reasoning: StructuredReasoning,
    ) -> Recommendation:
        return Recommendation(
            id=uuid4(),
            exercise_id=exercise_id,
            user_id=user_id,
            recommendation_text=text,
            structured_reasoning=reasoning,
        )
