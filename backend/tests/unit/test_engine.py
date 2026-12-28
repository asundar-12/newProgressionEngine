"""
Unit tests for ProgressionEngine.
Verifies rule dispatch, parameter forwarding, trend enrichment, and error handling.
"""
import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.services.progression.base import SessionData, SetData
from app.services.progression.engine import ProgressionEngine


EX_ID = uuid4()
USER_ID = uuid4()


def make_session(weight: float, reps: int, n_sets: int = 3, rpe: float = None, days_ago: int = 0) -> SessionData:
    sets = [SetData(set_number=i + 1, weight=weight, reps=reps, rpe=rpe) for i in range(n_sets)]
    return SessionData(
        session_id=uuid4(),
        date=datetime.now(timezone.utc) - timedelta(days=days_ago),
        sets=sets,
    )


class TestProgressionEngine:
    def setup_method(self):
        self.engine = ProgressionEngine()

    # --- Rule dispatch ---

    def test_dispatches_to_linear_rule(self):
        history = [make_session(100, 5, days_ago=0)]
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert rec.rule_name == "linear"

    def test_dispatches_to_double_progression_rule(self):
        history = [make_session(100, 12, days_ago=0)]
        config = {"rule_name": "double_progression", "min_reps": 8, "max_reps": 12, "weight_increment": 5.0}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert rec.rule_name == "double_progression"

    def test_dispatches_to_rpe_based_rule(self):
        history = [
            make_session(100, 5, rpe=6.5, days_ago=14),
            make_session(100, 5, rpe=6.5, days_ago=7),
            make_session(100, 5, rpe=6.5, days_ago=0),
        ]
        config = {"rule_name": "rpe_based", "target_rpe": 8.0, "weight_increment": 5.0, "session_window": 3}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert rec.rule_name == "rpe_based"

    def test_dispatches_to_step_loading_rule(self):
        history = [
            make_session(100, 5, days_ago=14),
            make_session(100, 5, days_ago=7),
            make_session(100, 5, days_ago=0),
        ]
        config = {"rule_name": "step_loading", "hold_sessions": 3, "weight_increment": 5.0}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert rec.rule_name == "step_loading"

    def test_unknown_rule_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown rule"):
            self.engine.get_recommendation(EX_ID, USER_ID, [], {"rule_name": "nonexistent"})

    # --- Parameter forwarding ---

    def test_weight_increment_forwarded_to_rule(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert rec.structured_reasoning.recommended_weight == 110.0

    # --- Trend enrichment ---

    def test_trend_enrichment_added_with_sufficient_history(self):
        history = [make_session(100 + i * 5, 5, days_ago=35 - i * 7) for i in range(6)]
        config = {"rule_name": "linear", "required_sets": 3, "required_reps": 5}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert "trend" in rec.structured_reasoning.extra
        trend = rec.structured_reasoning.extra["trend"]
        assert "classification" in trend
        assert "slope" in trend
        assert "p_value" in trend

    def test_no_trend_enrichment_with_short_history(self):
        history = [make_session(100, 5, days_ago=0), make_session(105, 5, days_ago=7)]
        config = {"rule_name": "linear", "required_sets": 3, "required_reps": 5}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config)
        assert "trend" not in rec.structured_reasoning.extra

    def test_no_trend_enrichment_with_empty_history(self):
        config = {"rule_name": "linear"}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, [], config)
        assert "trend" not in rec.structured_reasoning.extra

    # --- Available rules ---

    def test_get_available_rules_returns_all_four(self):
        rules = self.engine.get_available_rules()
        assert set(rules) == {"linear", "double_progression", "rpe_based", "step_loading"}
