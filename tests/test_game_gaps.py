"""Why the grand tours lend their gaps: they are closer to the finishes that came next.

The figures are those of docs/decisions.md, "Gaps lent by the grand tours only".
"""

from pathlib import Path

import numpy as np
import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.game import GRAND_TOURS, TERRAINS, complete_gaps

DATA = Path(__file__).resolve().parents[1] / "app/data"
RANKS = (2, 5, 10, 20, 50)


def crps(members, truth):
    """How far a sample is from what happened, by column; lower is better."""
    members = np.sort(members, axis=0)
    count = len(members)
    weights = 2 * np.arange(1, count + 1) - count - 1
    return np.abs(members - truth).mean(axis=0) - weights @ members / count**2


def read_gaps(finish):
    """The gaps of a real finish at RANKS, missing where they are in doubt."""
    placed = finish.filter(pl.col("place").is_not_null()).sort("place", "rider_id")
    gaps = placed.select(pl.when(pl.col("gap_status") == "ok").then("gap_seconds"))
    gaps = gaps.to_series().cast(pl.Float64).extend_constant(None, max(RANKS))
    return gaps.gather([rank - 1 for rank in RANKS]).fill_null(np.nan).to_numpy()


@pytest.fixture(scope="module")
def distances():
    """For each stage of a grand tour from 2014 to 2018, how far each rule is from its gaps."""
    finishes, riders = load(DATA)
    # 2019 judged the model and is the season played: nothing is chosen on it
    finishes = finishes.filter(
        pl.col("season") <= 2018,
        pl.col("group") == "later_stage",
        pl.col("terrain").is_in(TERRAINS),
    )
    rows = riders.join(finishes, on="finish_id", how="semi")
    groups = {key[0]: group for key, group in rows.partition_by("finish_id", as_dict=True).items()}
    lent = {
        finish_id: [gaps[min(rank, len(gaps)) - 1] for rank in RANKS]
        for finish_id, group in groups.items()
        if (gaps := complete_gaps(group)) is not None
    }
    from_grand_tours = pl.col("race").is_in(GRAND_TOURS)
    found = []
    for stage in finishes.filter(from_grand_tours, pl.col("season") >= 2014).iter_rows(named=True):
        real = np.log1p(read_gaps(groups[stage["finish_id"]]))
        if np.isnan(real).all():
            continue
        earlier = finishes.filter(
            pl.col("terrain") == stage["terrain"],
            pl.col("end_date") < stage["start_date"],
            pl.col("finish_id").is_in(list(lent)),
        )
        every, first, grand = (
            np.nanmean(crps(np.log1p(np.array([lent[i] for i in lenders["finish_id"]])), real))
            for lenders in (
                earlier,
                earlier.filter(pl.col("tier") == "first"),
                earlier.filter(from_grand_tours),
            )
        )
        terrain = stage["terrain"]
        found.append({"terrain": terrain, "every": every, "first": first, "grand": grand})
    return pl.DataFrame(found)


def test_the_distance_is_zero_only_for_a_sample_that_says_what_happened():
    assert crps(np.array([[3.0], [3.0]]), np.array([3.0])) == pytest.approx([0])
    assert crps(np.array([[1.0], [3.0]]), np.array([1.0])) == pytest.approx([0.5])


def test_the_grand_tours_lend_gaps_closer_to_those_that_came_next(distances):
    assert distances.height == 271
    assert distances["every"].mean() == pytest.approx(0.697, abs=0.0005)
    assert distances["first"].mean() == pytest.approx(0.685, abs=0.0005)
    assert distances["grand"].mean() == pytest.approx(0.665, abs=0.0005)


@pytest.mark.parametrize(
    ("terrain", "every", "first", "grand"),
    [
        ("mountain", 0.599, 0.595, 0.539),
        ("hilly", 1.043, 1.024, 0.997),
        ("flat", 0.406, 0.396, 0.417),
    ],
)
def test_the_gain_is_in_the_mountains_and_not_on_the_flat(distances, terrain, every, first, grand):
    on_terrain = distances.filter(pl.col("terrain") == terrain)

    assert on_terrain["every"].mean() == pytest.approx(every, abs=0.0005)
    assert on_terrain["first"].mean() == pytest.approx(first, abs=0.0005)
    assert on_terrain["grand"].mean() == pytest.approx(grand, abs=0.0005)
