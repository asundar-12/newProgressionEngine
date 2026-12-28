import dataclasses
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.explanation.claude_generator import ClaudeExplanationGenerator
from app.services.progression.base import Recommendation
from app.services.progression.engine import ProgressionEngine
from app.services.progression.profile_adjuster import ProfileAdjuster
from app.services.workout_service import (
    get_exercise_history,
    get_rule_config,
    get_user_profile,
    save_rule_config,
)
from app.schemas.progression import (
    Recommendation as RecommendationSchema,
    EvidencePoint as EvidencePointSchema,
    RULE_CONFIG_SCHEMAS,
    RuleConfigBase,
    RuleSettings,
)


async def get_recommendation(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    generator: ClaudeExplanationGenerator,
) -> RecommendationSchema:
    """
    Full recommendation pipeline:
      1. Load exercise history from DB as SessionData list
      2. Load user's rule config for this exercise (defaults to linear)
      3. Run ProgressionEngine (deterministic, no external calls)
      4. Enrich with Claude explanation (falls back gracefully)
      5. Convert to Pydantic schema for the API response
    """
    history = await get_exercise_history(db, user_id, exercise_id)
    rule_config = await get_rule_config(db, user_id, exercise_id)
    user_profile = await get_user_profile(db, user_id)

    engine = ProgressionEngine()
    recommendation = engine.get_recommendation(exercise_id, user_id, history, rule_config, user_profile)

    reasoning_dict = _reasoning_to_dict(recommendation)
    explanation = await generator.generate_explanation(reasoning_dict)
    recommendation.natural_language_explanation = explanation

    return _to_schema(recommendation)


async def get_rule_settings(db: AsyncSession, user_id: UUID, exercise_id: UUID) -> RuleSettings:
    """Return the user's rule for an exercise, every rule's defaults, and any profile adjustments."""
    config = await get_rule_config(db, user_id, exercise_id)
    profile = await get_user_profile(db, user_id)

    defaults = {
        schema.model_fields["rule_name"].default: schema().model_dump(exclude={"rule_name"})
        for schema in RULE_CONFIG_SCHEMAS
    }
    before_profile = {**defaults[config["rule_name"]], **config}
    adjusted = ProfileAdjuster().adjust(config, profile)

    return RuleSettings(
        exercise_id=exercise_id,
        config=config,
        defaults=defaults,
        profile_adjustments={k: v for k, v in adjusted.items() if v != before_profile[k]},
    )


async def update_rule_settings(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    config: RuleConfigBase,
) -> RuleSettings:
    """
    Save the user's rule for an exercise.
    Only settings the user provided are stored, so the rest keep following the defaults.
    """
    await save_rule_config(
        db, user_id, exercise_id, config.model_dump(exclude_unset=True, exclude_none=True)
    )
    return await get_rule_settings(db, user_id, exercise_id)


def _reasoning_to_dict(recommendation: Recommendation) -> dict:
    """
    Convert structured_reasoning to a JSON-safe dict for Claude.
    Uses dataclasses.asdict then coerces UUIDs/datetimes to strings.
    """
    raw = dataclasses.asdict(recommendation.structured_reasoning)
    return _coerce_to_json_safe(raw)


def _coerce_to_json_safe(obj):
    """Recursively convert UUID and datetime values to strings."""
    if isinstance(obj, dict):
        return {k: _coerce_to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_coerce_to_json_safe(i) for i in obj]
    # UUID and datetime are not JSON-serialisable — convert to str
    if hasattr(obj, "isoformat"):  # datetime
        return obj.isoformat()
    if hasattr(obj, "hex") and not isinstance(obj, (int, float)):  # UUID
        return str(obj)
    return obj


def _to_schema(recommendation: Recommendation) -> RecommendationSchema:
    """Convert the engine's Recommendation dataclass to the Pydantic API schema."""
    sr = recommendation.structured_reasoning

    evidence_points = [
        EvidencePointSchema(
            session_id=e.session_id,
            date=e.date,
            weight=e.weight,
            reps=e.reps,
            rpe=e.rpe,
            set_number=e.set_number,
        )
        for e in sr.evidence
    ]

    return RecommendationSchema(
        id=recommendation.id,
        exercise_id=recommendation.exercise_id,
        user_id=recommendation.user_id,
        recommendation_text=recommendation.recommendation_text,
        trigger_condition=sr.trigger_condition,
        evidence_data_points=evidence_points,
        confidence=sr.confidence,
        rule_name=sr.rule_name,
        natural_language_explanation=recommendation.natural_language_explanation,
        created_at=recommendation.created_at,
    )
