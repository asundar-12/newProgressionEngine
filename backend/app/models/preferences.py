import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(50), default="beginner", nullable=False)
    rule_configurations: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    unit_system: Mapped[str] = mapped_column(String(10), default="imperial", nullable=False)  # "imperial" | "metric"

    # User profile fields — all nullable so existing rows are unaffected
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sex: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)          # "male" | "female" | "other"
    body_weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    training_frequency_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    primary_goal: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # "strength" | "hypertrophy" | "endurance"

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user: Mapped["User"] = relationship("User", back_populates="preferences")
