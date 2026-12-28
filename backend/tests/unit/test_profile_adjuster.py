"""
Unit tests for ProfileAdjuster.
All tests are pure — no DB, no HTTP, no external calls.
Adjustments are applied in order: goal → age → frequency → experience.
"""
import pytest

from app.services.progression.base import UserProfile
from app.services.progression.profile_adjuster import ProfileAdjuster


def adjust(rule_config: dict, **profile_kwargs) -> dict:
    profile = UserProfile(**profile_kwargs)
    return ProfileAdjuster().adjust(rule_config, profile)


# ============================================================
# Goal adjustments — double_progression rep ranges
# ============================================================

class TestGoalAdjustment:
    def test_strength_sets_3_to_5_rep_range(self):
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        result = adjust(config, primary_goal="strength")
        assert result["min_reps"] == 3
        assert result["max_reps"] == 5

    def test_hypertrophy_sets_8_to_12_rep_range(self):
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        result = adjust(config, primary_goal="hypertrophy")
        assert result["min_reps"] == 8
        assert result["max_reps"] == 12

    def test_endurance_sets_15_to_20_rep_range(self):
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        result = adjust(config, primary_goal="endurance")
        assert result["min_reps"] == 15
        assert result["max_reps"] == 20

    @pytest.mark.parametrize("chosen", [{"min_reps": 6, "max_reps": 10}, {"min_reps": 6}, {"max_reps": 10}])
    def test_chosen_rep_range_takes_priority_over_goal(self, chosen):
        config = {"rule_name": "double_progression", **chosen}
        assert adjust(config, primary_goal="strength") == config

    def test_goal_does_not_affect_linear_rule(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        # intermediate prevents the beginner cap from interfering with this isolated assertion
        result = adjust(config, primary_goal="strength", experience_level="intermediate")
        assert result == config

    def test_no_goal_leaves_rep_range_unchanged(self):
        config = {"rule_name": "double_progression", "min_reps": 8, "max_reps": 12, "weight_increment": 5.0}
        result = adjust(config, primary_goal=None)
        assert result["min_reps"] == 8
        assert result["max_reps"] == 12


# ============================================================
# Age adjustments
# ============================================================

class TestAgeAdjustment:
    def test_age_40_halves_linear_weight_increment(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, age=40)
        assert result["weight_increment"] == 2.5

    def test_age_39_does_not_halve_linear_weight_increment(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, age=39, experience_level="intermediate")
        assert result["weight_increment"] == 5.0

    def test_age_40_adds_hold_session_for_step_loading(self):
        config = {"rule_name": "step_loading", "hold_sessions": 3, "weight_increment": 5.0}
        result = adjust(config, age=40)
        assert result["hold_sessions"] == 4

    def test_age_55_adds_one_hold_session(self):
        config = {"rule_name": "step_loading", "hold_sessions": 2, "weight_increment": 5.0}
        result = adjust(config, age=55)
        assert result["hold_sessions"] == 3

    def test_age_none_leaves_config_unchanged(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, age=None, experience_level="intermediate")
        assert result["weight_increment"] == 5.0

    def test_age_40_does_not_affect_rpe_rule(self):
        config = {"rule_name": "rpe_based", "target_rpe": 8.0, "weight_increment": 5.0, "session_window": 3}
        result = adjust(config, age=40)
        # age only affects linear and step_loading — rpe_based weight_increment unchanged
        assert result["weight_increment"] == 5.0


# ============================================================
# Frequency adjustments
# ============================================================

class TestFrequencyAdjustment:
    def test_frequency_4_reduces_increment_by_25_percent(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, training_frequency_per_week=4, experience_level="intermediate")
        assert result["weight_increment"] == pytest.approx(3.75)

    def test_frequency_3_does_not_reduce_increment(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, training_frequency_per_week=3, experience_level="intermediate")
        assert result["weight_increment"] == 5.0

    def test_frequency_7_reduces_increment_by_25_percent(self):
        config = {"rule_name": "step_loading", "hold_sessions": 3, "weight_increment": 10.0}
        result = adjust(config, training_frequency_per_week=7)
        assert result["weight_increment"] == pytest.approx(7.5)

    def test_frequency_none_leaves_increment_unchanged(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, training_frequency_per_week=None, experience_level="intermediate")
        assert result["weight_increment"] == 5.0

    def test_frequency_skipped_when_no_weight_increment_key(self):
        config = {"rule_name": "double_progression", "min_reps": 8, "max_reps": 12}
        result = adjust(config, training_frequency_per_week=5)
        assert result == config


# ============================================================
# Experience adjustments
# ============================================================

class TestExperienceAdjustment:
    def test_beginner_caps_linear_increment_at_2_5(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, experience_level="beginner")
        assert result["weight_increment"] == 2.5

    def test_beginner_does_not_raise_increment_below_2_5(self):
        config = {"rule_name": "linear", "weight_increment": 1.25, "required_sets": 3, "required_reps": 5}
        result = adjust(config, experience_level="beginner")
        assert result["weight_increment"] == 1.25

    def test_intermediate_does_not_cap_increment(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, experience_level="intermediate")
        assert result["weight_increment"] == 5.0

    def test_advanced_does_not_cap_increment(self):
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, experience_level="advanced")
        assert result["weight_increment"] == 10.0

    def test_beginner_does_not_affect_step_loading(self):
        config = {"rule_name": "step_loading", "hold_sessions": 3, "weight_increment": 5.0}
        result = adjust(config, experience_level="beginner")
        assert result["weight_increment"] == 5.0


# ============================================================
# Composition — adjustments stack correctly
# ============================================================

class TestAdjustmentComposition:
    def test_age_and_frequency_both_reduce_increment(self):
        # age 40: 5.0 → 2.5; frequency 4: 2.5 × 0.75 = 1.875
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, age=40, training_frequency_per_week=4)
        assert result["weight_increment"] == pytest.approx(1.875)

    def test_age_frequency_and_beginner_stack(self):
        # age 40: 5.0 → 2.5; frequency 4: 2.5 × 0.75 = 1.875; beginner: min(1.875, 2.5) = 1.875
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        result = adjust(config, age=40, training_frequency_per_week=4, experience_level="beginner")
        assert result["weight_increment"] == pytest.approx(1.875)

    def test_strength_goal_and_age_on_double_progression(self):
        # goal sets rep range; age has no effect on double_progression
        config = {"rule_name": "double_progression", "weight_increment": 5.0}
        result = adjust(config, primary_goal="strength", age=45)
        assert result["min_reps"] == 3
        assert result["max_reps"] == 5
        assert result["weight_increment"] == 5.0

    def test_never_mutates_input_config(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        original = dict(config)
        adjust(config, age=40, training_frequency_per_week=5, experience_level="beginner")
        assert config == original


# ============================================================
# No-op — empty or None profile
# ============================================================

class TestNoOpProfile:
    def test_intermediate_profile_with_no_optional_fields_returns_unchanged_config(self):
        config = {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}
        # intermediate + all optional fields None → no adjustment applies
        result = ProfileAdjuster().adjust(config, UserProfile(experience_level="intermediate"))
        assert result == config

    def test_default_profile_is_beginner_experience(self):
        # UserProfile() defaults experience_level to "beginner", so linear increment is capped at 2.5
        config = {"rule_name": "linear", "weight_increment": 10.0, "required_sets": 3, "required_reps": 5}
        result = ProfileAdjuster().adjust(config, UserProfile())
        assert result["weight_increment"] == 2.5
