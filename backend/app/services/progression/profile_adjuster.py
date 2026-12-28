from app.services.progression.base import UserProfile


class ProfileAdjuster:
    """
    Stateless transformer that modifies a rule_config dict based on a UserProfile.

    Called in progression_service.py between rule config loading and engine dispatch.
    The four rule classes are never touched — they receive only parameters.

    Adjustment order (each step may further modify what the previous step set):
      1. primary_goal  — sets rep-range defaults for double_progression
      2. age           — reduces increments and extends hold periods for older lifters
      3. frequency     — reduces increments for high-frequency training
      4. experience    — caps increments for beginners
    """

    def adjust(self, rule_config: dict, profile: UserProfile) -> dict:
        """
        Return a modified copy of rule_config based on the user profile.
        Never mutates the input dict.
        """
        config = dict(rule_config)  # shallow copy — values are scalars, safe

        config = self._apply_goal(config, profile)
        config = self._apply_age(config, profile)
        config = self._apply_frequency(config, profile)
        config = self._apply_experience(config, profile)

        return config

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _apply_goal(self, config: dict, profile: UserProfile) -> dict:
        """
        Map primary_goal to default rep ranges for double_progression.
        Only modifies double_progression configs; other rules are unchanged.
        A rep range the user chose for the exercise takes priority over the goal.
        """
        if config.get("rule_name") != "double_progression":
            return config
        if profile.primary_goal is None:
            return config
        if "min_reps" in config or "max_reps" in config:
            return config

        rep_ranges = {
            "strength":    (3, 5),
            "hypertrophy": (8, 12),
            "endurance":   (15, 20),
        }
        if profile.primary_goal in rep_ranges:
            min_r, max_r = rep_ranges[profile.primary_goal]
            config = {**config, "min_reps": min_r, "max_reps": max_r}

        return config

    def _apply_age(self, config: dict, profile: UserProfile) -> dict:
        """
        Older lifters (40+) recover more slowly:
          - linear: halve weight_increment
          - step_loading: add one extra hold session
        """
        if profile.age is None or profile.age < 40:
            return config

        rule = config.get("rule_name")
        if rule == "linear" and "weight_increment" in config:
            config = {**config, "weight_increment": config["weight_increment"] / 2}
        elif rule == "step_loading" and "hold_sessions" in config:
            config = {**config, "hold_sessions": config["hold_sessions"] + 1}

        return config

    def _apply_frequency(self, config: dict, profile: UserProfile) -> dict:
        """
        High frequency (4+ sessions/week) means more cumulative fatigue per exercise.
        Reduce weight_increment by 25% across all rules that use it.
        """
        if profile.training_frequency_per_week is None:
            return config
        if profile.training_frequency_per_week < 4:
            return config
        if "weight_increment" not in config:
            return config

        return {**config, "weight_increment": config["weight_increment"] * 0.75}

    def _apply_experience(self, config: dict, profile: UserProfile) -> dict:
        """
        Beginners benefit from smaller jumps to build the movement pattern.
        Cap weight_increment at 2.5 for linear progression.
        """
        if profile.experience_level != "beginner":
            return config
        if config.get("rule_name") != "linear":
            return config
        if "weight_increment" not in config:
            return config

        return {**config, "weight_increment": min(config["weight_increment"], 2.5)}
