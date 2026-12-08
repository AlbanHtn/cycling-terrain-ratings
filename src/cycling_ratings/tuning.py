"""`make ratings`: chooses the settings of the Elo.

The grids and the rules are in docs/decisions.md, "The grids of the global Elo".
"""

from collections.abc import Callable, Sequence
from datetime import date

import numpy as np
import polars as pl

from cycling_ratings.forecasts import Finish
from cycling_ratings.ratings.elo import Elo, Setting
from cycling_ratings.synthetic import Peloton, draw_peloton, recovery
from cycling_ratings.terrain import CLASSES

PELOTON_GRID = [Setting(v0, m) for m in (1, 2, 4, 8, 16, 32, 64) for v0 in (0.25, 0.5, 1, 2, 4)]
PELOTON_CHOICE_SEEDS = range(100, 105)
# chosen on those seeds by `make ratings`
PELOTON_SETTING = Setting(v0=0.5, m=1)
# the date only matters to the decay, which the peloton leaves off
PELOTON_DAY = date(2000, 1, 1)


def elo_ratings(peloton: Peloton, setting: Setting) -> pl.DataFrame:
    """The ratings after all the finishes of a peloton, the same on every class."""
    rankings = {
        finish_id: tuple(zip(riders, ranks, strict=True))
        for finish_id, riders, ranks in peloton.results.group_by("finish_id")
        .agg("rider_id", "rank")
        .iter_rows()
    }
    model = Elo(setting)
    for finish_id in peloton.finishes["finish_id"]:
        model.update(Finish(finish_id, PELOTON_DAY, "first", "one_day", None, rankings[finish_id]))
    riders = peloton.strengths["rider_id"].to_list()
    rating = model.log_strengths(riders, None, PELOTON_DAY)
    return pl.DataFrame({"rider_id": riders} | {terrain: rating for terrain in CLASSES})


def lowest_recoveries(setting: Setting, seeds: Sequence[int]) -> list[float]:
    """For each peloton without terrain, the lowest Spearman correlation over the classes."""
    found = []
    for seed in seeds:
        peloton = draw_peloton(np.random.default_rng(seed), terrain_sd=0.0)
        found.append(min(recovery(peloton, elo_ratings(peloton, setting)).values()))
    return found


def choose_on_peloton(
    grid: Sequence[Setting], score: Callable[[Setting], list[float]]
) -> tuple[Setting, dict[Setting, list[float]]]:
    scores = {setting: score(setting) for setting in grid}
    return max(grid, key=lambda setting: min(scores[setting])), scores
