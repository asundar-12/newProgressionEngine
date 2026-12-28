import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Optional

import anthropic

from app.core.config import get_settings
from app.services.claude_common import CircuitBreaker

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a friendly strength training coach. You receive the details of a recommendation \
that has already been decided. Explain it to someone who is new to training.

- Write 2 or 3 short, complete sentences in plain text. Do not use markdown, lists, or labels.
- First say what to do next session, including the weight in lbs if one is recommended. \
Then say why, using one or two numbers from their recent sessions.
- Use everyday words. Do not use rule names, field names, or jargon such as "hold period" or \
"autoregulation". If you mention RPE, explain that it is how hard a set felt from 1 to 10.
- Do not change the recommendation or add advice that is not in the data."""

# Plain-language reason for each trigger_condition, used when Claude is unavailable.
# Placeholders are filled from structured_reasoning["extra"].
FALLBACK_REASONS = {
    "no_history": "Log your first session for this exercise to get a recommendation.",
    # Linear (incomplete_sets is shared with RPE-based)
    "all_sets_completed": "You completed all of your planned sets and reps last time, so you are ready for more weight.",
    "incomplete_sets": "You did not finish all of your planned sets and reps last time, so complete them before you add weight.",
    "consecutive_failures": "You missed some of your planned sets or reps two sessions in a row, so give yourself more time at this weight.",
    # Double progression
    "max_reps_reached": "You reached {max_reps} reps on every set, so add weight and start again at {min_reps} reps.",
    "within_rep_range": "You did at least {min_reps} reps on every set, so keep adding reps until every set reaches {max_reps}.",
    "below_min_reps": "At least one set had fewer than {min_reps} reps, so work on reaching {min_reps} reps on every set first.",
    "consecutive_min_rep_failures": "You did not reach {min_reps} reps on every set two sessions in a row, so this weight is very challenging for you right now.",
    # RPE-based
    "missing_rpe_data": "Some of your recent sets have no effort rating (RPE). Log an RPE from 1 to 10 for every set to get a recommendation.",
    "rpe_below_target": "Your recent sets felt easier than planned. Your average effort (RPE) was {actual_avg_rpe} out of 10, and your target is {target_rpe}.",
    "rpe_on_target": "Your recent sets felt about as hard as planned. Your average effort (RPE) was {actual_avg_rpe} out of 10, and your target is {target_rpe}.",
    "rpe_above_target": "Your recent sets felt harder than planned. Your average effort (RPE) was {actual_avg_rpe} out of 10, and your target is {target_rpe}.",
    "rpe_far_above_target": "Your recent sets felt much harder than planned. Your average effort (RPE) was {actual_avg_rpe} out of 10, and your target is {target_rpe}.",
    "rpe_below_target_not_confirmed": "Your recent sessions felt easier than planned on average, but the latest one did not, so it is too soon to add weight.",
    "no_increment_fits": "Your sets felt easier than planned, but the smallest weight you can add is {equipment_increment} lbs, which is too big a jump right now.",
    # Step loading
    "hold_period_complete": "You completed {sessions_needed} in a row at this weight, so you are ready for more.",
    "within_hold_period": "Complete {sessions_to_go} at this weight before you add more.",
    "hold_period_extended": "You missed some planned work in a recent session, so the count started over. Complete {sessions_to_go} in a row at this weight before you add more.",
}
DEFAULT_FALLBACK_REASON = "This is based on your recent sessions."


def _format_number(value):
    """Drop trailing zeros from numbers (225.0 → 225). Other values are unchanged."""
    return f"{value:g}" if isinstance(value, (int, float)) else value


def _fallback_action(current: Optional[float], recommended: Optional[float]) -> Optional[str]:
    """Say what to do next session, or None when no weight is recommended."""
    if recommended is None:
        return None
    new = _format_number(recommended)
    if current is None:
        return f"Use {new} lbs next session."
    if recommended == current:
        return f"Stay at {new} lbs next session."
    verb = "Increase" if recommended > current else "Lower"
    return f"{verb} the weight from {_format_number(current)} to {new} lbs next session."


def _fallback_reason(trigger: Optional[str], extra: dict) -> str:
    """Say why, using the rule's own numbers. Generic if the trigger or its data is missing."""
    values = {key: _format_number(value) for key, value in extra.items()}
    remaining, needed = extra.get("sessions_remaining"), extra.get("hold_sessions")
    if remaining is not None:
        values["sessions_to_go"] = f"{remaining} more successful session{'' if remaining == 1 else 's'}"
    if needed is not None:
        values["sessions_needed"] = f"{needed} successful session{'' if needed == 1 else 's'}"
    try:
        return FALLBACK_REASONS[trigger].format(**values)
    except KeyError:
        return DEFAULT_FALLBACK_REASON


@dataclass
class _CacheEntry:
    explanation: str
    expires_at: float


class ExplanationCache:
    """
    In-memory cache keyed on SHA-256 hash of the structured_reasoning dict.
    Prevents redundant Claude API calls for identical reasoning.
    TTL is configurable (default 24 hours via settings).
    """

    def __init__(self, ttl_seconds: int):
        self._ttl = ttl_seconds
        self._store: dict[str, _CacheEntry] = {}

    def _key(self, reasoning: dict) -> str:
        payload = json.dumps(reasoning, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def get(self, reasoning: dict) -> Optional[str]:
        entry = self._store.get(self._key(reasoning))
        if entry and time.monotonic() < entry.expires_at:
            return entry.explanation
        return None

    def set(self, reasoning: dict, explanation: str) -> None:
        self._store[self._key(reasoning)] = _CacheEntry(
            explanation=explanation,
            expires_at=time.monotonic() + self._ttl,
        )


class ClaudeExplanationGenerator:
    """
    Generates 2-3 sentence coaching explanations from structured_reasoning dicts.

    Claude is called ONLY after the progression engine has already made its
    deterministic decision. Claude translates — it does not reason.

    Fallback chain:
      cache hit  → return cached explanation
      circuit open → format_fallback()
      API success  → cache + return
      API failure  → record failure, format_fallback()
    """

    def __init__(self):
        settings = get_settings()
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._model = settings.claude_model
        self._cache = ExplanationCache(ttl_seconds=settings.explanation_cache_ttl_seconds)
        self._circuit_breaker = CircuitBreaker()

    async def generate_explanation(self, structured_reasoning: dict) -> str:
        """
        Return a natural language explanation for the given structured_reasoning.
        Always returns a string — never raises.
        """
        cached = self._cache.get(structured_reasoning)
        if cached:
            return cached

        if self._circuit_breaker.is_open:
            logger.warning("Circuit breaker is OPEN — using fallback explanation")
            return self.format_fallback(structured_reasoning)

        try:
            user_content = json.dumps(structured_reasoning, indent=2, default=str)
            logger.debug(
                "Claude API request | rule=%s trigger=%s",
                structured_reasoning.get("rule_name"),
                structured_reasoning.get("trigger_condition"),
            )
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=256,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_content}],
            )
            explanation = response.content[0].text.strip()
            logger.debug(
                "Claude API response | tokens_used=%s",
                response.usage.output_tokens if hasattr(response, "usage") else "unknown",
            )
            self._circuit_breaker.record_success()
            self._cache.set(structured_reasoning, explanation)
            return explanation

        except Exception as exc:
            self._circuit_breaker.record_failure()
            logger.error(
                "Claude API call failed | error_type=%s error=%s",
                type(exc).__name__,
                exc,
            )
            return self.format_fallback(structured_reasoning)

    @staticmethod
    def format_fallback(structured_reasoning: dict) -> str:
        """
        Explain structured_reasoning in plain sentences when Claude is unavailable:
        what to do next session, then why. The rule name, trigger, and confidence are
        separate fields in the API response, so they are not repeated here.
        """
        action = _fallback_action(
            structured_reasoning.get("current_weight"),
            structured_reasoning.get("recommended_weight"),
        )
        reason = _fallback_reason(
            structured_reasoning.get("trigger_condition"),
            structured_reasoning.get("extra") or {},
        )
        return f"{action} {reason}" if action else reason

    @property
    def is_degraded(self) -> bool:
        """True when the circuit breaker is open and Claude calls are being blocked."""
        return self._circuit_breaker.is_open