from functools import lru_cache
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.progression import (
    Recommendation as RecommendationSchema,
    RuleConfiguration,
    RuleSettings,
)
from app.services.explanation.claude_generator import ClaudeExplanationGenerator
from app.services.progression_service import (
    get_recommendation,
    get_rule_settings,
    update_rule_settings,
)
from app.services.workout_service import exercise_exists

router = APIRouter()


@lru_cache()
def get_explanation_generator() -> ClaudeExplanationGenerator:
    """
    Singleton explanation generator — shared across all requests so the
    in-memory cache and circuit breaker persist for the lifetime of the process.
    """
    return ClaudeExplanationGenerator()


@router.get("/{exercise_id}", response_model=RecommendationSchema)
async def get_progression_recommendation(
    exercise_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    generator: ClaudeExplanationGenerator = Depends(get_explanation_generator),
):
    """
    Generate a progression recommendation for the authenticated user's exercise.

    Runs the deterministic progression engine against workout history,
    then enriches with a Claude-generated coaching explanation.
    Falls back gracefully if the Claude API is unavailable.
    Target: <200ms p95 (explanation cache hit path).
    """
    return await get_recommendation(db, current_user.id, exercise_id, generator)


@router.get("/{exercise_id}/rule", response_model=RuleSettings)
async def get_exercise_rule(
    exercise_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the progression rule the user has chosen for an exercise. Defaults to linear."""
    await _require_exercise(db, exercise_id)
    return await get_rule_settings(db, current_user.id, exercise_id)


@router.put("/{exercise_id}/rule", response_model=RuleSettings)
async def set_exercise_rule(
    exercise_id: UUID,
    config: RuleConfiguration,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Choose the progression rule for an exercise. Replaces any previous choice.
    Omitted settings use the rule's defaults.
    """
    await _require_exercise(db, exercise_id)
    return await update_rule_settings(db, current_user.id, exercise_id, config)


async def _require_exercise(db: AsyncSession, exercise_id: UUID) -> None:
    if not await exercise_exists(db, exercise_id):
        raise HTTPException(
            status_code=404,
            detail={"error": "Exercise not found", "code": "EXERCISE_NOT_FOUND"},
        )
