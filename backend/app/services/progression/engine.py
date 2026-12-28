from uuid import UUID
from typing import Optional
from .base import ProgressionRule, SessionData, Recommendation, UserProfile
from .linear import LinearProgressionRule
from .double_progression import DoubleProgressionRule
from .rpe_based import RPEBasedRule
from .step_loading import StepLoadingRule
from .statistics import StatisticalAnalyzer
from .profile_adjuster import ProfileAdjuster


RULE_REGISTRY: dict[str, type[ProgressionRule]] = {
    "linear": LinearProgressionRule,
    "double_progression": DoubleProgressionRule,
    "rpe_based": RPEBasedRule,
    "step_loading": StepLoadingRule,
}


class ProgressionEngine:
    """
    Orchestrator: given a user's rule config + exercise history, produce a Recommendation.
    The engine is stateless — it doesn't hold a DB session. The API layer fetches
    data and passes it in. This keeps the engine fully testable in isolation.
    """

    def __init__(self):
        self.analyzer = StatisticalAnalyzer()

    def get_recommendation(
        self,
        exercise_id: UUID,
        user_id: UUID,
        history: list[SessionData],
        rule_config: dict,
        user_profile: Optional[UserProfile] = None,
    ) -> Recommendation:
        """
        Main entry point.

        rule_config example:
            {"rule_name": "linear", "weight_increment": 5.0, "required_sets": 3, "required_reps": 5}

        If user_profile is provided, ProfileAdjuster modifies rule_config parameters
        before the rule runs. The four rule classes are never modified directly.
        """
        if user_profile is not None:
            rule_config = ProfileAdjuster().adjust(rule_config, user_profile)

        rule = self._build_rule(rule_config)
        recommendation = rule.evaluate(exercise_id, user_id, history)

        # Enrich the structured reasoning with statistical context
        if len(history) >= 3:
            trend = self.analyzer.calculate_trend(history, "estimated_1rm")
            if trend:
                recommendation.structured_reasoning.extra["trend"] = {
                    "classification": trend.classification,
                    "slope": trend.slope,
                    "p_value": trend.significance,
                }

        return recommendation

    def _build_rule(self, rule_config: dict) -> ProgressionRule:
        rule_name = rule_config.get("rule_name", "linear")
        rule_class = RULE_REGISTRY.get(rule_name)
        if rule_class is None:
            raise ValueError(f"Unknown rule: {rule_name!r}. Must be one of {list(RULE_REGISTRY)}")

        # Pass parameters from config to rule constructor, excluding rule_name
        params = {k: v for k, v in rule_config.items() if k != "rule_name"}
        return rule_class(**params)

    def get_available_rules(self) -> list[str]:
        return list(RULE_REGISTRY.keys())
