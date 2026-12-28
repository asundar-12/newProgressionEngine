from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
from uuid import UUID


# --- Sets ---

class SetCreate(BaseModel):
    set_number: int = Field(ge=1)
    weight: float = Field(gt=0, description="Weight in lbs or kg")
    reps: int = Field(ge=1)
    rpe: Optional[float] = Field(None, ge=1.0, le=10.0, description="Rate of Perceived Exertion")
    rir: Optional[int] = Field(None, ge=0, description="Reps In Reserve")
    metadata: Optional[dict] = None


class SetResponse(BaseModel):
    id: UUID
    set_number: int
    weight: float
    reps: int
    rpe: Optional[float]
    rir: Optional[int]

    model_config = {"from_attributes": True}


# --- Exercise Entries ---

class ExerciseEntryCreate(BaseModel):
    exercise_id: UUID
    order_index: int = Field(ge=0)
    sets: list[SetCreate] = Field(min_length=1)


class ExerciseEntryResponse(BaseModel):
    id: UUID
    exercise_id: UUID
    order_index: int
    sets: list[SetResponse]

    model_config = {"from_attributes": True}


# --- Sessions ---

class SessionCreate(BaseModel):
    training_block_id: UUID
    date: datetime
    exercises: list[ExerciseEntryCreate] = Field(min_length=1)
    notes: Optional[str] = Field(None, max_length=2000)
    metadata: Optional[dict] = None

    @field_validator("date")
    @classmethod
    def date_not_in_future(cls, v: datetime) -> datetime:
        if v > datetime.now(v.tzinfo):
            raise ValueError("Session date cannot be in the future")
        return v


class SessionResponse(BaseModel):
    id: UUID
    training_block_id: UUID
    user_id: UUID
    date: datetime
    notes: Optional[str]
    exercise_entries: list[ExerciseEntryResponse]
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionListResponse(BaseModel):
    id: UUID
    date: datetime
    notes: Optional[str]
    exercise_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Exercises ---

class ExerciseResponse(BaseModel):
    id: UUID
    canonical_name: str
    muscle_group: str
    aliases: list[str]

    model_config = {"from_attributes": True}


# --- Exercise History (for charts) ---

class ExerciseHistoryPoint(BaseModel):
    date: datetime
    weight: float          # heaviest set weight for that session
    volume: float          # sets × reps × weight across all sets
    estimated_1rm: float   # Epley: weight × (1 + reps / 30), best set
