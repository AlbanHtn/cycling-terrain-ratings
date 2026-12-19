"""The forecast view and the draw: what they show and what they may read."""

from pathlib import Path

import numpy as np
import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.evaluate import DRAWS
from cycling_ratings.forecast_views import (
    DRAW_SEED,
    comparison,
    draw_view,
    drawn,
    field_view,
    figures,
    place_distribution,
)
from cycling_ratings.frozen import NUMBERS
from cycling_ratings.simulate import place_frequencies

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOP10_MULTIPLE = NUMBERS["plackett_luce"][1]
# what a rider of a view is said with: nothing of the result and no time
SAID = {"name", "team", "forecast", "chance", "top10", "p_top10", "band"}


def riders(*rows, outside=()):
    """One finish. A row is (rider, forecast chance); `outside` are riders without a forecast."""
    ids = [rider for rider, _ in rows] + list(outside)
    chances = [chance for _, chance in rows] + [None] * len(outside)
    return pl.DataFrame(
        {
            "finish_id": ["f"] * len(ids),
            "rider_id": ids,
            "name": [rider.upper() for rider in ids],
            "team": ["T"] * len(ids),
            "p_win": chances,
            "p_top10": chances,
            "median_place": [1.0] * len(ids),
            "place": list(range(1, len(ids) + 1)),
            "gap_seconds": list(range(len(ids))),
            "gap_status": ["ok"] * len(ids),
            "restored": [False] * len(ids),
        },
        schema_overrides={"p_win": pl.Float64, "p_top10": pl.Float64},
    )


def field_of(count):
    weights = np.arange(count, 0, -1, dtype=float)
    return riders(*[(f"r{i:02d}", p) for i, p in enumerate(weights / weights.sum())])


def names(view):
    return [rider["name"] for rider in view["riders"]]


def test_the_forecast_view_orders_the_field_by_chance_then_by_rider():
    view = field_view(riders(("c", 0.25), ("b", 0.25), ("a", 0.5), outside=["z"]), "f")

    assert view["view"] == "model"
    assert names(view) == ["A", "B", "C"]
    assert [rider["forecast"] for rider in view["riders"]] == [1, 2, 2]
    assert view["riders"][0]["chance"] == "50.0%"


def test_neither_view_says_anything_but_the_forecast_and_the_order():
    table = riders(("a", 0.5), ("b", 0.5), outside=["z"])

    model, draw = field_view(table, "f"), draw_view(table, "f", DRAW_SEED)

    assert set(model) == {"view", "label", "riders"}
    assert set(draw) == {"view", "label", "seed", "riders"}
    assert all(set(rider) == SAID for rider in model["riders"])
    assert all(set(rider) == SAID | {"order"} for rider in draw["riders"])


def test_neither_view_depends_on_the_result():
    table = riders(*[(f"r{i}", 0.125) for i in range(8)], outside=["z"])
    other = (
        table.filter(pl.col("p_win").is_not_null())
        .reverse()
        .with_columns(
            place=pl.int_range(1, pl.len() + 1),
            gap_seconds=pl.lit(999),
            gap_status=pl.lit("unreadable"),
            restored=pl.lit(True),
        )
    )

    assert field_view(other, "f") == field_view(table, "f")
    assert draw_view(other, "f", 3) == draw_view(table, "f", 3)


def test_the_same_seed_gives_the_same_draw_and_another_seed_another():
    table = field_of(30)

    first, again, other = (draw_view(table, "f", seed) for seed in (5, 5, 6))

    assert first == again
    assert names(first) != names(other)
    assert [rider["order"] for rider in first["riders"]] == list(range(1, 31))
    assert first["label"] == "Simulated · one draw, seed 5, no time"


def test_the_order_shown_is_the_first_of_the_draws_of_its_seed():
    table = field_of(30)

    field, orders = drawn(table, "f", 4, DRAWS)

    assert names(draw_view(table, "f", 4)) == field["name"].gather(orders[0]).to_list()


def test_a_draw_follows_the_scale_of_the_top_10():
    table = riders(("a", 0.9), ("b", 0.1))
    expected = 0.9**TOP10_MULTIPLE / (0.9**TOP10_MULTIPLE + 0.1**TOP10_MULTIPLE)

    places = place_distribution(table, "f", "a", DRAW_SEED)

    assert places.chance == pytest.approx(expected)
    assert places.wins == pytest.approx(expected, abs=0.01)
    assert 0.9 - places.wins > 0.02


def test_the_distribution_counts_each_draw_once():
    table = field_of(12)

    places = place_distribution(table, "f", "r00", DRAW_SEED, draws=500)

    assert places.places["place"].to_list() == list(range(1, 13))
    counts = places.places["draws"].to_numpy()
    assert counts.sum() == 500
    assert places.wins == counts[0] / 500
    assert places.top10 == counts[:10].sum() / 500
    reached = np.repeat(places.places["place"].to_numpy(), counts)
    assert places.median == np.median(reached)


def test_the_draws_of_a_rider_stand_beside_the_figures_of_the_tables():
    table = riders(("a", 0.9), ("b", 0.1))
    places = place_distribution(table, "f", "a", DRAW_SEED)

    said = comparison(table, "f", "a", places)

    assert said.columns == ["Figure", "These draws", "Tables of the page"]
    assert said.rows() == [
        ("Chance to win", f"{places.wins:.1%}", "90.0%"),
        ("Chance of the top 10", "100.0%", "90.0%"),
        ("Median place", "1", "1"),
    ]


@pytest.fixture(scope="module")
def published():
    return load(DATA)[1]


def strongest_favourite(table):
    return table.sort("p_win", descending=True, nulls_last=True)["finish_id"][0]


@pytest.mark.parametrize(
    "finish_id",
    ["2019-tour-de-france-11", "2013-giro-d-italia-01", None],
    ids=["opening finish", "largest field", "strongest favourite"],
)
def test_10000_draws_give_each_rider_their_chance_to_win_within_a_point(published, finish_id):
    finish_id = finish_id or strongest_favourite(published)
    field, orders = drawn(published, finish_id, DRAW_SEED, 10_000)
    exact = field["p_win"].cast(pl.Float64).to_numpy() ** TOP10_MULTIPLE

    share = place_frequencies(orders)[:, 0]

    assert np.abs(share - exact / exact.sum()).max() < 0.01


def test_the_strengths_read_from_the_tables_give_back_their_top_10(published):
    field, orders = drawn(published, "2019-tour-de-france-11", DRAW_SEED, 100_000)

    top10 = place_frequencies(orders)[:, :10].sum(axis=1)

    # the tables come from 10,000 draws of their own
    assert np.abs(top10 - field["p_top10"].to_numpy()).max() < 0.015


def placed(table, *places):
    return table.with_columns(place=pl.Series(places))


def test_the_observed_figures_are_the_winner_with_what_the_forecast_gave():
    table = riders(("a", 0.1), ("b", 0.5), ("c", 0.4))

    assert figures(table, "f", "Observed", DRAW_SEED) == [
        ("Winner", "A"),
        ("Forecast rank", "3rd of 3"),
        ("Chance given", "10.0%"),
    ]


def test_winners_of_equal_chance_share_a_rank():
    table = placed(riders(("a", 0.25), ("b", 0.5), ("c", 0.25)), 2, 3, 1)

    assert ("Forecast rank", "joint 2nd of 3") in figures(table, "f", "Observed", DRAW_SEED)


def test_a_winner_outside_the_field_is_given_no_rank_and_no_chance():
    table = placed(riders(("a", 0.6), ("b", 0.4), outside=("z",)), 2, 3, 1)

    assert figures(table, "f", "Observed", DRAW_SEED) == [
        ("Winner", "Z"),
        ("Forecast rank", "not in the field"),
    ]


@pytest.mark.parametrize(
    ("rank", "written"),
    [(1, "1st"), (3, "3rd"), (11, "11th"), (12, "12th"), (13, "13th"), (22, "22nd")],
)
def test_the_rank_of_the_winner_is_written_as_an_ordinal(rank, written):
    table = riders(*[(f"r{i:02d}", (24 - i) / 1000) for i in range(1, 24)])
    table = placed(table, *[1 if i == rank else i + 30 for i in range(1, 24)])

    assert ("Forecast rank", f"{written} of 23") in figures(table, "f", "Observed", DRAW_SEED)


def test_the_model_figures_are_the_favourite_and_nothing_of_the_result():
    table = riders(("a", 0.1), ("b", 0.5), ("c", 0.4))

    said = figures(table, "f", "Model", DRAW_SEED)

    assert said == [("Favourite", "B"), ("Win", "50.0%"), ("Top 10", "50.0%")]
    assert figures(placed(table, 3, 2, 1), "f", "Model", DRAW_SEED) == said


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_the_simulated_figures_are_the_first_of_the_draw_of_that_seed(seed):
    table = riders(("a", 0.3), ("b", 0.4), ("c", 0.3))
    first = draw_view(table, "f", seed)["riders"][0]
    rank = {"A": "joint 2nd of 3", "B": "1st of 3", "C": "joint 2nd of 3"}[first["name"]]

    said = figures(table, "f", "Simulated", seed)

    assert figures(placed(table, 3, 2, 1), "f", "Simulated", seed) == said
    assert said == [
        ("First of this draw", first["name"]),
        ("Forecast rank", rank),
        ("Chance given", first["chance"]),
    ]
