"""The stages the game offers: which finishes can be played, and what the page is told of them."""

import json
import time
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.catalogue import editions, playable, said
from cycling_ratings.course import load
from cycling_ratings.forecast_views import field
from cycling_ratings.game import SHOWCASE, donors, game
from cycling_ratings.places import read_places

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOP_TEN = [0, 0, 4, 4, 9, 9, 9, 20, 31, 31]
TOURMALET = "2019-tour-de-france-13"
TOULOUSE = "2019-tour-de-france-10"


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


def test_the_order_of_the_first_ten_changes_nothing_when_all_have_a_forecast():
    rows = finish("played")
    reversed_ten = rows.with_columns(
        rider_id=pl.when(pl.col("place") <= 10)
        .then(pl.col("rider_id").head(10).reverse().append(pl.col("rider_id").slice(10)))
        .otherwise("rider_id")
    )

    assert reversed_ten["rider_id"].to_list() != rows["rider_id"].to_list()
    assert playable(*tables(reversed_ten)) == playable(*tables(rows))


def test_a_rider_without_a_forecast_keeps_the_stage_unless_they_won_it():
    fourth = at_place(4, p_win=None)
    places = {1: 4, 4: 1}
    winner = fourth.with_columns(pl.col("place").replace(places)).sort("place")

    assert playable(*tables(fourth)) == ["played"]
    assert playable(*tables(winner)) == []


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


@pytest.fixture(scope="module")
def offered(published, places):
    return editions(*published, places)


def answered(published, offered, asked=None, address=""):
    return said(published, offered, 482913, "fr", asked, address)


def test_the_page_opens_with_the_list_and_no_race(published, offered):
    sent = answered(published, offered)

    assert sent == {
        "language": "fr",
        "seed": 482913,
        "draws": 10_000,
        "editions": offered,
        "showcase": list(SHOWCASE),
        "turn": 0,
        "game": None,
    }
    assert len(json.dumps(sent).encode()) < 150_000


def test_a_race_asked_for_is_the_one_the_engine_draws(published, offered):
    stage = playable(*published)[0]

    sent = answered(published, offered, {"stage": stage, "turn": 3})

    assert sent["turn"] == 3
    assert sent["game"] == game(*published, stage, 482913)


@pytest.mark.parametrize(
    ("asked", "turn"),
    [
        ({"stage": "nowhere", "turn": 2}, 2),
        ({"stage": "2019-tour-de-france-01", "turn": 2}, 2),
        ({"stage": [TOURMALET], "turn": 2}, 2),
        ({"turn": 2}, 2),
        ({"stage": TOURMALET, "turn": "2"}, 0),
        ({"stage": TOURMALET}, 0),
        (TOURMALET, 0),
    ],
    ids=[
        "unknown",
        "not offered",
        "not a name",
        "no stage",
        "bad turn",
        "no turn",
        "not a request",
    ],
)
def test_a_request_that_cannot_be_met_gets_no_race(published, offered, asked, turn):
    sent = answered(published, offered, asked, address=TOULOUSE)

    assert (sent["game"], sent["turn"]) == (None, turn)


@pytest.mark.parametrize("address", ["", "abc", "2019-tour-de-france-01", "2019-tour-de-france-99"])
def test_an_address_that_names_no_stage_opens_no_race(published, offered, address):
    assert answered(published, offered, address=address)["game"] is None


def test_an_address_opens_its_stage(published, offered):
    sent = answered(published, offered, address=TOULOUSE)

    assert sent["turn"] == 0
    assert sent["game"] == game(*published, TOULOUSE, 482913)


def test_a_request_comes_before_the_address(published, offered):
    sent = answered(published, offered, {"stage": TOURMALET, "turn": 1}, address=TOULOUSE)

    assert sent["game"]["finish_id"] == TOURMALET
