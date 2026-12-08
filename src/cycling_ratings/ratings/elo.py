"""A multi-rider Elo whose step shrinks as a rider is better known.

A rider has a rating and a deviation for each terrain class. The rules are in docs/decisions.md,
"The global Elo" and "The Elo by terrain".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

from cycling_ratings.forecasts import Finish
from cycling_ratings.terrain import CLASSES


@dataclass(frozen=True)
class Setting:
    # of a new rider: its variance times the number of duels a finish is worth
    step: float
    # the places read; None for all of them
    places: int | None = None
    # in days; None for no decay
    half_life: int | None = None
    # the step of a new deviation as a multiple of step; 0 for the global Elo
    rho: float = 0.0


# for real races, chosen on 2012 to 2018 by `make ratings`
SETTING = Setting(step=2, places=3, half_life=730)
TERRAIN_SETTING = Setting(step=2, places=10, half_life=1460, rho=1)

# in the state of a rider, after the rating, the step and the day of the last finish
_DEVIATIONS = slice(3, 3 + len(CLASSES))
_DEVIATION_STEPS = slice(3 + len(CLASSES), 3 + 2 * len(CLASSES))


class Elo:
    """The log strength of a rider is their rating plus the deviation of the class, before beta."""

    def __init__(self, setting: Setting, riders: dict | None = None):
        self.setting = setting
        # rider_id: (rating, step, day of the last finish, deviations, their steps)
        self._riders = dict(riders or {})

    def copy(self) -> "Elo":
        return Elo(self.setting, self._riders)

    def _at(self, riders: Sequence[str], day: int) -> np.ndarray:
        """The states of riders, aged to a day, one row each."""
        step = self.setting.step
        deviation_step = self.setting.rho * step
        new = (step, day, *[0.0] * len(CLASSES), *[deviation_step] * len(CLASSES))
        found = np.array([self._riders.get(rider, (0.0, *new)) for rider in riders])
        if self.setting.half_life is not None:
            left = 0.5 ** (np.maximum(day - found[:, 2], 0) / self.setting.half_life)
            found[:, 0] *= left
            found[:, 1] = step - (step - found[:, 1]) * left**2
            found[:, _DEVIATIONS] *= left[:, None]
            found[:, _DEVIATION_STEPS] = (
                deviation_step - (deviation_step - found[:, _DEVIATION_STEPS]) * (left**2)[:, None]
            )
        found[:, 2] = np.maximum(found[:, 2], day)
        return found

    def update(self, finish: Finish) -> None:
        if len(finish.ranking) < 2:
            return
        riders = [rider for rider, _ in finish.ranking]
        ranks = np.array([rank for _, rank in finish.ranking])
        states = self._at(riders, finish.ended.toordinal())
        rating, step = states[:, 0], states[:, 1]
        column = None if finish.terrain is None else CLASSES.index(finish.terrain)
        deviation = deviation_step = np.zeros(len(riders))
        if column is not None:
            deviation = states[:, _DEVIATIONS][:, column]
            deviation_step = states[:, _DEVIATION_STEPS][:, column]
        strength = rating + deviation

        # a large step can set riders so far apart that this overflows: the expectation is then 0
        with np.errstate(over="ignore"):
            expected = 1 / (1 + np.exp(strength[None, :] - strength[:, None]))
        result = (ranks[:, None] < ranks[None, :]) + 0.5 * (ranks[:, None] == ranks[None, :])
        counted = ~np.eye(len(riders), dtype=bool)
        if self.setting.places is not None:
            counted &= np.minimum.outer(ranks, ranks) <= self.setting.places
        gradient = ((result - expected) * counted).sum(axis=1)
        curvature = (expected * (1 - expected) * counted).sum(axis=1)

        # a step is spread over the opponents, however many they are
        weight = 1 / (len(riders) - 1)
        shrink = 1 + (step + deviation_step) * weight * curvature
        # in this order, so that a deviation step of 0 leaves every bit of the global Elo
        gain = step / shrink
        deviation_gain = deviation_step / shrink
        states[:, 0] = rating + gain * weight * gradient
        states[:, 1] = gain * (1 + deviation_step * weight * curvature)
        if column is not None:
            states[:, _DEVIATIONS.start + column] = deviation + deviation_gain * weight * gradient
            states[:, _DEVIATION_STEPS.start + column] = deviation_gain * (
                1 + step * weight * curvature
            )
        for rider, state in zip(riders, states.tolist(), strict=True):
            self._riders[rider] = tuple(state)

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        states = self._at(field, start.toordinal())
        if terrain is None:
            return states[:, 0]
        return states[:, 0] + states[:, _DEVIATIONS.start + CLASSES.index(terrain)]
