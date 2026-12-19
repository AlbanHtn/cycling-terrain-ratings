"""The forecast of a finish before its start and one draw of it, for the race page to draw.

Both views read the chances, names and teams of the riders of the field, never a column of the
result, and hold no time; of the key figures, only those of the observed view read the result.
The rules are in docs/decisions.md, "The forecast and the draw on the race page".
"""

from dataclasses import dataclass

import numpy as np
import polars as pl

from cycling_ratings.course import ordinal, percent, with_forecast_rank
from cycling_ratings.evaluate import DRAWS, TOP, winner_probabilities
from cycling_ratings.finish_line import forecast_band
from cycling_ratings.frozen import NUMBERS
from cycling_ratings.simulate import draw_orders

DRAW_SEED = 1
_, TOP10_MULTIPLE = NUMBERS["plackett_luce"]


@dataclass(frozen=True)
class Places:
    """Where the draws of a seed put one rider."""

    # the chance to win at the scale of the draws, exact
    chance: float
    wins: float
    top10: float
    median: float
    # for each place from the first to the last, the number of draws that gave it
    places: pl.DataFrame


def field(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    """The riders of the field, the most likely winner first."""
    rows = riders.filter(pl.col("finish_id") == finish_id, pl.col("p_win").is_not_null())
    return with_forecast_rank(rows).sort("p_win", "rider_id", descending=[True, False])


def drawn(
    riders: pl.DataFrame, finish_id: str, seed: int, draws: int
) -> tuple[pl.DataFrame, np.ndarray]:
    """The field by rider, and one order per draw: indices of its rows, winner first."""
    rows = field(riders, finish_id).sort("rider_id")
    return rows, draw_orders(_log_strengths(rows), draws, np.random.default_rng(seed))


def field_view(riders: pl.DataFrame, finish_id: str) -> dict:
    rows = field(riders, finish_id)
    return {
        "view": "model",
        "label": "Model · chances of the forecast",
        "riders": [_rider(row) for row in rows.iter_rows(named=True)],
    }


def draw_view(riders: pl.DataFrame, finish_id: str, seed: int) -> dict:
    rows, orders = drawn(riders, finish_id, seed, 1)
    ordered = rows[orders[0]].iter_rows(named=True)
    return {
        "view": "simulated",
        "label": f"Simulated · one draw, seed {seed}, no time",
        "seed": seed,
        "riders": [{"order": order, **_rider(row)} for order, row in enumerate(ordered, start=1)],
    }


def figures(riders: pl.DataFrame, finish_id: str, view: str, seed: int) -> list[tuple[str, str]]:
    """The key figures of a view, each with its label. Only the observed view reads the result."""
    rows = field(riders, finish_id)
    if view == "Model":
        first = rows.row(0, named=True)
        return [
            ("Favourite", first["name"]),
            ("Win", percent(first["p_win"])),
            ("Top 10", percent(first["p_top10"])),
        ]
    if view == "Simulated":
        first = draw_view(riders, finish_id, seed)["riders"][0]
        said, name, chance = "First of this draw", first["name"], first["chance"]
        p = rows.filter(pl.col("forecast_rank") == first["forecast"])["p_win"][0]
    else:
        winner = riders.row(
            by_predicate=(pl.col("finish_id") == finish_id) & (pl.col("place") == 1), named=True
        )
        said, name, p = "Winner", winner["name"], winner["p_win"]
        if p is None:
            return [(said, name), ("Forecast rank", "not in the field")]
        chance = percent(p)
    rank = f"{ordinal(int((rows['p_win'] > p).sum()) + 1)} of {rows.height}"
    if (rows["p_win"] == p).sum() > 1:
        rank = f"joint {rank}"
    return [(said, name), ("Forecast rank", rank), ("Chance given", chance)]


def place_distribution(
    riders: pl.DataFrame, finish_id: str, rider_id: str, seed: int, draws: int = DRAWS
) -> Places:
    rows, orders = drawn(riders, finish_id, seed, draws)
    index = rows["rider_id"].to_list().index(rider_id)
    # each draw holds the rider once, so the column is the place
    reached = np.nonzero(orders == index)[1] + 1
    counts = np.bincount(reached, minlength=rows.height + 1)[1:]
    return Places(
        chance=float(winner_probabilities(_log_strengths(rows))[index]),
        wins=float((reached == 1).mean()),
        top10=float((reached <= TOP).mean()),
        median=float(np.median(reached)),
        places=pl.DataFrame({"place": np.arange(1, rows.height + 1), "draws": counts}),
    )


def comparison(riders: pl.DataFrame, finish_id: str, rider_id: str, places: Places) -> pl.DataFrame:
    """What the draws gave a rider beside what the tables of the page say."""
    row = field(riders, finish_id).row(by_predicate=pl.col("rider_id") == rider_id, named=True)
    return pl.DataFrame(
        {
            "Figure": ["Chance to win", "Chance of the top 10", "Median place"],
            "These draws": [percent(places.wins), percent(places.top10), f"{places.median:g}"],
            "Tables of the page": [
                percent(row["p_win"]),
                percent(row["p_top10"]),
                f"{row['median_place']:g}",
            ],
        }
    )


def _log_strengths(rows: pl.DataFrame) -> np.ndarray:
    # the chance to win is a softmax of the strengths: its logarithm gives them back, up to a
    # constant, at the scale of the winner
    return TOP10_MULTIPLE * np.log(rows["p_win"].cast(pl.Float64).to_numpy())


def _rider(row: dict) -> dict:
    return {
        "name": row["name"],
        "team": row["team"],
        "forecast": row["forecast_rank"],
        "chance": percent(row["p_win"]),
        "top10": percent(row["p_top10"]),
        "p_top10": float(row["p_top10"]),
        "band": forecast_band(row["forecast_rank"]),
    }
