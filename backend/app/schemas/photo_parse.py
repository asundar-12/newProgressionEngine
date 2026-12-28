from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID


class DraftSetParse(BaseModel):
    set_number: int = Field(ge=1)
    weight: Optional[float] = None
    reps: Optional[int] = None
    rpe: Optional[float] = None
    confidence: float = Field(ge=0.0, le=1.0)


class DraftExerciseParse(BaseModel):
    raw_text: str
    matched_exercise_id: Optional[UUID] = None
    match_confidence: float = Field(ge=0.0, le=1.0)
    order_index: int = Field(ge=0)
    sets: list[DraftSetParse]
    warnings: list[str] = Field(default_factory=list)


class PhotoParseDraft(BaseModel):
    """
    Unconfirmed extraction from a workout photo. Never persisted — the user
    must review/edit this and submit it as a normal SessionCreate via the
    existing POST /v1/workouts/sessions path before it becomes a real session.

    `overall_confidence`/`match_confidence`/`confidence` are extraction-quality
    signals, distinct from Recommendation.confidence (which reflects deterministic
    progression-rule output). Do not conflate the two.
    """

    exercises: list[DraftExerciseParse] = Field(default_factory=list)
    notes: Optional[str] = None
    overall_confidence: float = Field(ge=0.0, le=1.0)
    parse_warnings: list[str] = Field(default_factory=list)
    degraded: bool = False


class PhotoParseResponse(BaseModel):
    draft: PhotoParseDraft
