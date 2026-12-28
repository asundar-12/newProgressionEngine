"""
Unit tests for ProgressionEngine + ProfileAdjuster integration.
Verifies that profile-adjusted configs reach the rule layer correctly.
All tests are pure — no DB, no HTTP.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.services.progression.base import SessionData, SetData, UserProfile
from app.services.progression.engine import ProgressionEngine


EX_ID = uuid4()
USER_ID = uuid4()


def make_session(weight: float, reps: int, n_sets: int = 3, days_ago: int = 0) -> SessionData:
    sets = [SetData(set_number=i + 1, weight=weight, reps=reps) for i in range(n_sets)]
    return SessionData(
        session_id=uuid4(),
        date=datetime.now(timezone.utc) - timedelta(days=days_ago),
        sets=sets,
    )


class TestEngineWithProfile:
    def setup_method(self):
        self.engine = ProgressionEngine()

    # --- Goal modifies rep range passed to double_progression ---

    def test_strength_goal_sets_3_to_5_reps_for_double_progression(self):
        # 5 reps is below the default 8–12 range, but tops out the 3–5 strength range
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        profile = UserProfile(primary_goal="strength")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        # With strength goal: max_reps=5, all sets hit 5 reps → weight should increase
        assert rec.structured_reasoning.recommended_weight == 105.0

    def test_hypertrophy_goal_holds_when_reps_below_max(self):
        # 8 reps with hypertrophy goal (max=12) → not yet at max → hold and increase reps
        history = [make_session(100, 8, n_sets=3)]
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        profile = UserProfile(primary_goal="hypertrophy")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        # hypertrophy: min=8, max=12 — 8 reps is at min, not max → hold weight
        assert rec.structured_reasoning.recommended_weight == 100.0

    # --- Age reduces increment reaching the rule ---

    def test_age_40_halves_increment_in_linear_rule(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        # intermediate prevents the beginner cap from obscuring the age-halving result
        profile = UserProfile(age=40, experience_level="intermediate")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        # increment halved: 10 → 5 → recommended = 105
        assert rec.structured_reasoning.recommended_weight == 105.0

    def test_age_39_uses_full_increment(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        profile = UserProfile(age=39, experience_level="intermediate")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        assert rec.structured_reasoning.recommended_weight == 110.0

    # --- Frequency reduces increment ---

    def test_high_frequency_reduces_increment_by_25_percent(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 8.0, "required_sets": 3, "required_reps": 5}
        profile = UserProfile(training_frequency_per_week=4, experience_level="intermediate")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        # 8.0 × 0.75 = 6.0 → recommended = 106.0
        assert rec.structured_reasoning.recommended_weight == 106.0

    # --- Beginner caps increment ---

    def test_beginner_caps_linear_increment_at_2_5(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        profile = UserProfile(experience_level="beginner")
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        # 5.0 capped to 2.5 → recommended = 102.5
        assert rec.structured_reasoning.recommended_weight == 102.5

    # --- No profile falls back to raw config ---

    def test_no_profile_uses_config_as_is(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        rec = self.engine.get_recommendation(EX_ID, USER_ID, history, config, user_profile=None)
        assert rec.structured_reasoning.recommended_weight == 105.0

    # --- Profile does not mutate original config ---

    def test_engine_does_not_mutate_original_config(self):
        history = [make_session(100, 5, n_sets=3)]
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        original = dict(config)
        profile = UserProfile(age=40, training_frequency_per_week=5, experience_level="beginner")
        self.engine.get_recommendation(EX_ID, USER_ID, history, config, profile)
        assert config == original
