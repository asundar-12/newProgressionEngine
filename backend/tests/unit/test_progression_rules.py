"""
Unit tests for all four progression rules.
All tests use deterministic inputs — no DB, no HTTP, no randomness.
"""
import inspect

import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.schemas.progression import (
    DoubleProgressionConfig,
    LinearProgressionConfig,
    RPEBasedConfig,
    StepLoadingConfig,
)
from app.services.progression.base import SessionData, SetData
from app.services.progression.linear import LinearProgressionRule
from app.services.progression.double_progression import DoubleProgressionRule
from app.services.progression.rpe_based import RPEBasedRule
from app.services.progression.step_loading import StepLoadingRule
from app.services.progression.statistics import StatisticalAnalyzer


# --- Helpers ---

def make_session(weight: float, reps: int, n_sets: int = 3, rpe: float = None, days_ago: int = 0) -> SessionData:
    sets = [SetData(set_number=i+1, weight=weight, reps=reps, rpe=rpe) for i in range(n_sets)]
    return SessionData(
        session_id=uuid4(),
        date=datetime.now(timezone.utc) - timedelta(days=days_ago),
        sets=sets,
    )

def make_mixed_session(*sets: tuple, days_ago: int = 0) -> SessionData:
    """Build a session from (weight, reps) or (weight, reps, rpe) tuples, in the order performed."""
    return SessionData(
        session_id=uuid4(),
        date=datetime.now(timezone.utc) - timedelta(days=days_ago),
        sets=[SetData(i + 1, *s) for i, s in enumerate(sets)],
    )


EX_ID = uuid4()
USER_ID = uuid4()


# ============================================================
# Linear Progression Tests
# ============================================================

class TestLinearProgressionRule:
    def setup_method(self):
        self.rule = LinearProgressionRule(weight_increment=5.0, required_sets=3, required_reps=5)

    def test_increases_weight_when_all_sets_complete(self):
        history = [make_session(100, 5, n_sets=3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 105.0
        assert rec.structured_reasoning.trigger_condition == "all_sets_completed"
        assert rec.confidence >= 0.9

    def test_holds_weight_when_sets_incomplete(self):
        history = [make_session(100, 3, n_sets=3)]  # only 3 reps, need 5
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 100.0
        assert rec.structured_reasoning.trigger_condition == "incomplete_sets"

    def test_holds_weight_on_two_consecutive_failures(self):
        history = [
            make_session(100, 3, n_sets=3, days_ago=7),
            make_session(100, 3, n_sets=3, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "consecutive_failures"
        assert rec.structured_reasoning.recommended_weight == 100.0

    def test_empty_history_returns_no_history(self):
        rec = self.rule.evaluate(EX_ID, USER_ID, [])
        assert rec.structured_reasoning.trigger_condition == "no_history"
        assert rec.confidence == 0.0

    def test_one_failure_then_success_increases_weight(self):
        history = [
            make_session(100, 3, n_sets=3, days_ago=7),  # failure
            make_session(100, 5, n_sets=3, days_ago=0),  # success
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 105.0


# ============================================================
# Double Progression Tests
# ============================================================

class TestDoubleProgressionRule:
    def setup_method(self):
        self.rule = DoubleProgressionRule(min_reps=8, max_reps=12, weight_increment=5.0)

    def test_increases_weight_when_all_sets_at_max_reps(self):
        history = [make_session(100, 12, n_sets=3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 105.0
        assert rec.structured_reasoning.trigger_condition == "max_reps_reached"

    def test_holds_weight_and_adds_reps_within_range(self):
        history = [make_session(100, 10, n_sets=3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 100.0
        assert rec.structured_reasoning.trigger_condition == "within_rep_range"

    def test_reduces_weight_on_two_consecutive_min_rep_failures(self):
        history = [
            make_session(100, 6, n_sets=3, days_ago=7),  # below min
            make_session(100, 6, n_sets=3, days_ago=0),  # below min
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 95.0
        assert rec.structured_reasoning.trigger_condition == "consecutive_min_rep_failures"

    def test_never_reduces_weight_to_zero_or_below(self):
        history = [
            make_session(5, 6, n_sets=3, days_ago=7),
            make_session(5, 6, n_sets=3, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "consecutive_min_rep_failures"
        assert rec.structured_reasoning.recommended_weight == 5
        assert rec.recommendation_text.startswith("Maintain 5 lbs")

    def test_invalid_config_raises(self):
        with pytest.raises(ValueError):
            DoubleProgressionRule(min_reps=12, max_reps=8)

    def test_empty_history(self):
        rec = self.rule.evaluate(EX_ID, USER_ID, [])
        assert rec.confidence == 0.0


# ============================================================
# RPE-Based Rule Tests
# ============================================================

class TestRPEBasedRule:
    def setup_method(self):
        self.rule = RPEBasedRule(target_rpe=8.0, weight_increment=5.0, session_window=3)

    def test_increases_weight_when_rpe_below_target(self):
        history = [
            make_session(100, 5, rpe=6.5, days_ago=14),
            make_session(100, 5, rpe=6.5, days_ago=7),
            make_session(100, 5, rpe=6.5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_below_target"
        # 1.5 points × 5 lbs = 7.5, capped at 5% of 100 = 5
        assert rec.structured_reasoning.recommended_weight == 105.0
        assert rec.structured_reasoning.extra["points_below_target"] == 1.5
        assert rec.structured_reasoning.extra["max_increase"] == 5.0
        assert rec.structured_reasoning.extra["weight_increase"] == 5.0

    @pytest.mark.parametrize("rpe, expected_increase", [
        (7.0, 5.0),    # 1 point = 5
        (6.5, 5.0),    # 1.5 points = 7.5, rounds down to 5
        (6.0, 10.0),   # 2 points = 10
        (4.0, 10.0),   # 4 points = 20, capped at 2 × weight_increment
    ])
    def test_increase_scales_with_rpe_difference(self, rpe, expected_increase):
        history = [make_session(300, 5, rpe=rpe, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 300 + expected_increase

    @pytest.mark.parametrize("config, weight, rpe, expected_increase", [
        ({}, 225, 6.0, 10.0),   # 2 × increment (10) is less than 5% (11.25)
        ({}, 150, 6.0, 5.0),    # 5% (7.5) is less than 2 × increment, rounds down to 5
        ({"equipment_increment": 2.5}, 95, 6.0, 2.5),   # 5% = 4.75, rounds down to 2.5
        ({"weight_increment": 2.5, "equipment_increment": 2.5}, 200, 5.0, 5.0),
        ({"max_increase_multiplier": 3.0, "max_increase_percent": 10.0}, 300, 4.0, 15.0),
    ])
    def test_increase_respects_cap_and_equipment(self, config, weight, rpe, expected_increase):
        rule = RPEBasedRule(target_rpe=8.0, **config)
        history = [make_session(weight, 5, rpe=rpe, days_ago=14 - i * 7) for i in range(3)]
        rec = rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_below_target"
        assert rec.structured_reasoning.recommended_weight == weight + expected_increase

    @pytest.mark.parametrize("config, weight, rpe", [
        ({}, 95, 6.0),                            # 5% = 4.75, under a 5 lb jump
        ({"weight_increment": 3.75}, 300, 7.0),   # 1 point = 3.75, under a 5 lb jump
    ])
    def test_holds_when_no_increment_fits(self, config, weight, rpe):
        rule = RPEBasedRule(target_rpe=8.0, **config)
        history = [make_session(weight, 5, rpe=rpe, days_ago=14 - i * 7) for i in range(3)]
        rec = rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "no_increment_fits"
        assert rec.structured_reasoning.recommended_weight == weight
        assert rec.structured_reasoning.extra["weight_increase"] == 0

    @pytest.mark.parametrize("config, weight, expected_weight", [
        ({}, 300, 285),                             # 5% = 15
        ({}, 225, 215),                             # 5% = 11.25, nearest step is 10
        ({}, 150, 140),                             # 5% = 7.5, a tie goes lighter
        ({}, 40, 35),                               # 5% = 2, minimum one 5 lb step
        ({"reduction_percent": 10.0}, 200, 180),
    ])
    def test_reduction_is_a_percentage_of_current_weight(self, config, weight, expected_weight):
        rule = RPEBasedRule(target_rpe=8.0, **config)
        history = [make_session(weight, 5, rpe=9.5, days_ago=14 - i * 7) for i in range(3)]
        rec = rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_far_above_target"
        assert rec.structured_reasoning.recommended_weight == expected_weight
        assert rec.structured_reasoning.extra["weight_reduction"] == weight - expected_weight

    def test_thresholds_are_configurable(self):
        rule = RPEBasedRule(drift_threshold=0.5, reduce_threshold=1.0, min_sessions_to_reduce=1)
        easy = rule.evaluate(EX_ID, USER_ID, [make_session(200, 5, rpe=7.0)])
        hard = rule.evaluate(EX_ID, USER_ID, [make_session(200, 5, rpe=9.0)])
        slightly_hard = rule.evaluate(EX_ID, USER_ID, [make_session(200, 5, rpe=8.5)])
        assert easy.structured_reasoning.trigger_condition == "rpe_below_target"
        assert hard.structured_reasoning.trigger_condition == "rpe_far_above_target"
        assert slightly_hard.structured_reasoning.trigger_condition == "rpe_above_target"

    def test_warm_up_rpe_does_not_dilute_working_set_rpe(self):
        # Averaging every set would give RPE 6 and wrongly suggest an increase
        rec = self.rule.evaluate(EX_ID, USER_ID, [make_mixed_session((60, 5, 3), (100, 5, 9))])
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.extra["actual_avg_rpe"] == 9.0

    def test_one_top_set_with_completed_backoffs_can_increase(self):
        history = [make_mixed_session((135, 3, 4), (200, 5, 7), (160, 5, 6), (160, 5, 6))]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_below_target"
        assert rec.structured_reasoning.recommended_weight == 205.0

    @pytest.mark.parametrize("config, sets, missed", [
        # A logged back-off set missed its reps
        ({}, [(200, 5, 7), (160, 5, 6), (160, 3, 6)], "1 back-off set(s) fell short of 5 reps"),
        # A second set at the top weight missed its reps
        ({}, [(200, 5, 7), (200, 4, 7)], "1 working set(s) fell short of 5 reps"),
        # A prescribed back-off set was never logged
        ({"backoff_sets": 2}, [(200, 5, 7), (160, 5, 6)], "1 of 2 back-off set(s) logged"),
        # Back-off sets have their own rep target
        ({"backoff_reps": 8}, [(200, 5, 7), (160, 5, 6)], "1 back-off set(s) fell short of 8 reps"),
        # More than one top set required
        ({"required_sets": 3}, [(200, 5, 7)], "1 of 3 working set(s) logged"),
    ])
    def test_missed_prescribed_work_blocks_increase(self, config, sets, missed):
        rec = RPEBasedRule(**config).evaluate(EX_ID, USER_ID, [make_mixed_session(*sets)])
        assert rec.structured_reasoning.trigger_condition == "incomplete_sets"
        assert rec.structured_reasoning.recommended_weight == 200
        assert rec.structured_reasoning.extra["missed_work"] == missed

    def test_increase_uses_smaller_of_average_and_latest(self):
        # avg = 6.0 (2 points easy), latest = 7.0 (1 point easy) → sized on 1 point
        history = [
            make_session(100, 5, rpe=5.5, days_ago=14),
            make_session(100, 5, rpe=5.5, days_ago=7),
            make_session(105, 5, rpe=7.0, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.recommended_weight == 110.0

    def test_missed_reps_block_increase_even_when_rpe_is_low(self):
        history = [make_session(100, 3, rpe=6.0, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "incomplete_sets"
        assert rec.structured_reasoning.recommended_weight == 100.0

    def test_missed_reps_do_not_block_a_reduction(self):
        history = [make_session(100, 3, rpe=10.0, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_far_above_target"
        assert rec.structured_reasoning.recommended_weight == 95.0

    def test_reduce_threshold_below_drift_threshold_raises(self):
        with pytest.raises(ValueError):
            RPEBasedRule(drift_threshold=1.0, reduce_threshold=0.5)

    def test_reduces_weight_when_rpe_far_above_target(self):
        # avg RPE = 9.5 → drift = +1.5 (inclusive boundary) → reduce
        history = [
            make_session(100, 5, rpe=9.5, days_ago=14),
            make_session(100, 5, rpe=9.5, days_ago=7),
            make_session(100, 5, rpe=9.5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_far_above_target"
        assert rec.structured_reasoning.recommended_weight == 95.0

    def test_holds_weight_when_rpe_moderately_above_target(self):
        # avg RPE = 9.25 → drift = +1.25 → hard, but not hard enough to cut
        history = [make_session(100, 5, rpe=9.25, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.recommended_weight == 100.0

    def test_single_hard_session_does_not_reduce(self):
        rec = self.rule.evaluate(EX_ID, USER_ID, [make_session(100, 5, rpe=10.0)])
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.recommended_weight == 100.0

    def test_single_session_window_can_reduce(self):
        rule = RPEBasedRule(target_rpe=8.0, weight_increment=5.0, session_window=1)
        rec = rule.evaluate(EX_ID, USER_ID, [make_session(100, 5, rpe=10.0)])
        assert rec.structured_reasoning.trigger_condition == "rpe_far_above_target"
        assert rec.structured_reasoning.recommended_weight == 95.0

    def test_does_not_reduce_again_once_latest_session_recovers(self):
        # Already cut to 95 and it feels fine; the average is still +1.5
        history = [
            make_session(100, 5, rpe=10.0, days_ago=14),
            make_session(100, 5, rpe=10.0, days_ago=7),
            make_session(95, 5, rpe=8.5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.recommended_weight == 95.0

    def test_does_not_increase_when_latest_session_is_on_target(self):
        # Already raised to 105 and it is on target; the average is still -1.0
        history = [
            make_session(100, 5, rpe=6.5, days_ago=14),
            make_session(100, 5, rpe=6.5, days_ago=7),
            make_session(105, 5, rpe=8.0, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_below_target_not_confirmed"
        assert rec.structured_reasoning.recommended_weight == 105.0
        assert rec.structured_reasoning.extra["latest_session_drift"] == 0.0

    def test_never_reduces_weight_to_zero_or_below(self):
        history = [make_session(5, 5, rpe=10.0, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.recommended_weight == 5

    def test_no_recommendation_when_one_set_is_missing_rpe(self):
        session = make_session(100, 5, rpe=6.5)
        session.sets[1].rpe = None
        rec = self.rule.evaluate(EX_ID, USER_ID, [session])
        assert rec.structured_reasoning.trigger_condition == "missing_rpe_data"
        assert rec.structured_reasoning.recommended_weight is None

    def test_empty_history(self):
        rec = self.rule.evaluate(EX_ID, USER_ID, [])
        assert rec.structured_reasoning.trigger_condition == "no_history"

    def test_no_recommendation_when_rpe_missing(self):
        history = [make_session(100, 5, rpe=None)]  # no RPE logged
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "missing_rpe_data"
        assert rec.confidence == 0.0

    def test_on_target_rpe_holds_weight(self):
        history = [
            make_session(100, 5, rpe=8.0, days_ago=14),
            make_session(100, 5, rpe=8.0, days_ago=7),
            make_session(100, 5, rpe=8.0, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_on_target"


# ============================================================
# Step Loading Tests
# ============================================================

class TestStepLoadingRule:
    def setup_method(self):
        self.rule = StepLoadingRule(hold_sessions=3, weight_increment=5.0)

    def test_increases_weight_after_hold_period(self):
        history = [
            make_session(100, 5, days_ago=14),
            make_session(100, 5, days_ago=7),
            make_session(100, 5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_complete"
        assert rec.structured_reasoning.recommended_weight == 105.0

    def test_holds_within_hold_period(self):
        history = [
            make_session(100, 5, days_ago=7),
            make_session(100, 5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "within_hold_period"
        assert rec.structured_reasoning.extra["sessions_remaining"] == 1

    def test_resets_count_on_weight_change(self):
        history = [
            make_session(95, 5, days_ago=21),   # old weight
            make_session(95, 5, days_ago=14),   # old weight
            make_session(95, 5, days_ago=7),    # old weight — would trigger at 95
            make_session(100, 5, days_ago=0),   # weight increased, count resets
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        # Only 1 session at 100, so within hold period
        assert rec.structured_reasoning.trigger_condition == "within_hold_period"
        assert rec.structured_reasoning.extra["consecutive_count"] == 1

    def test_failed_sessions_do_not_complete_hold_period(self):
        history = [make_session(100, 1, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_extended"
        assert rec.structured_reasoning.recommended_weight == 100.0
        assert rec.structured_reasoning.extra["consecutive_count"] == 0
        assert rec.structured_reasoning.extra["sessions_at_weight"] == 3
        assert rec.structured_reasoning.extra["sessions_remaining"] == 3

    def test_failed_session_restarts_the_count(self):
        history = [
            make_session(100, 5, days_ago=21),
            make_session(100, 5, days_ago=14),
            make_session(100, 3, days_ago=7),   # missed reps
            make_session(100, 5, days_ago=0),
        ]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_extended"
        assert rec.structured_reasoning.extra["consecutive_count"] == 1
        assert rec.structured_reasoning.extra["sessions_remaining"] == 2

    def test_one_top_set_per_session_qualifies_by_default(self):
        history = [make_mixed_session((50, 5), (100, 5), (80, 5), days_ago=d) for d in (14, 7, 0)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_complete"

    def test_missed_backoff_set_breaks_the_streak(self):
        history = [make_mixed_session((100, 5), (80, 5), days_ago=d) for d in (14, 7)]
        history.append(make_mixed_session((100, 5), (80, 2)))
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_extended"
        assert rec.structured_reasoning.extra["consecutive_count"] == 0

    def test_lighter_sets_do_not_count_as_top_sets(self):
        rule = StepLoadingRule(hold_sessions=3, required_sets=3)
        history = [make_mixed_session((50, 5), (50, 5), (100, 5), days_ago=d) for d in (14, 7, 0)]
        rec = rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_extended"

    def test_custom_prescription_is_respected(self):
        rule = StepLoadingRule(hold_sessions=2, required_sets=2, required_reps=3)
        history = [make_session(100, 3, n_sets=2, days_ago=d) for d in (7, 0)]
        rec = rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "hold_period_complete"

    def test_empty_history(self):
        rec = self.rule.evaluate(EX_ID, USER_ID, [])
        assert rec.structured_reasoning.trigger_condition == "no_history"


# ============================================================
# Statistical Analyzer Tests
# ============================================================

class TestStatisticalAnalyzer:
    def setup_method(self):
        self.analyzer = StatisticalAnalyzer()

    def test_estimate_1rm_epley(self):
        # 225 lbs × 5 reps → 225 × (1 + 5/30) = 262.5
        assert self.analyzer.estimate_1rm(225, 5) == pytest.approx(262.5)

    def test_estimate_1rm_single_rep(self):
        assert self.analyzer.estimate_1rm(300, 1) == 300.0

    def test_calculate_volume(self):
        session = make_session(100, 5, n_sets=3)
        assert self.analyzer.calculate_volume(session) == pytest.approx(1500.0)

    def test_trend_detects_progression(self):
        # Clear upward trend over 6 sessions
        history = [make_session(100 + i * 5, 5, days_ago=35 - i * 7) for i in range(6)]
        trend = self.analyzer.calculate_trend(history, "weight")
        assert trend is not None
        assert trend.classification == "progressing"

    def test_trend_returns_none_with_insufficient_data(self):
        history = [make_session(100, 5)]
        trend = self.analyzer.calculate_trend(history, "weight")
        assert trend is None

    def test_detect_stall_flat_data(self):
        history = [make_session(100, 5, days_ago=35 - i * 7) for i in range(6)]
        # All same weight → stalling
        assert self.analyzer.detect_stall(history)

    def test_detect_stall_insufficient_data_returns_false(self):
        history = [make_session(100, 5, days_ago=7), make_session(105, 5, days_ago=0)]
        assert self.analyzer.detect_stall(history) is False

    def test_trend_detects_regression(self):
        # Clear downward trend
        history = [make_session(130 - i * 5, 5, days_ago=35 - i * 7) for i in range(6)]
        trend = self.analyzer.calculate_trend(history, "weight")
        assert trend is not None
        assert trend.classification == "regressing"

    def test_best_estimated_1rm_picks_highest(self):
        session = SessionData(
            session_id=uuid4(),
            date=datetime.now(timezone.utc),
            sets=[
                SetData(set_number=1, weight=100, reps=10),  # e1RM = 133.3
                SetData(set_number=2, weight=120, reps=3),   # e1RM = 132.0
            ],
        )
        assert self.analyzer.best_estimated_1rm(session) == pytest.approx(100 * (1 + 10 / 30))

    def test_compute_fatigue_indicators_with_rpe(self):
        history = [
            make_session(100, 5, rpe=7.0, days_ago=35 - i * 7) for i in range(6)
        ]
        # Override second half to have higher RPE
        history[3] = make_session(100, 5, rpe=9.0, days_ago=14)
        history[4] = make_session(100, 5, rpe=9.0, days_ago=7)
        history[5] = make_session(100, 5, rpe=9.0, days_ago=0)
        result = self.analyzer.compute_fatigue_indicators(history)
        assert result["rpe_drift"] is not None
        assert result["rpe_drift"] > 0  # getting harder
        assert result["total_sessions"] == 6

    def test_compute_fatigue_indicators_no_rpe(self):
        history = [make_session(100, 5, days_ago=35 - i * 7) for i in range(6)]
        result = self.analyzer.compute_fatigue_indicators(history)
        assert result["rpe_drift"] is None


# ============================================================
# RPE Boundary Tests
# ============================================================

class TestRPEBoundary:
    """Tests for RPE drift exactly at the ±1.0 threshold boundaries."""

    def setup_method(self):
        self.rule = RPEBasedRule(target_rpe=8.0, weight_increment=5.0, session_window=3)

    def test_rpe_drift_exactly_minus_one_triggers_increase(self):
        # avg RPE = 7.0 → drift = -1.0 → should trigger increase
        history = [make_session(100, 5, rpe=7.0, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_below_target"
        assert rec.structured_reasoning.recommended_weight == 105.0

    def test_rpe_drift_exactly_plus_one_triggers_hold(self):
        # avg RPE = 9.0 → drift = +1.0 → should hold
        history = [make_session(100, 5, rpe=9.0, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_above_target"
        assert rec.structured_reasoning.recommended_weight == 100.0

    def test_rpe_drift_just_inside_threshold_is_on_target(self):
        # avg RPE = 7.1 → drift = -0.9 → within ±1.0 → on_target
        history = [make_session(100, 5, rpe=7.1, days_ago=14 - i * 7) for i in range(3)]
        rec = self.rule.evaluate(EX_ID, USER_ID, history)
        assert rec.structured_reasoning.trigger_condition == "rpe_on_target"


# ============================================================
# Config schema / rule parity
# ============================================================

@pytest.mark.parametrize("schema, rule_class", [
    (LinearProgressionConfig, LinearProgressionRule),
    (DoubleProgressionConfig, DoubleProgressionRule),
    (RPEBasedConfig, RPEBasedRule),
    (StepLoadingConfig, StepLoadingRule),
])
def test_config_schema_defaults_match_rule_defaults(schema, rule_class):
    """The API schema and the rule constructor must accept the same settings with the same defaults."""
    schema_defaults = schema().model_dump(exclude={"rule_name"})
    params = inspect.signature(rule_class).parameters
    assert schema_defaults == {name: p.default for name, p in params.items()}


def test_rpe_schema_rejects_reduce_threshold_below_drift_threshold():
    with pytest.raises(ValueError):
        RPEBasedConfig(drift_threshold=1.0, reduce_threshold=0.5)
