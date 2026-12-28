from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, Any, Optional, Literal, Union
from datetime import datetime
from uuid import UUID


class EvidencePoint(BaseModel):
    session_id: UUID
    date: datetime
    weight: float
    reps: int
    rpe: Optional[float]
    set_number: int


class Recommendation(BaseModel):
    id: UUID
    exercise_id: UUID
    user_id: UUID
    recommendation_text: str
    trigger_condition: str
    evidence_data_points: list[EvidencePoint]
    confidence: float = Field(ge=0.0, le=1.0)
    rule_name: Literal["linear", "double_progression", "rpe_based", "step_loading"]
    natural_language_explanation: str
    created_at: datetime


class TrendResponse(BaseModel):
    metric: Literal["weight", "volume", "estimated_1rm"]
    slope: float
    significance: float  # p-value — lower means the trend is more statistically real
    classification: Literal["progressing", "stalling", "regressing"]


class ProgressionOverrideRequest(BaseModel):
    recommendation_id: UUID
    reason: str = Field(min_length=1, max_length=500)


# --- Rule configuration schemas ---

class RuleConfigBase(BaseModel):
    """Rejects unknown settings, so a typo or another rule's setting is an error, not ignored."""
    model_config = ConfigDict(extra="forbid")


class LinearProgressionConfig(RuleConfigBase):
    rule_name: Literal["linear"] = "linear"
    weight_increment: float = Field(gt=0, default=5.0)
    required_sets: int = Field(ge=1, default=3)
    required_reps: int = Field(ge=1, default=5)


class DoubleProgressionConfig(RuleConfigBase):
    rule_name: Literal["double_progression"] = "double_progression"
    min_reps: int = Field(ge=1, default=8)
    max_reps: int = Field(ge=1, default=12)
    weight_increment: float = Field(gt=0, default=5.0)

    def model_post_init(self, __context) -> None:
        if self.max_reps <= self.min_reps:
            raise ValueError("max_reps must be greater than min_reps")


class RPEBasedConfig(RuleConfigBase):
    rule_name: Literal["rpe_based"] = "rpe_based"
    target_rpe: float = Field(ge=1.0, le=10.0, default=8.0)
    weight_increment: float = Field(gt=0, default=5.0)  # weight added per RPE point below target
    session_window: int = Field(ge=1, default=3)  # sessions to look back
    required_sets: int = Field(ge=1, default=1)  # top sets
    required_reps: int = Field(ge=1, default=5)
    backoff_sets: int = Field(ge=0, default=0)
    backoff_reps: Optional[int] = Field(ge=1, default=None)  # None = required_reps
    equipment_increment: float = Field(gt=0, default=5.0)  # smallest loadable change
    max_increase_multiplier: float = Field(gt=0, default=2.0)  # × weight_increment
    max_increase_percent: float = Field(gt=0, le=100, default=5.0)  # % of current weight
    reduction_percent: float = Field(gt=0, lt=100, default=5.0)  # % of current weight
    drift_threshold: float = Field(gt=0, default=1.0)  # RPE points off target before weight changes
    reduce_threshold: float = Field(gt=0, default=1.5)  # RPE points above target before a reduction
    min_sessions_to_reduce: int = Field(ge=1, default=2)

    def model_post_init(self, __context) -> None:
        if self.reduce_threshold < self.drift_threshold:
            raise ValueError("reduce_threshold must be at least drift_threshold")


class StepLoadingConfig(RuleConfigBase):
    rule_name: Literal["step_loading"] = "step_loading"
    hold_sessions: int = Field(ge=1, default=3)  # successful sessions to hold before progressing
    weight_increment: float = Field(gt=0, default=5.0)
    required_sets: int = Field(ge=1, default=1)  # top sets
    required_reps: int = Field(ge=1, default=5)
    backoff_sets: int = Field(ge=0, default=0)
    backoff_reps: Optional[int] = Field(ge=1, default=None)  # None = required_reps


RULE_CONFIG_SCHEMAS: tuple[type[RuleConfigBase], ...] = (
    LinearProgressionConfig,
    DoubleProgressionConfig,
    RPEBasedConfig,
    StepLoadingConfig,
)

# rule_name decides which schema validates the settings
RuleConfiguration = Annotated[
    Union[LinearProgressionConfig, DoubleProgressionConfig, RPEBasedConfig, StepLoadingConfig],
    Field(discriminator="rule_name"),
]


class RuleSettings(BaseModel):
    """The progression rule a user has chosen for one exercise."""
    exercise_id: UUID
    config: dict[str, Any]  # rule_name plus only the settings the user has set
    defaults: dict[str, dict[str, Any]]  # default settings for every available rule, by rule_name
    profile_adjustments: dict[str, Any]  # settings the user's profile changes, with the value used
