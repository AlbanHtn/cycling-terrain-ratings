"""A multi-rider Elo whose step is the variance of the rider.

The rules are in docs/decisions.md, "The global Elo".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

from cycling_ratings.forecasts import Finish


@dataclass(frozen=True)
class Setting:
    # variance of a new rider
    v0: float
    # the number of duels a finish counts for
    m: float
    # the places read; None for all of them
    places: int | None = None
    # in days; None for no decay
    half_life: int | None = None


class Elo:
    """The log strength of a rider is their rating, before beta."""

    def __init__(self, setting: Setting, riders: dict | None = None):
        self.setting = setting
        # rider_id: (rating, variance, day of the last finish)
        self._riders = dict(riders or {})

    def copy(self) -> "Elo":
        return Elo(self.setting, self._riders)

    def _at(self, riders: Sequence[str], day: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Ratings, variances and last days of riders, aged to a day."""
        new = (0.0, self.setting.v0, day)
        found = np.array([self._riders.get(rider, new) for rider in riders])
        rating, variance, last = found[:, 0], found[:, 1], found[:, 2]
        if self.setting.half_life is not None:
            left = 0.5 ** (np.maximum(day - last, 0) / self.setting.half_life)
            rating = rating * left
            variance = self.setting.v0 - (self.setting.v0 - variance) * left**2
        return rating, variance, np.maximum(last, day)

    def update(self, finish: Finish) -> None:
        if len(finish.ranking) < 2:
            return
        riders = [rider for rider, _ in finish.ranking]
        ranks = np.array([rank for _, rank in finish.ranking])
        rating, variance, last = self._at(riders, finish.ended.toordinal())

        expected = 1 / (1 + np.exp(rating[None, :] - rating[:, None]))
        result = (ranks[:, None] < ranks[None, :]) + 0.5 * (ranks[:, None] == ranks[None, :])
        counted = ~np.eye(len(riders), dtype=bool)
        if self.setting.places is not None:
            counted &= np.minimum.outer(ranks, ranks) <= self.setting.places
        gradient = ((result - expected) * counted).sum(axis=1)
        curvature = (expected * (1 - expected) * counted).sum(axis=1)

        weight = self.setting.m / (len(riders) - 1)
        variance = variance / (1 + variance * weight * curvature)
        rating = rating + variance * weight * gradient
        for rider, *state in zip(riders, rating.tolist(), variance.tolist(), last, strict=True):
            self._riders[rider] = tuple(state)

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        return self._at(field, start.toordinal())[0]
