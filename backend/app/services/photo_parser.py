import base64
import json
import logging
from difflib import SequenceMatcher
from typing import Optional
from uuid import UUID

import anthropic

from app.core.config import get_settings
from app.models.workout import Exercise
from app.schemas.photo_parse import DraftExerciseParse, DraftSetParse, PhotoParseDraft
from app.services.claude_common import CircuitBreaker

logger = logging.getLogger(__name__)

MATCH_THRESHOLD = 0.6

EXTRACTION_PROMPT = (
    "You are extracting structured workout data from a photo of a workout log "
    "(handwritten notes, a notes app screenshot, or a gym whiteboard). "
    "Identify each exercise performed and its sets. For each set, extract weight, "
    "reps, and RPE if visible. If a value is illegible or absent, omit it rather than "
    "guessing. Assign a confidence score (0.0-1.0) to each set reflecting how legible "
    "the source data was, and a confidence score to each exercise reflecting how sure "
    "you are of the exercise name reading. Add a warning string for anything ambiguous "
    "(e.g. 'weight illegible on set 3', 'exercise name partially obscured').\n\n"
    "Respond with ONLY strict JSON matching this shape, no other text:\n"
    "{\n"
    '  "exercises": [\n'
    "    {\n"
    '      "raw_text": "<exercise name as read>",\n'
    '      "match_confidence": <0.0-1.0>,\n'
    '      "sets": [\n'
    '        {"set_number": 1, "weight": <number|null>, "reps": <int|null>, '
    '"rpe": <number|null>, "confidence": <0.0-1.0>}\n'
    "      ],\n"
    '      "warnings": ["..."]\n'
    "    }\n"
    "  ],\n"
    '  "notes": "<any freeform notes visible, or null>",\n'
    '  "overall_confidence": <0.0-1.0>,\n'
    '  "parse_warnings": ["..."]\n'
    "}"
)


class PhotoParser:
    """
    Vision-based extraction of workout data from a photo, producing an
    unconfirmed PhotoParseDraft for user review.

    This is a deliberate, isolated exception to the "Claude is explanation-only"
    rule (see CHANGELOG.md Architectural Decisions). It never writes to the
    database and is never called from progression_service.py or any rule class.

    parse_photo() never raises — always returns a PhotoParseDraft, degrading to
    an empty draft (degraded=True) on API failure, malformed JSON, or an open
    circuit breaker.
    """

    def __init__(self):
        settings = get_settings()
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._model = settings.claude_vision_model
        self._circuit_breaker = CircuitBreaker()

    async def parse_photo(
        self,
        image_bytes: bytes,
        media_type: str,
        exercises: list[Exercise],
    ) -> PhotoParseDraft:
        if self._circuit_breaker.is_open:
            logger.warning("Circuit breaker is OPEN — returning empty photo draft")
            return self._empty_draft()

        try:
            encoded = base64.b64encode(image_bytes).decode("ascii")
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": encoded,
                                },
                            },
                            {"type": "text", "text": EXTRACTION_PROMPT},
                        ],
                    }
                ],
            )
            raw_text = response.content[0].text.strip()
            parsed = json.loads(raw_text)
            draft = self._build_draft(parsed, exercises)
            self._circuit_breaker.record_success()
            return draft

        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            self._circuit_breaker.record_failure()
            logger.error("Photo parse response was malformed | error=%s", exc)
            return self._empty_draft()

        except Exception as exc:
            self._circuit_breaker.record_failure()
            logger.error(
                "Claude vision API call failed | error_type=%s error=%s",
                type(exc).__name__,
                exc,
            )
            return self._empty_draft()

    def _build_draft(self, parsed: dict, exercises: list[Exercise]) -> PhotoParseDraft:
        draft_exercises = []
        for idx, ex in enumerate(parsed.get("exercises", [])):
            raw_text = ex["raw_text"]
            matched_id, resolved_confidence = self._resolve_exercise(raw_text, exercises)
            warnings = list(ex.get("warnings", []))
            if matched_id is None:
                warnings.append("no matching exercise found — select manually")

            sets = [
                DraftSetParse(
                    set_number=s.get("set_number", i + 1),
                    weight=s.get("weight"),
                    reps=s.get("reps"),
                    rpe=s.get("rpe"),
                    confidence=s.get("confidence", 0.0),
                )
                for i, s in enumerate(ex.get("sets", []))
            ]

            draft_exercises.append(
                DraftExerciseParse(
                    raw_text=raw_text,
                    matched_exercise_id=matched_id,
                    match_confidence=ex.get("match_confidence", resolved_confidence),
                    order_index=idx,
                    sets=sets,
                    warnings=warnings,
                )
            )

        return PhotoParseDraft(
            exercises=draft_exercises,
            notes=parsed.get("notes"),
            overall_confidence=parsed.get("overall_confidence", 0.0),
            parse_warnings=list(parsed.get("parse_warnings", [])),
            degraded=False,
        )

    def _resolve_exercise(
        self, raw_text: str, exercises: list[Exercise]
    ) -> tuple[Optional[UUID], float]:
        """
        Fuzzy-match extracted exercise text against canonical names and aliases
        using stdlib difflib. Returns (exercise_id, ratio) for the best match,
        or (None, 0.0) if nothing clears MATCH_THRESHOLD.
        """
        best_id: Optional[UUID] = None
        best_ratio = 0.0
        needle = raw_text.strip().lower()

        for exercise in exercises:
            candidates = [exercise.canonical_name] + [a.alias_name for a in exercise.aliases]
            for candidate in candidates:
                ratio = SequenceMatcher(None, needle, candidate.strip().lower()).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_id = exercise.id

        if best_ratio < MATCH_THRESHOLD:
            return None, best_ratio
        return best_id, best_ratio

    def _empty_draft(self) -> PhotoParseDraft:
        return PhotoParseDraft(
            exercises=[],
            notes=None,
            overall_confidence=0.0,
            parse_warnings=["parse_failed"],
            degraded=True,
        )

    @property
    def is_degraded(self) -> bool:
        return self._circuit_breaker.is_open
