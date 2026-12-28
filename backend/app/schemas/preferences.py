from typing import Optional, Literal
from pydantic import BaseModel, Field


class UserProfileUpdate(BaseModel):
    experience_level: Optional[Literal["beginner", "intermediate", "advanced"]] = None
    unit_system: Optional[Literal["imperial", "metric"]] = None
    age: Optional[int] = Field(None, ge=13, le=100)
    sex: Optional[Literal["male", "female", "other"]] = None
    body_weight_kg: Optional[float] = Field(None, gt=0, le=500)
    training_frequency_per_week: Optional[int] = Field(None, ge=1, le=7)
    primary_goal: Optional[Literal["strength", "hypertrophy", "endurance"]] = None


class UserProfileRead(BaseModel):
    experience_level: str
    unit_system: str
    age: Optional[int]
    sex: Optional[str]
    body_weight_kg: Optional[float]
    training_frequency_per_week: Optional[int]
    primary_goal: Optional[str]

    model_config = {"from_attributes": True}
