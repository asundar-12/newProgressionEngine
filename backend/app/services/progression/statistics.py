from dataclasses import dataclass
from typing import Literal, Optional
import numpy as np
from scipy import stats
from .base import SessionData


@dataclass
class DataPoint:
    date_ordinal: int  # days since epoch — numeric so we can do regression
    value: float


@dataclass
class Trend:
    metric: Literal["weight", "volume", "estimated_1rm"]
    slope: float           # lbs (or units) per day
    significance: float    # p-value from linear regression
    classification: Literal["progressing", "stalling", "regressing"]
    data_points: list[DataPoint]


class StatisticalAnalyzer:
    """
    Computes trends and aggregate metrics over exercise history.
    All methods are pure functions — no side effects, no DB access.
    """

    STALL_P_THRESHOLD = 0.05     # slope must be statistically significant to count as progress
    MIN_SESSIONS_FOR_TREND = 3   # need at least this many sessions to compute a trend

    @staticmethod
    def estimate_1rm(weight: float, reps: int) -> float:
        """
        Epley formula: the most widely used 1RM estimator.
        At reps=1 it returns weight exactly. Accuracy degrades above ~10 reps.
        """
        if reps == 1:
            return weight
        return weight * (1 + reps / 30)

    @staticmethod
    def calculate_volume(session: SessionData) -> float:
        """Total volume for a session = sum of weight × reps across all sets."""
        return sum(s.weight * s.reps for s in session.sets)

    @staticmethod
    def best_estimated_1rm(session: SessionData) -> float:
        """Estimated 1RM for a session — use the best set (highest e1RM)."""
        return max(
            StatisticalAnalyzer.estimate_1rm(s.weight, s.reps)
            for s in session.sets
        )

    @staticmethod
    def max_weight(session: SessionData) -> float:
        return max(s.weight for s in session.sets)

    def calculate_trend(
        self,
        history: list[SessionData],
        metric: Literal["weight", "volume", "estimated_1rm"],
        window: int = 6,
    ) -> Optional[Trend]:
        """
        Linear regression over the most recent `window` sessions.
        Returns None if not enough data.

        The slope tells you how many lbs/units you're gaining per day on average.
        The p-value tells you how confident we are the slope isn't just noise.
        """
        recent = history[-window:]
        if len(recent) < self.MIN_SESSIONS_FOR_TREND:
            return None

        data_points = []
        for session in recent:
            if metric == "weight":
                value = self.max_weight(session)
            elif metric == "volume":
                value = self.calculate_volume(session)
            else:  # estimated_1rm
                value = self.best_estimated_1rm(session)
            data_points.append(DataPoint(
                date_ordinal=session.date.toordinal(),
                value=value,
            ))

        x = np.array([dp.date_ordinal for dp in data_points])
        y = np.array([dp.value for dp in data_points])

        slope, _, _, p_value, _ = stats.linregress(x, y)

        # Classification logic:
        # - "progressing": slope is positive AND statistically significant
        # - "regressing": slope is negative AND statistically significant
        # - "stalling": slope is near-zero OR not statistically significant
        if p_value < self.STALL_P_THRESHOLD:
            classification = "progressing" if slope > 0 else "regressing"
        else:
            classification = "stalling"

        return Trend(
            metric=metric,
            slope=float(slope),
            significance=float(p_value),
            classification=classification,
            data_points=data_points,
        )

    def detect_stall(self, history: list[SessionData], window: int = 6) -> bool:
        """Returns True if the 1RM trend over the window is stalling or regressing."""
        trend = self.calculate_trend(history, "estimated_1rm", window)
        if trend is None:
            return False
        return trend.classification in ("stalling", "regressing")

    def compute_fatigue_indicators(self, history: list[SessionData]) -> dict:
        """
        Aggregate fatigue signals across a block.
        Returns RPE drift (positive = getting harder) and volume trend direction.
        """
        sessions_with_rpe = [s for s in history if s.avg_rpe is not None]
        rpe_drift = None
        if len(sessions_with_rpe) >= 2:
            first_half = sessions_with_rpe[:len(sessions_with_rpe) // 2]
            second_half = sessions_with_rpe[len(sessions_with_rpe) // 2:]
            avg_first = sum(s.avg_rpe for s in first_half) / len(first_half)
            avg_second = sum(s.avg_rpe for s in second_half) / len(second_half)
            rpe_drift = avg_second - avg_first  # positive = getting harder over time

        volume_trend = self.calculate_trend(history, "volume")

        return {
            "rpe_drift": rpe_drift,
            "volume_trend": volume_trend.classification if volume_trend else None,
            "total_sessions": len(history),
        }
