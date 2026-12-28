from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.v1.endpoints.progression import get_explanation_generator
from app.services.explanation.claude_generator import ClaudeExplanationGenerator

router = APIRouter()


class GenerateExplanationRequest(BaseModel):
    structured_reasoning: dict


class GenerateExplanationResponse(BaseModel):
    explanation: str
    is_fallback: bool


@router.post("/generate", response_model=GenerateExplanationResponse)
async def generate_explanation(
    payload: GenerateExplanationRequest,
    generator: ClaudeExplanationGenerator = Depends(get_explanation_generator),
):
    """
    On-demand explanation regeneration from a structured_reasoning payload.
    Useful for re-generating explanations without re-running the full engine,
    or for displaying explanations for historical recommendations.
    Returns is_fallback=True when the circuit breaker is open.
    """
    explanation = await generator.generate_explanation(payload.structured_reasoning)
    return GenerateExplanationResponse(
        explanation=explanation,
        is_fallback=generator.is_degraded,
    )
