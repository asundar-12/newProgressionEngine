"""
Unit tests for the explanation layer. The Claude client is always mocked.
"""
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.services.progression as progression
from app.services.explanation.claude_generator import (
    DEFAULT_FALLBACK_REASON,
    FALLBACK_REASONS,
    SYSTEM_PROMPT,
    ClaudeExplanationGenerator,
)

fallback = ClaudeExplanationGenerator.format_fallback


def reasoning(trigger: str, current: float = 225.0, recommended: float | None = 225.0, **extra) -> dict:
    return {
        "rule_name": "any_rule",
        "trigger_condition": trigger,
        "current_weight": current,
        "recommended_weight": recommended,
        "confidence": 0.95,
        "evidence": [],
        "extra": extra,
    }


def test_every_rule_trigger_has_a_fallback_reason():
    rules_dir = Path(progression.__file__).parent
    source = "".join(path.read_text() for path in rules_dir.glob("*.py"))
    triggers = set(re.findall(r'trigger_condition="(\w+)"', source))
    assert triggers and triggers == set(FALLBACK_REASONS)


@pytest.mark.parametrize("data, expected", [
    (
        reasoning("all_sets_completed", recommended=230.0),
        "Increase the weight from 225 to 230 lbs next session. "
        "You completed all of your planned sets and reps last time, so you are ready for more weight.",
    ),
    (
        reasoning("rpe_far_above_target", 185.0, 175.0, actual_avg_rpe=9.5, target_rpe=8.0),
        "Lower the weight from 185 to 175 lbs next session. Your recent sets felt much harder than planned. "
        "Your average effort (RPE) was 9.5 out of 10, and your target is 8.",
    ),
    (
        reasoning("within_hold_period", sessions_remaining=2, hold_sessions=3),
        "Stay at 225 lbs next session. Complete 2 more successful sessions at this weight before you add more.",
    ),
    (
        reasoning("within_hold_period", sessions_remaining=1, hold_sessions=3),
        "Stay at 225 lbs next session. Complete 1 more successful session at this weight before you add more.",
    ),
    (
        reasoning("no_history", 0.0, None),
        "Log your first session for this exercise to get a recommendation.",
    ),
])
def test_fallback_uses_plain_sentences(data, expected):
    assert fallback(data) == expected


@pytest.mark.parametrize("data", [
    {},
    {"trigger_condition": "not_a_trigger"},
    {"trigger_condition": "max_reps_reached", "extra": None},
])
def test_fallback_handles_missing_data(data):
    assert fallback(data) == DEFAULT_FALLBACK_REASON


async def test_uses_claude_text_and_caches_it():
    generator = ClaudeExplanationGenerator()
    generator._client = AsyncMock()
    generator._client.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(text=" Add 5 lbs next time. ")], usage=SimpleNamespace(output_tokens=8)
    )
    data = reasoning("all_sets_completed", recommended=230.0)

    assert await generator.generate_explanation(data) == "Add 5 lbs next time."
    assert await generator.generate_explanation(data) == "Add 5 lbs next time."
    generator._client.messages.create.assert_awaited_once()
    assert generator._client.messages.create.await_args.kwargs["system"] == SYSTEM_PROMPT


async def test_claude_failure_returns_fallback():
    generator = ClaudeExplanationGenerator()
    generator._client = AsyncMock()
    generator._client.messages.create.side_effect = RuntimeError("401")
    data = reasoning("all_sets_completed", recommended=230.0)
    assert await generator.generate_explanation(data) == fallback(data)
