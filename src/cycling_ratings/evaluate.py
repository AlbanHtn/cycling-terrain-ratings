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
# the search for the scale of the top 10
FIT_DRAWS = 1_000
TOP10_BOUNDS = (0.1, 1.5)
TOP10_TOLERANCE = 0.01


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


def top10_probabilities(
    log_strengths: np.ndarray, finish_id: str, draws: int = DRAWS
) -> np.ndarray:
    riders = len(log_strengths)
    if np.ptp(log_strengths) == 0:
        return np.full(riders, min(TOP, riders) / riders)
    seed = int.from_bytes(hashlib.sha256(finish_id.encode()).digest()[:8])
    orders = draw_orders(log_strengths, draws, np.random.default_rng(seed))
    return np.bincount(orders[:, :TOP].ravel(), minlength=riders) / draws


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


def _places(field: Sequence[str], ranking: Sequence[tuple[str, int]]) -> np.ndarray:
    ranks = dict(ranking)
    # a rider of the field without a rank was not classified
    return np.array([ranks.get(rider, np.inf) for rider in field])


def top10_outcomes(field: Sequence[str], ranking: Sequence[tuple[str, int]]) -> np.ndarray:
    return (_places(field, ranking) <= TOP).astype(int)


def score(
    forecast: Forecast,
    ranking: Sequence[tuple[str, int]],
    top10_strengths: np.ndarray | None = None,
) -> Score:
    """`ranking` is the result of the finish: (rider_id, rank).

    `top10_strengths` replaces the strengths of the forecast for the top 10 alone.
    """
    field, strengths = forecast.target.field, forecast.log_strengths
    winners = [rider for rider, rank in ranking if rank == 1]
    if len(winners) > 1:
        return Score(left_out="two winners")
    if not winners or winners[0] not in field:
        return Score(left_out="winner outside the field")
    places = _places(field, ranking)
    outcomes = top10_outcomes(field, ranking)
    top10 = top10_probabilities(
        strengths if top10_strengths is None else top10_strengths, forecast.target.finish_id
    )
    placed = places <= SPEARMAN_PLACES
    return Score(
        log_loss=float(-np.log(winner_probabilities(strengths)[field.index(winners[0])])),
        brier=float(np.mean((top10 - outcomes) ** 2)),
        spearman=_spearman(strengths[placed], places[placed]),
        top10=top10,
        outcomes=outcomes,
    )


def fitting_sample(
    found: Sequence[Forecast], rankings: dict[str, Sequence[tuple[str, int]]]
) -> tuple[list[np.ndarray], list[int], list[np.ndarray], list[str]]:
    """What settings are chosen on: the later stages whose single winner is in the field.

    For each: the strengths, the position of the winner, the top 10 and the finish.
    """
    scores, winners, outcomes, finish_ids = [], [], [], []
    for forecast in found:
        finish_id = forecast.target.finish_id
        first = [rider for rider, rank in rankings[finish_id] if rank == 1]
        field = forecast.target.field
        if forecast.target.group == "later_stage" and len(first) == 1 and first[0] in field:
            scores.append(forecast.log_strengths)
            winners.append(field.index(first[0]))
            outcomes.append(top10_outcomes(field, rankings[finish_id]))
            finish_ids.append(finish_id)
    return scores, winners, outcomes, finish_ids


def fit_scale(scores: Sequence[np.ndarray], winners: Sequence[int]) -> float:
    """The factor of the scores that gives the lowest log loss of the winners.

    `winners` holds the position of the winner in each array of scores.
    """
    scale, low, high = 1.0, -np.inf, np.inf
    for _ in range(100):
        gradient = curvature = 0.0
        for values, winner in zip(scores, winners, strict=True):
            probabilities = winner_probabilities(scale * values)
            mean = probabilities @ values
            gradient += mean - values[winner]
            curvature += probabilities @ (values - mean) ** 2
        # the loss is convex: the sign of the gradient says on which side the minimum lies
        if gradient > 0:
            high = scale
        else:
            low = scale
        step = float(np.clip(gradient / curvature, -1.0, 1.0))
        if abs(step) < 1e-8:
            return scale - step
        # where Newton leaves the interval, as it can far from the minimum, halve it
        scale = scale - step if low < scale - step < high else (low + high) / 2
    raise RuntimeError("the scale did not converge")


def fit_top10_scale(
    scores: Sequence[np.ndarray], outcomes: Sequence[np.ndarray], finish_ids: Sequence[str]
) -> float:
    """The factor of the scores with the lowest Brier score of the top 10."""

    def brier(scale: float) -> float:
        return np.mean(
            [
                np.mean((top10_probabilities(scale * values, finish, FIT_DRAWS) - made) ** 2)
                for values, made, finish in zip(scores, outcomes, finish_ids, strict=True)
            ]
        )

    # golden-section search
    ratio = (5**0.5 - 1) / 2
    low, high = TOP10_BOUNDS
    left, right = high - ratio * (high - low), low + ratio * (high - low)
    at_left, at_right = brier(left), brier(right)
    while high - low > TOP10_TOLERANCE:
        if at_left < at_right:
            high, right, at_right = right, left, at_left
            left = high - ratio * (high - low)
            at_left = brier(left)
        else:
            low, left, at_left = left, right, at_right
            right = low + ratio * (high - low)
            at_right = brier(right)
    best = (low + high) / 2
    if min(best - TOP10_BOUNDS[0], TOP10_BOUNDS[1] - best) < TOP10_TOLERANCE:
        raise RuntimeError(f"the scale of the top 10 is at the edge of the search: {best:.2f}")
    return best


def _logits(probabilities: np.ndarray) -> np.ndarray:
    kept = np.clip(probabilities, 0.5 / DRAWS, 1 - 0.5 / DRAWS)
    return np.log(kept / (1 - kept))


class NoSlopeError(RuntimeError):
    """The logistic regression of the calibration has no finite solution."""


def _logistic(
    x: np.ndarray, outcomes: np.ndarray, counts: np.ndarray, start: np.ndarray
) -> np.ndarray:
    """Intercept and slope of a logistic regression, each row taken `counts` times."""

    # no finite solution when the outcomes are ordered by x; float rounding would hide it
    hits, misses = x[(counts > 0) & (outcomes == 1)], x[(counts > 0) & (outcomes == 0)]
    if not hits.size or not misses.size or hits.min() >= misses.max() or hits.max() <= misses.min():
        raise NoSlopeError("the calibration slope has no finite value")

    def loss(weights: np.ndarray) -> float:
        linear = weights[0] + weights[1] * x
        return counts @ (np.logaddexp(0, linear) - outcomes * linear)

    # Newton first; it can go back and forth on few rows, and is then held to a falling loss
    for held in (False, True):
        weights = np.array(start, dtype=float)
        for _ in range(100):
            fitted = 1 / (1 + np.exp(-(weights[0] + weights[1] * x)))
            residual = counts * (fitted - outcomes)
            spread = counts * fitted * (1 - fitted)
            cross = spread @ x
            gradient = np.array([residual.sum(), residual @ x])
            curvature = np.array([[spread.sum(), cross], [cross, spread @ (x * x)]])
            step = np.clip(np.linalg.solve(curvature, gradient), -1.0, 1.0)
            while held and np.abs(step).max() >= 1e-8 and loss(weights - step) > loss(weights):
                step = step / 2
            weights -= step
            if np.abs(step).max() < 1e-8:
                return weights
    raise NoSlopeError("the calibration slope did not converge")


def calibration_slope(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    """Slope of a logistic regression of the outcomes on the logit of the probabilities."""
    ones = np.ones(probabilities.size)
    return float(_logistic(_logits(probabilities), outcomes, ones, np.array([0.0, 1.0]))[1])


def calibration_slope_interval(
    probabilities: np.ndarray, outcomes: np.ndarray, editions: np.ndarray
) -> tuple[float, float] | None:
    """The 95% interval of the slope, resampling whole editions.

    None when a resample has no finite slope, which takes very few riders.
    """
    _, edition = np.unique(editions, return_inverse=True)
    number = edition.max() + 1
    x = _logits(probabilities)
    whole = _logistic(x, outcomes, np.ones(x.size), np.array([0.0, 1.0]))
    drawn = np.random.default_rng(0).integers(0, number, (RESAMPLES, number))
    try:
        slopes = [
            _logistic(x, outcomes, np.bincount(one, minlength=number)[edition], whole)[1]
            for one in drawn
        ]
    except NoSlopeError:
        return None
    low, high = np.quantile(slopes, [0.025, 0.975])
    return float(low), float(high)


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
