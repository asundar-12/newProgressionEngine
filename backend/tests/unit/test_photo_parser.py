"""
Unit tests for photo_parser.py — vision-based workout photo extraction.
The Anthropic client is mocked throughout; no real API calls are made.
"""
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from app.services.photo_parser import PhotoParser


def make_exercise(canonical_name: str, aliases: list[str] | None = None):
    """
    Lightweight stand-in for an Exercise ORM row. PhotoParser only reads
    `.id`, `.canonical_name`, and `.aliases[].alias_name` — avoid constructing
    real SQLAlchemy-mapped Exercise instances here since that triggers full
    mapper configuration across the whole models module.
    """
    exercise = SimpleNamespace(id=uuid4(), canonical_name=canonical_name)
    exercise.aliases = [SimpleNamespace(alias_name=a) for a in (aliases or [])]
    return exercise


def make_response(text: str):
    """Mimic the shape of anthropic's Message response used by parse_photo."""
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


VALID_PAYLOAD = {
    "exercises": [
        {
            "raw_text": "Bench Press",
            "match_confidence": 0.95,
            "sets": [
                {"set_number": 1, "weight": 135.0, "reps": 8, "rpe": 7.5, "confidence": 0.9},
                {"set_number": 2, "weight": 135.0, "reps": 8, "rpe": 8.0, "confidence": 0.85},
            ],
            "warnings": [],
        }
    ],
    "notes": "felt strong",
    "overall_confidence": 0.9,
    "parse_warnings": [],
}


class TestParsePhotoValidResponse:
    async def test_valid_json_populates_draft(self):
        parser = PhotoParser()
        parser._client.messages.create = AsyncMock(
            return_value=make_response(json.dumps(VALID_PAYLOAD))
        )
        bench = make_exercise("Bench Press")

        draft = await parser.parse_photo(b"fake-image-bytes", "image/jpeg", [bench])

        assert draft.degraded is False
        assert draft.overall_confidence == 0.9
        assert draft.notes == "felt strong"
        assert len(draft.exercises) == 1
        exercise = draft.exercises[0]
        assert exercise.raw_text == "Bench Press"
        assert exercise.matched_exercise_id == bench.id
        assert len(exercise.sets) == 2
        assert exercise.sets[0].weight == 135.0
        assert exercise.sets[0].reps == 8
        assert exercise.sets[0].confidence == 0.9

    async def test_image_message_construction(self):
        parser = PhotoParser()
        mock_create = AsyncMock(return_value=make_response(json.dumps(VALID_PAYLOAD)))
        parser._client.messages.create = mock_create

        image_bytes = b"\x89PNG-fake-bytes"
        await parser.parse_photo(image_bytes, "image/png", [])

        _, kwargs = mock_create.call_args
        content = kwargs["messages"][0]["content"]
        image_block = next(c for c in content if c["type"] == "image")
        assert image_block["source"]["media_type"] == "image/png"
        assert image_block["source"]["data"] == base64.b64encode(image_bytes).decode("ascii")


class TestParsePhotoFallback:
    async def test_malformed_json_returns_empty_draft(self):
        parser = PhotoParser()
        parser._client.messages.create = AsyncMock(
            return_value=make_response("not valid json{{{")
        )

        draft = await parser.parse_photo(b"bytes", "image/jpeg", [])

        assert draft.degraded is True
        assert draft.exercises == []
        assert draft.overall_confidence == 0.0
        assert "parse_failed" in draft.parse_warnings

    async def test_api_exception_returns_empty_draft(self):
        parser = PhotoParser()
        parser._client.messages.create = AsyncMock(side_effect=RuntimeError("network down"))

        draft = await parser.parse_photo(b"bytes", "image/jpeg", [])

        assert draft.degraded is True
        assert draft.exercises == []

    async def test_api_exception_records_circuit_breaker_failure(self):
        parser = PhotoParser()
        parser._client.messages.create = AsyncMock(side_effect=RuntimeError("network down"))

        for _ in range(5):
            await parser.parse_photo(b"bytes", "image/jpeg", [])

        assert parser.is_degraded is True

    async def test_circuit_open_skips_api_call(self):
        parser = PhotoParser()
        mock_create = AsyncMock(side_effect=RuntimeError("network down"))
        parser._client.messages.create = mock_create

        for _ in range(5):
            await parser.parse_photo(b"bytes", "image/jpeg", [])
        assert parser.is_degraded is True

        mock_create.reset_mock()
        draft = await parser.parse_photo(b"bytes", "image/jpeg", [])

        mock_create.assert_not_called()
        assert draft.degraded is True


class TestExerciseFuzzyMatching:
    def test_exact_canonical_name_match(self):
        parser = PhotoParser()
        squat = make_exercise("Barbell Back Squat")

        matched_id, ratio = parser._resolve_exercise("Barbell Back Squat", [squat])

        assert matched_id == squat.id
        assert ratio == 1.0

    def test_alias_match(self):
        parser = PhotoParser()
        squat = make_exercise("Barbell Back Squat", aliases=["Squat", "Back Squat"])

        matched_id, ratio = parser._resolve_exercise("Squat", [squat])

        assert matched_id == squat.id
        assert ratio >= 0.6

    def test_no_match_below_threshold_returns_none(self):
        parser = PhotoParser()
        squat = make_exercise("Barbell Back Squat")

        matched_id, ratio = parser._resolve_exercise("Completely Unrelated Text", [squat])

        assert matched_id is None
        assert ratio < 0.6
