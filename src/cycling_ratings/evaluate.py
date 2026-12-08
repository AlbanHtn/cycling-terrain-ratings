"""The metrics of a forecast, as set in docs/decisions.md, "How forecasts are evaluated"."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from cycling_ratings.forecasts import Forecast
from cycling_ratings.simulate import draw_orders

DRAWS = 10_000
TOP = 10
SPEARMAN_PLACES = 20
RESAMPLES = 10_000


@dataclass(frozen=True)
class Score:
    # why the finish is left out, in which case the rest is None
    left_out: str | None = None
    log_loss: float | None = None
    brier: float | None = None
    spearman: float | None = None
    # per rider of the field: probability of the top 10, and whether they made it
    top10: np.ndarray | None = None
    outcomes: np.ndarray | None = None


def winner_probabilities(log_strengths: np.ndarray) -> np.ndarray:
    weights = np.exp(log_strengths - np.max(log_strengths))
    return weights / weights.sum()


def top10_probabilities(log_strengths: np.ndarray, finish_id: str) -> np.ndarray:
    riders = len(log_strengths)
    if np.ptp(log_strengths) == 0:
        return np.full(riders, min(TOP, riders) / riders)
    seed = int.from_bytes(hashlib.sha256(finish_id.encode()).digest()[:8])
    orders = draw_orders(log_strengths, DRAWS, np.random.default_rng(seed))
    return np.bincount(orders[:, :TOP].ravel(), minlength=riders) / DRAWS


def average_ranks(values: np.ndarray) -> np.ndarray:
    """Ranks from 1 for the lowest value; ties share their mean rank."""
    ordered = np.sort(values)
    first = np.searchsorted(ordered, values, side="left")
    last = np.searchsorted(ordered, values, side="right")
    return (first + last + 1) / 2


def _spearman(strengths: np.ndarray, places: np.ndarray) -> float | None:
    if len(places) < 2 or np.ptp(strengths) == 0 or np.ptp(places) == 0:
        return None
    return float(np.corrcoef(average_ranks(strengths), average_ranks(-places))[0, 1])


def score(forecast: Forecast, ranking: Sequence[tuple[str, int]]) -> Score:
    """`ranking` is the result of the finish: (rider_id, rank)."""
    field, strengths = forecast.target.field, forecast.log_strengths
    winners = [rider for rider, rank in ranking if rank == 1]
    if len(winners) > 1:
        return Score(left_out="two winners")
    if not winners or winners[0] not in field:
        return Score(left_out="winner outside the field")
    ranks = dict(ranking)
    # a rider of the field without a rank was not classified
    places = np.array([ranks.get(rider, np.inf) for rider in field])
    outcomes = (places <= TOP).astype(int)
    top10 = top10_probabilities(strengths, forecast.target.finish_id)
    placed = places <= SPEARMAN_PLACES
    return Score(
        log_loss=float(-np.log(winner_probabilities(strengths)[field.index(winners[0])])),
        brier=float(np.mean((top10 - outcomes) ** 2)),
        spearman=_spearman(strengths[placed], places[placed]),
        top10=top10,
        outcomes=outcomes,
    )


def fit_scale(scores: Sequence[np.ndarray], winners: Sequence[int]) -> float:
    """The factor of the scores that gives the lowest log loss of the winners.

    `winners` holds the position of the winner in each array of scores.
    """
    scale = 1.0
    for _ in range(100):
        gradient = curvature = 0.0
        for values, winner in zip(scores, winners, strict=True):
            probabilities = winner_probabilities(scale * values)
            mean = probabilities @ values
            gradient += mean - values[winner]
            curvature += probabilities @ (values - mean) ** 2
        step = float(np.clip(gradient / curvature, -1.0, 1.0))
        scale -= step
        if abs(step) < 1e-8:
            return scale
    raise RuntimeError("the scale did not converge")


def calibration_slope(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    """Slope of a logistic regression of the outcomes on the logit of the probabilities."""
    kept = np.clip(probabilities, 0.5 / DRAWS, 1 - 0.5 / DRAWS)
    design = np.column_stack([np.ones(kept.size), np.log(kept / (1 - kept))])
    weights = np.array([0.0, 1.0])
    for _ in range(100):
        fitted = 1 / (1 + np.exp(-design @ weights))
        gradient = design.T @ (fitted - outcomes)
        curvature = (design * (fitted * (1 - fitted))[:, None]).T @ design
        step = np.clip(np.linalg.solve(curvature, gradient), -1.0, 1.0)
        weights -= step
        if np.abs(step).max() < 1e-8:
            return float(weights[1])
    raise RuntimeError("the calibration slope did not converge")


def bootstrap_difference(
    differences: Sequence[float], editions: Sequence[str]
) -> tuple[float, float, float]:
    """The mean difference over finishes and its 95% interval, resampling whole editions."""
    _, edition = np.unique(np.asarray(editions), return_inverse=True)
    sums = np.bincount(edition, weights=differences)
    counts = np.bincount(edition)
    drawn = np.random.default_rng(0).integers(0, sums.size, (RESAMPLES, sums.size))
    means = sums[drawn].sum(axis=1) / counts[drawn].sum(axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return float(np.sum(differences) / counts.sum()), float(low), float(high)
