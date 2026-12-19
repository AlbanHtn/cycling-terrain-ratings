"""The finish line of a finish: where each rider is drawn and who is left aside."""

import json
from collections import Counter
from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.finish_line import apart, contradiction_share, position, road

DATA = Path(__file__).resolve().parents[1] / "app/data"


def riders(*rows):
    """One finish. A row is (rider, place, gap in seconds, forecast chance)."""
    ids, places, gaps, chances = zip(*rows, strict=True)
    return pl.DataFrame(
        {
            "finish_id": ["f"] * len(rows),
            "rider_id": list(ids),
            "name": [rider.upper() for rider in ids],
            "team": ["T"] * len(rows),
            "p_win": list(chances),
            "p_top10": list(chances),
            "median_place": [1.0] * len(rows),
            "place": list(places),
            "gap_seconds": [gap if isinstance(gap, int) else None for gap in gaps],
            "gap_status": [
                None if place is None else "ok" if isinstance(gap, int) else gap
                for place, gap in zip(places, gaps, strict=True)
            ],
            "restored": [False] * len(rows),
        },
        schema_overrides={"p_win": pl.Float64, "p_top10": pl.Float64, "gap_seconds": pl.Int64},
    )


def names(group):
    return [rider["name"] for rider in group["riders"]]


def test_riders_with_the_same_gap_form_one_group_in_the_order_of_their_places():
    drawn = road(riders(("c", 3, 14, 0.1), ("a", 1, 0, 0.2), ("b", 2, 14, 0.3)), "f")

    assert [(group["seconds"], names(group)) for group in drawn["groups"]] == [
        (0, ["A"]),
        (14, ["B", "C"]),
    ]
    assert [group["label"] for group in drawn["groups"]] == ["+0:00", "+0:14 (2)"]


def test_the_road_says_it_is_the_observed_finish():
    drawn = road(riders(("a", 1, 0, 0.2)), "f")

    assert drawn["view"] == "observed"
    assert drawn["label"] == "Observed · official gaps"


def test_the_first_two_minutes_take_three_fifths_of_a_long_road():
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 120, 0.1), ("c", 3, 1320, 0.1)), "f")

    assert drawn["knots"] == [[0, 0.0], [120, 0.6], [1320, 1.0]]
    assert [group["at"] for group in drawn["groups"]] == pytest.approx([0.0, 0.6, 1.0])
    assert position(60, drawn["knots"]) == pytest.approx(0.3)
    assert position(720, drawn["knots"]) == pytest.approx(0.8)


def test_a_finish_within_two_minutes_is_drawn_to_scale():
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 30, 0.1), ("c", 3, 60, 0.1)), "f")

    assert drawn["knots"] == [[0, 0.0], [60, 1.0]]
    assert [group["at"] for group in drawn["groups"]] == pytest.approx([0.0, 0.5, 1.0])


@pytest.mark.parametrize("longest", [130, 200])
def test_a_road_is_not_broken_when_that_would_stretch_its_far_end(longest):
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 120, 0.1), ("c", 3, longest, 0.1)), "f")

    assert drawn["knots"] == [[0, 0.0], [longest, 1.0]]


def test_a_road_is_broken_as_soon_as_that_tightens_its_far_end():
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 201, 0.1)), "f")

    assert drawn["knots"] == [[0, 0.0], [120, 0.6], [201, 1.0]]


def test_a_finish_in_one_time_is_one_group_on_the_line():
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 0, 0.1)), "f")

    assert drawn["knots"] == [[0, 0.0], [10, 1.0]]
    assert [(group["seconds"], group["at"]) for group in drawn["groups"]] == [(0, 0.0)]


def test_the_ticks_of_a_road_are_round_times_up_to_the_last_rider():
    drawn = road(riders(("a", 1, 0, 0.2), ("b", 2, 700, 0.1)), "f")

    assert [tick["label"] for tick in drawn["ticks"]] == [
        "0:00",
        "0:10",
        "0:30",
        "1:00",
        "2:00",
        "5:00",
        "10:00",
    ]
    assert all(tick["at"] == position(tick["seconds"], drawn["knots"]) for tick in drawn["ticks"])


def test_a_rider_carries_what_the_forecast_gave_and_the_band_of_that_rank():
    chances = [0.3, 0.2, 0.15, 0.1, 0.05, 0.04, 0.03, 0.02, 0.01, 0.009, 0.008]
    field = [(f"r{n:02d}", n + 1, n, p) for n, p in enumerate(chances)]

    drawn = road(riders(*field, ("z", 12, 20, None)), "f")

    by_name = {rider["name"]: rider for group in drawn["groups"] for rider in group["riders"]}
    assert by_name["R00"] == {
        "name": "R00",
        "team": "T",
        "place": 1,
        "forecast": 1,
        "chance": "30.0%",
        "band": "top3",
        "restored": False,
        "tag": "R00 (winner, forecast 1)",
    }
    assert [by_name[name]["band"] for name in ("R02", "R03", "R09", "R10")] == [
        "top3",
        "top10",
        "top10",
        "other",
    ]
    assert (by_name["Z"]["forecast"], by_name["Z"]["chance"], by_name["Z"]["band"]) == (
        None,
        None,
        "out",
    )


def tags(drawn):
    return {rider["name"]: rider["tag"] for group in drawn["groups"] for rider in group["riders"]}


def test_the_winner_and_the_three_the_forecast_put_first_are_named_on_the_road():
    table = riders(
        ("a", 1, 0, 0.01), ("b", 2, 5, 0.4), ("c", 3, 5, 0.3), ("d", 4, 9, 0.2), ("e", 5, 9, 0.02)
    )

    assert tags(road(table, "f")) == {
        "A": "A (winner)",
        "B": "B (forecast 1)",
        "C": "C (forecast 2)",
        "D": "D (forecast 3)",
        "E": None,
    }


def test_a_winner_outside_the_field_is_named_without_a_rank():
    table = riders(("a", 1, 0, None), ("b", 2, 5, 0.4))

    assert tags(road(table, "f"))["A"] == "A (winner)"


@pytest.mark.parametrize(
    ("name", "surname"),
    [
        ("Simon Philip YATES", "YATES"),
        ("Mikel LANDA MEANA", "LANDA MEANA"),
        ("Brandon McNULTY", "McNULTY"),
        ("Gregor MÜHLBERGER", "MÜHLBERGER"),
        ("Jean-Pierre DRUCKER", "DRUCKER"),
        ("Edvald BOASSON-HAGEN", "BOASSON-HAGEN"),
        ("no capitals", "no capitals"),
    ],
)
def test_a_rider_is_named_on_the_road_by_the_surname(name, surname):
    table = riders(("a", 1, 0, 0.5)).with_columns(name=pl.lit(name))

    assert tags(road(table, "f")) == {name: f"{surname} (winner, forecast 1)"}


def test_riders_without_a_usable_gap_are_listed_apart_and_not_drawn():
    table = riders(("a", 1, 0, 0.2), ("b", 2, "contradicts_rank", 0.1), ("c", 3, "unreadable", 0.1))

    assert [names(group) for group in road(table, "f")["groups"]] == [["A"]]
    assert apart(table, "f").to_dict(as_series=False) == {
        "place": [2, 3],
        "rider": ["B", "C"],
        "team": ["T", "T"],
        "why": ["time contradicts the ranking", "not given"],
    }


def test_riders_without_a_place_are_neither_drawn_nor_listed():
    table = riders(("a", 1, 0, 0.2), ("b", None, None, 0.8))

    drawn = road(table, "f")

    assert [names(group) for group in drawn["groups"]] == [["A"]]
    # the forecast rank still counts the whole field
    assert drawn["groups"][0]["riders"][0]["forecast"] == 2
    assert apart(table, "f").is_empty()


@pytest.mark.parametrize(
    ("finish_id", "knots"),
    [
        ("2019-tour-de-france-01", [[0, 0.0], [10, 1.0]]),
        ("2019-tour-de-france-18", [[0, 0.0], [120, 0.6], [1387, 1.0]]),
        ("2019-tour-de-france-12", [[0, 0.0], [120, 0.6], [415, 1.0]]),
    ],
    ids=["bunch sprint", "mountain", "time trial"],
)
def test_a_published_finish_is_drawn_at_the_gaps_of_its_table(finish_id, knots):
    _, table = load(DATA)
    classified = table.filter(pl.col("finish_id") == finish_id, pl.col("place").is_not_null())
    # counted, not mapped: two riders of one name must both be drawn
    gaps = Counter(
        classified.filter(pl.col("gap_status") == "ok").select("name", "gap_seconds").iter_rows()
    )

    drawn = json.loads(json.dumps(road(table, finish_id)))

    shown = Counter(
        (rider["name"], group["seconds"]) for group in drawn["groups"] for rider in group["riders"]
    )
    assert shown == gaps
    assert drawn["knots"] == knots
    assert all(
        group["at"] == pytest.approx(position(group["seconds"], knots)) for group in drawn["groups"]
    )
    assert shown.total() + apart(table, finish_id).height == classified.height


def test_the_share_of_contradicting_times_is_among_the_times_read():
    table = riders(
        ("a", 1, 0, 0.2),
        ("b", 2, 5, 0.1),
        ("c", 3, 5, 0.1),
        ("d", 4, "contradicts_rank", 0.1),
        ("e", 5, "unreadable", 0.1),
        ("f", None, None, 0.1),
    )

    assert contradiction_share(table) == 0.25
