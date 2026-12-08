"""Finishing orders drawn from the Plackett-Luce model.

Adding Gumbel noise to the log strengths and sorting is an exact draw of the model.
"""

import numpy as np
from numpy.typing import ArrayLike


def draw_orders(
    log_strengths: ArrayLike,
    draws: int,
    rng: np.random.Generator,
    sd: ArrayLike | None = None,
) -> np.ndarray:
    """One finishing order per row: the indices of the riders, winner first.

    With `sd`, each draw first takes the log strength of every rider from a normal of that
    standard deviation around `log_strengths`, independently of the others.
    """
    log_strengths = np.asarray(log_strengths, dtype=float)
    if log_strengths.ndim != 1 or not np.isfinite(log_strengths).all():
        raise ValueError("log_strengths must be one finite number per rider")
    shape = (draws, log_strengths.size)
    scores = log_strengths + rng.gumbel(size=shape)
    if sd is not None:
        sd = np.asarray(sd, dtype=float)
        if sd.shape != log_strengths.shape or not (np.isfinite(sd) & (sd >= 0)).all():
            raise ValueError("sd must be one non-negative number per rider")
        scores += sd * rng.standard_normal(shape)
    return np.argsort(-scores, axis=1)


def place_frequencies(orders: np.ndarray) -> np.ndarray:
    """The share of the draws in which each rider (row) took each place (column)."""
    draws, riders = orders.shape
    cells = orders * riders + np.arange(riders)
    return np.bincount(cells.ravel(), minlength=riders**2).reshape(riders, riders) / draws
