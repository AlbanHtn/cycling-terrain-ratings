"""A Plackett-Luce rating, read finish by finish with a normal approximation.

A rider has a rating and a deviation for each terrain class, each with a variance. The rules are in
docs/decisions.md, "The Plackett-Luce rating".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

from cycling_ratings.forecasts import Finish
from cycling_ratings.terrain import CLASSES

MAX_ITERATIONS = 100
MAX_HALVINGS = 30
TOLERANCE = 1e-10

# in the state of a rider, after the rating, its variance and the day of the last finish
_DEVIATIONS = slice(3, 3 + len(CLASSES))
_VARIANCES = slice(3 + len(CLASSES), 3 + 2 * len(CLASSES))


@dataclass(frozen=True)
class Setting:
    # the variance of the rating of a new rider
    prior: float
    # the places read; None for all of them
    places: int | None = None
    # in days; None for no decay
    half_life: int | None = None
    # the variance of a new deviation as a multiple of prior; 0 for the global model
    rho: float = 0.0


# chosen on the stages with an earlier stage of 2012 to 2018 by the run of 2026-12-10
SETTING = Setting(prior=4, places=10, half_life=5840, rho=0.25)


def _likelihood(
    strengths: np.ndarray, ranks: np.ndarray, places: int | None
) -> tuple[float, np.ndarray, np.ndarray]:
    """Log likelihood of the places read, and its gradient and second derivative.

    A rider placed within `places` is set against every rider placed no better.
    """
    term = np.ones(len(ranks), dtype=bool) if places is None else ranks <= places
    behind = ranks[None, :] >= ranks[term][:, None]
    shifted = np.where(behind, strengths[None, :], -np.inf)
    top = shifted.max(axis=1, keepdims=True)
    weights = np.exp(shifted - top)
    total = weights.sum(axis=1, keepdims=True)
    share = weights / total
    column = share.sum(axis=0)
    value = strengths[term].sum() - (top[:, 0] + np.log(total[:, 0])).sum()
    return float(value), term - column, share.T @ share - np.diag(column)


def posterior(
    mu: np.ndarray, variance: np.ndarray, ranks: np.ndarray, places: int | None
) -> tuple[np.ndarray, np.ndarray]:
    """The mode of the strengths after a finish, and their variances at the mode.

    The prior of each strength is a normal of mean `mu` and variance `variance`. The variances are
    the diagonal of the inverse of minus the second derivative at the mode.
    """
    precision = 1 / variance

    def evaluate(strengths: np.ndarray):
        value, gradient, hessian = _likelihood(strengths, ranks, places)
        objective = value - np.sum(precision * (strengths - mu) ** 2) / 2
        return objective, gradient - precision * (strengths - mu), hessian - np.diag(precision)

    strengths = np.array(mu, dtype=float)
    objective, gradient, hessian = evaluate(strengths)
    for _ in range(MAX_ITERATIONS):
        step = np.linalg.solve(hessian, gradient)
        move = 1.0
        for _ in range(MAX_HALVINGS):
            candidate = strengths - move * step
            found = evaluate(candidate)
            if found[0] >= objective - 1e-12 * (1 + abs(objective)):
                break
            move /= 2
        else:
            raise RuntimeError("the mode of a finish was not found")
        strengths, (objective, gradient, hessian) = candidate, found
        if np.abs(move * step).max() < TOLERANCE:
            return strengths, np.diag(np.linalg.inv(-hessian))
    raise RuntimeError("the mode of a finish was not found")


class PlackettLuce:
    """The log strength of a rider is their rating plus the deviation of the class, before beta."""

    def __init__(self, setting: Setting, riders: dict | None = None):
        self.setting = setting
        # rider_id: (rating, variance, day of the last finish, deviations, their variances)
        self._riders = dict(riders or {})

    def copy(self) -> "PlackettLuce":
        return PlackettLuce(self.setting, self._riders)

    def _at(self, riders: Sequence[str], day: int) -> np.ndarray:
        """The states of riders, aged to a day, one row each."""
        prior = self.setting.prior
        deviation_prior = self.setting.rho * prior
        new = (prior, day, *[0.0] * len(CLASSES), *[deviation_prior] * len(CLASSES))
        found = np.array([self._riders.get(rider, (0.0, *new)) for rider in riders])
        if self.setting.half_life is not None:
            left = 0.5 ** (np.maximum(day - found[:, 2], 0) / self.setting.half_life)
            found[:, 0] *= left
            found[:, 1] = prior - (prior - found[:, 1]) * left**2
            found[:, _DEVIATIONS] *= left[:, None]
            found[:, _VARIANCES] = (
                deviation_prior - (deviation_prior - found[:, _VARIANCES]) * (left**2)[:, None]
            )
        found[:, 2] = np.maximum(found[:, 2], day)
        return found

    def update(self, finish: Finish) -> None:
        if len(finish.ranking) < 2:
            return
        riders = [rider for rider, _ in finish.ranking]
        ranks = np.array([rank for _, rank in finish.ranking])
        states = self._at(riders, finish.ended.toordinal())
        rating, variance = states[:, 0], states[:, 1]
        column = None if finish.terrain is None else CLASSES.index(finish.terrain)
        deviation = deviation_variance = np.zeros(len(riders))
        if column is not None:
            deviation = states[:, _DEVIATIONS][:, column]
            deviation_variance = states[:, _VARIANCES][:, column]

        total = variance + deviation_variance
        mu = rating + deviation
        mode, spread = posterior(mu, total, ranks, self.setting.places)

        # the change is shared between the two parts in proportion to their variances
        change = mode - mu
        share, deviation_share = variance / total, deviation_variance / total
        conditional = variance * deviation_variance / total
        states[:, 0] = rating + share * change
        states[:, 1] = conditional + share**2 * spread
        if column is not None:
            states[:, _DEVIATIONS.start + column] = deviation + deviation_share * change
            states[:, _VARIANCES.start + column] = conditional + deviation_share**2 * spread
        for rider, state in zip(riders, states.tolist(), strict=True):
            self._riders[rider] = tuple(state)

    def log_strengths(self, field: Sequence[str], terrain: str | None, start: date) -> np.ndarray:
        states = self._at(field, start.toordinal())
        if terrain is None:
            return states[:, 0]
        return states[:, 0] + states[:, _DEVIATIONS.start + CLASSES.index(terrain)]
