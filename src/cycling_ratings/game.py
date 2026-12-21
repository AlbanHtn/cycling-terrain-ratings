"""The scenarios of the game: orders of finish drawn from the model, at the gaps of real finishes.

The rules are in docs/decisions.md, "The scenarios of the game".
"""

import numpy as np
import polars as pl
from numpy.typing import ArrayLike

from cycling_ratings.frozen import NUMBERS

_, TOP10_MULTIPLE = NUMBERS["plackett_luce"]
# no time trial: its riders start one by one
TERRAINS = ("flat", "hilly", "mountain")
FEWEST_CLASSIFIED = 10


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


def complete_gaps(rows: pl.DataFrame) -> list[int] | None:
    """The gaps of one finish by place, or None if they cannot all be trusted."""
    rows = rows.filter(pl.col("place").is_not_null()).sort("place", "rider_id")
    gaps = rows["gap_seconds"].to_list()
    if len(gaps) < FEWEST_CLASSIFIED or not (rows["gap_status"] == "ok").all():
        return None
    return gaps if gaps[0] == 0 and gaps == sorted(gaps) else None


def donors(finishes: pl.DataFrame, riders: pl.DataFrame, finish_id: str) -> list[list[int]]:
    """The gaps of every finish that can lend them to `finish_id`, by finish."""
    played = finishes.row(by_predicate=pl.col("finish_id") == finish_id, named=True)
    if played["group"] != "later_stage" or played["terrain"] not in TERRAINS:
        raise ValueError(f"{finish_id} is not a road stage with an earlier stage and a terrain")
    earlier = finishes.filter(
        pl.col("terrain") == played["terrain"],
        pl.col("group") == "later_stage",
        pl.col("end_date") < played["start_date"],
    )
    rows = riders.join(earlier, on="finish_id", how="semi").sort("finish_id")
    lent = (complete_gaps(finish) for finish in rows.partition_by("finish_id"))
    return [gaps for gaps in lent if gaps is not None]
