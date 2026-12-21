"""The scenarios of the game: who wins them, whose gaps they borrow and what they may read."""

from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.frozen import NUMBERS
from cycling_ratings.game import complete_gaps, donors, scenario_orders

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOP10_MULTIPLE = NUMBERS["plackett_luce"][1]
P_WIN = np.array([0.6, 0.3, 0.1])
TOURMALET = "2019-tour-de-france-13"


@pytest.fixture(scope="module")
def published():
    return load(DATA)


def finish(gaps, finish_id="f"):
    """The rows of one finish, a rider at each gap, in the order of the places."""
    count = len(gaps)
    return pl.DataFrame(
        {
            "finish_id": [finish_id] * count,
            "rider_id": [f"r{i:02d}" for i in range(count)],
            "name": [f"R{i:02d}" for i in range(count)],
            "team": ["T"] * count,
            "p_win": [1 / count] * count,
            "place": list(range(1, count + 1)),
            "gap_seconds": gaps,
            "gap_status": ["ok"] * count,
        }
    )


def shapes(published, terrain, seasons):
    """For each finish of these seasons with complete gaps: its first group and the 10th's gap."""
    finishes, riders = published
    chosen = finishes.filter(
        pl.col("terrain") == terrain, pl.col("group") == "later_stage", seasons
    )
    rows = riders.join(chosen, on="finish_id", how="semi")
    lent = [complete_gaps(group) for group in rows.partition_by("finish_id")]
    return np.array([[gaps.count(0), gaps[9]] for gaps in lent if gaps is not None])


def test_a_rider_wins_as_often_as_the_chance_shown():
    orders = scenario_orders(P_WIN, 20_000, np.random.default_rng(0))

    assert np.abs(np.bincount(orders[:, 0]) / 20_000 - P_WIN).max() < 0.01


def test_the_places_behind_the_winner_follow_the_scale_of_the_top_10():
    orders = scenario_orders(P_WIN, 40_000, np.random.default_rng(0))
    behind_the_first = orders[orders[:, 0] == 0]
    second, third = P_WIN[1:] ** TOP10_MULTIPLE

    share = (behind_the_first[:, 1] == 1).mean()

    assert share == pytest.approx(second / (second + third), abs=0.01)


@pytest.mark.parametrize("p_win", [[0.5, 0.0], [0.5, float("nan")]])
def test_a_rider_without_a_chance_is_refused(p_win):
    with pytest.raises(ValueError):
        scenario_orders(p_win, 1, np.random.default_rng(0))


def test_gaps_are_lent_only_by_races_over_before_the_start(published):
    finishes, riders = published
    known = (pl.col("end_date") < date(2019, 7, 6)) | (pl.col("finish_id") == TOURMALET)

    lent = donors(finishes, riders, TOURMALET)

    assert len(lent) == 257
    assert lent == donors(finishes.filter(known), riders, TOURMALET)


@pytest.mark.parametrize(
    "unplayable",
    [
        pl.col("terrain") == "itt",
        (pl.col("group") == "conditional") & (pl.col("terrain") == "hilly"),
        pl.col("terrain").is_null() & (pl.col("group") == "later_stage"),
    ],
    ids=["time trial", "field known afterwards", "no terrain"],
)
def test_a_finish_that_cannot_be_played_is_refused(published, unplayable):
    finishes, riders = published
    finish_id = finishes.filter(unplayable)["finish_id"][0]

    with pytest.raises(ValueError, match=finish_id):
        donors(finishes, riders, finish_id)


def test_a_finish_with_a_doubtful_gap_lends_nothing():
    gaps = [0, 0, 4, 4, 9, 9, 9, 20, 31, 31, 45, 60]
    unreadable = pl.when(pl.col("place") == 12).then(pl.lit("unreadable")).otherwise("gap_status")

    assert complete_gaps(finish(gaps).reverse()) == gaps
    assert complete_gaps(finish(gaps).with_columns(gap_status=unreadable)) is None
    assert complete_gaps(finish([gap + 5 for gap in gaps])) is None
    assert complete_gaps(finish([*gaps[:7], 31, 20, *gaps[9:]])) is None
    assert complete_gaps(finish(gaps[:9])) is None


@pytest.mark.parametrize("season", [2016, 2017, 2018])
@pytest.mark.parametrize("terrain", ["flat", "hilly", "mountain"])
def test_the_gaps_of_earlier_seasons_frame_those_of_a_season(published, terrain, season):
    before = shapes(published, terrain, pl.col("season") < season)
    median = np.median(shapes(published, terrain, pl.col("season") == season), axis=0)
    low, high = np.percentile(before, [25, 75], axis=0)

    assert ((low <= median) & (median <= high)).all()
