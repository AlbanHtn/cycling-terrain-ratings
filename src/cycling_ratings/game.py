"""The scenarios of the game: orders of finish drawn from the model, at the gaps of real finishes.

The rules are in docs/decisions.md, "The scenarios of the game".
"""

import numpy as np
from numpy.typing import ArrayLike

from cycling_ratings.frozen import NUMBERS

_, TOP10_MULTIPLE = NUMBERS["plackett_luce"]


def scenario_orders(p_win: ArrayLike, draws: int, rng: np.random.Generator) -> np.ndarray:
    """One finishing order per row: the indices of the riders, winner first.

    The winner is drawn with `p_win`, the places behind at the scale of the top 10.
    """
    p_win = np.asarray(p_win, dtype=float)
    if p_win.ndim != 1 or not (np.isfinite(p_win) & (p_win > 0)).all():
        raise ValueError("p_win must be one positive number per rider")
    winners = rng.choice(p_win.size, size=draws, p=p_win / p_win.sum())
    scores = TOP10_MULTIPLE * np.log(p_win) + rng.gumbel(size=(draws, p_win.size))
    scores[np.arange(draws), winners] = np.inf
    return np.argsort(-scores, axis=1)
