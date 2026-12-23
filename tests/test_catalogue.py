"""The stages the game offers: which finishes can be played, and what the page is told of them."""

import json
import time
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.catalogue import editions, playable
from cycling_ratings.course import load
from cycling_ratings.forecast_views import field
from cycling_ratings.game import SHOWCASE, donors
from cycling_ratings.places import read_places

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOP_TEN = [0, 0, 4, 4, 9, 9, 9, 20, 31, 31]


@pytest.fixture(scope="module")
def published():
    return load(DATA)


@pytest.fixture(scope="module")
def places():
    return read_places(DATA / "places.csv")


def finish(finish_id, riders=40):
    """The rows of one finish: a rider per place, the first ten at TOP_TEN, all forecast."""
    return pl.DataFrame(
        {
            "finish_id": [finish_id] * riders,
            "rider_id": [f"r{i:02d}" for i in range(riders)],
            "p_win": [1 / riders] * riders,
            "place": list(range(1, riders + 1)),
            "gap_seconds": [*TOP_TEN, *[60] * (riders - 10)],
            "gap_status": ["ok"] * riders,
        }
    )


def tables(played=None, lenders=10):
    """Stages that lend in 2018, and one of 2019 to be offered or not."""
    ids = [f"lends-{i}" for i in range(lenders)] + ["played"]
    dates = [date(2018, 5, 1)] * lenders + [date(2019, 5, 1)]
    finishes = pl.DataFrame(
        {
            "finish_id": ids,
            "edition_id": [i.split("-")[0] for i in ids],
            "race": ["Tour de France"] * len(ids),
            "season": [day.year for day in dates],
            "stage_order": [int(i.split("-")[1]) if "-" in i else 1 for i in ids],
            "group": ["later_stage"] * len(ids),
            "terrain": ["hilly"] * len(ids),
            "start_date": dates,
            "end_date": dates,
        }
    )
    played = finish("played") if played is None else played
    return finishes, pl.concat([*(finish(i) for i in ids[:-1]), played])


def at_place(place, **values):
    rows = finish("played")
    return rows.with_columns(
        pl.when(pl.col("place") == place)
        .then(pl.lit(value, dtype=rows.schema[column]))
        .otherwise(column)
        .alias(column)
        for column, value in values.items()
    )


def test_the_stages_offered(published):
    ids = playable(*published)

    assert len(ids) == 366
    assert set(SHOWCASE) <= set(ids)
    assert not [i for i in ids if i.startswith("2012")]


def test_every_stage_offered_has_ten_stages_that_can_lend(published):
    lent = [len(donors(*published, finish_id)) for finish_id in playable(*published)]

    assert min(lent) >= 10


def test_the_stages_are_listed_in_one_pass_over_the_tables(published):
    start = time.perf_counter()

    playable(*published)

    assert time.perf_counter() - start < 3


def test_a_complete_stage_is_offered():
    assert playable(*tables()) == ["played"]


@pytest.mark.parametrize(
    "played",
    [
        finish("played").filter(pl.col("place") != 7),
        at_place(10, gap_status="unreadable"),
        at_place(1, p_win=None),
    ],
    ids=["one of the ten missing", "a gap of the ten unreadable", "winner without a forecast"],
)
def test_a_stage_is_not_offered_when_its_result_is_not_whole(played):
    assert playable(*tables(played)) == []


def test_a_stage_with_nine_lenders_is_not_offered():
    assert playable(*tables(lenders=9)) == []


def test_a_doubtful_gap_behind_the_first_ten_keeps_the_stage():
    assert playable(*tables(at_place(40, gap_status="unreadable"))) == ["played"]


def test_the_order_of_the_first_ten_changes_nothing():
    rows = finish("played")
    reversed_ten = rows.with_columns(
        rider_id=pl.when(pl.col("place") <= 10)
        .then(pl.col("rider_id").head(10).reverse().append(pl.col("rider_id").slice(10)))
        .otherwise("rider_id")
    )

    assert reversed_ten["rider_id"].to_list() != rows["rider_id"].to_list()
    assert playable(*tables(reversed_ten)) == playable(*tables(rows))


def test_the_list_gives_no_result_away(published, places):
    said = editions(*published, places)
    keys = {key for edition in said for stage in edition["stages"] for key in stage}

    assert keys == {"stage", "day", "start", "finish", "id", "terrain", "riders"}
    assert len(json.dumps(said, ensure_ascii=False).encode()) < 120_000


def test_every_stage_of_each_grand_tour_is_listed_and_those_offered_can_be_picked(
    published, places
):
    said = editions(*published, places)
    stages = [stage for edition in said for stage in edition["stages"]]

    assert len(said) == 24
    assert len(stages) == places.height
    assert [stage["id"] for stage in stages if "id" in stage] == playable(*published)
    assert [edition["season"] for edition in said] == sorted(edition["season"] for edition in said)
    assert {edition["tour"] for edition in said} == {"tour", "giro", "vuelta"}


def test_a_stage_offered_is_listed_as_the_tables_say(published, places):
    _, riders = published
    edition = next(
        e for e in editions(*published, places) if (e["tour"], e["season"]) == ("tour", 2019)
    )
    stage = next(s for s in edition["stages"] if s.get("id") == "2019-tour-de-france-13")

    assert stage == {
        "stage": "14",
        "day": "2019-07-20",
        "start": ["Tarbes", "Tarbes"],
        "finish": ["Col du Tourmalet", "Col du Tourmalet"],
        "id": "2019-tour-de-france-13",
        "terrain": "mountain",
        "riders": field(riders, "2019-tour-de-france-13").height,
    }
    assert set(edition["stages"][0]) == {"stage", "day", "start", "finish"}
