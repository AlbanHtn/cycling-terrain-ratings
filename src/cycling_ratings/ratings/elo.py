"""A multi-rider Elo whose step shrinks as a rider is better known.

The rules are in docs/decisions.md, "The global Elo".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

from cycling_ratings.forecasts import Finish


@dataclass(frozen=True)
class Setting:
    # of a new rider: its variance times the number of duels a finish is worth
    step: float
    # the places read; None for all of them
    places: int | None = None
    # in days; None for no decay
    half_life: int | None = None


# for real races, chosen on 2012 to 2018 by `make ratings`
SETTING = Setting(step=2, places=3, half_life=730)


class Elo:
    """The log strength of a rider is their rating, before beta."""

    def __init__(self, setting: Setting, riders: dict | None = None):
        self.setting = setting
        # rider_id: (rating, step, day of the last finish)
        self._riders = dict(riders or {})

    def copy(self) -> "Elo":
        return Elo(self.setting, self._riders)

    def _at(self, riders: Sequence[str], day: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Ratings, steps and last days of riders, aged to a day."""
        new = (0.0, self.setting.step, day)
        found = np.array([self._riders.get(rider, new) for rider in riders])
        rating, step, last = found[:, 0], found[:, 1], found[:, 2]
        if self.setting.half_life is not None:
            left = 0.5 ** (np.maximum(day - last, 0) / self.setting.half_life)
            rating = rating * left
            step = self.setting.step - (self.setting.step - step) * left**2
        return rating, step, np.maximum(last, day)

    def update(self, finish: Finish) -> None:
        if len(finish.ranking) < 2:
            return
        riders = [rider for rider, _ in finish.ranking]
        ranks = np.array([rank for _, rank in finish.ranking])
        rating, step, last = self._at(riders, finish.ended.toordinal())

        expected = 1 / (1 + np.exp(rating[None, :] - rating[:, None]))
        result = (ranks[:, None] < ranks[None, :]) + 0.5 * (ranks[:, None] == ranks[None, :])
        counted = ~np.eye(len(riders), dtype=bool)
        if self.setting.places is not None:
            counted &= np.minimum.outer(ranks, ranks) <= self.setting.places
        gradient = ((result - expected) * counted).sum(axis=1)
        curvature = (expected * (1 - expected) * counted).sum(axis=1)

        # a step is spread over the opponents, however many they are
        weight = 1 / (len(riders) - 1)
        step = step / (1 + step * weight * curvature)
        rating = rating + step * weight * gradient
        for rider, *state in zip(riders, rating.tolist(), step.tolist(), last, strict=True):
            self._riders[rider] = tuple(state)

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        return self._at(field, start.toordinal())[0]
