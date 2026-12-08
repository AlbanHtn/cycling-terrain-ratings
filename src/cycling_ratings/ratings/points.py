"""The reference, a points ranking over the last 12 months, and the uniform floor."""

from collections.abc import Sequence
from datetime import date, timedelta

import numpy as np

from cycling_ratings.evaluate import average_ranks
from cycling_ratings.forecasts import Finish

SCALE = (100, 70, 50, 40, 32, 24, 18, 12, 8, 5)
ONE_DAY_WEIGHT = 3.0
SECOND_TIER_WEIGHT = 0.5
WINDOW = timedelta(days=365)


class PointsRanking:
    """The strength of a rider is minus theta times the log of their rank by points."""

    def __init__(self, theta: float = 1.0, earned: Sequence[tuple[date, str, float]] = ()):
        self.theta = theta
        self._earned = list(earned)

    def copy(self) -> "PointsRanking":
        return PointsRanking(self.theta, self._earned)

    def update(self, finish: Finish) -> None:
        weight = ONE_DAY_WEIGHT if finish.kind == "one_day" else 1.0
        if finish.tier == "second":
            weight *= SECOND_TIER_WEIGHT
        self._earned += [
            (finish.ended, rider, SCALE[rank - 1] * weight)
            for rider, rank in finish.ranking
            if rank <= len(SCALE)
        ]

    def points(self, field: Sequence[str], start: date) -> np.ndarray:
        totals = dict.fromkeys(field, 0.0)
        for ended, rider, earned in self._earned:
            if rider in totals and ended >= start - WINDOW:
                totals[rider] += earned
        return np.array([totals[rider] for rider in field])

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        return -self.theta * np.log(average_ranks(-self.points(field, start)))


class Uniform:
    def copy(self) -> "Uniform":
        return Uniform()

    def update(self, finish: Finish) -> None:
        pass

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        return np.zeros(len(field))
