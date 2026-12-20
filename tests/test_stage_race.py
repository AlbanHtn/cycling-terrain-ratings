"""The stage race page: what it reads back from the tables and what it shows of a race."""

from functools import partial

import numpy as np
import polars as pl
import pytest
from test_marts import NAMES, make_tables, marts

from cycling_ratings.frozen import PLACKETT_LUCE
from cycling_ratings.simulate_race import (
    Scales,
    SpreadPlackettLuce,
    actual_stage_wins,
    race_cards,
    simulate_race,
)
from cycling_ratings.stage_race import (
    DRAWS,
    SEED,
    after_stage,
    card_of,
    rider_table,
    stage_races,
    stage_table,
    team_table,
)

EDITION = "2012-b"
STAGES = ["2012-b-01", "2012-b-02"]
NAMES_OF = dict(NAMES.iter_rows())


def tables():
    found = marts()
    finishes = found.finishes.join(
        found.wikipedia, on="finish_id", how="left", maintain_order="left"
    )
    return finishes, found.riders, found.cards


def card():
    finishes, riders, cards = tables()
    return card_of(finishes, riders, cards, EDITION)


def start_card():
    return race_cards(make_tables(), partial(SpreadPlackettLuce, PLACKETT_LUCE), [EDITION])[EDITION]


def with_outsider_winning(riders):
    """r12 was not classified in the first stage; they win the second one."""
    second = pl.col("finish_id") == "2012-b-02"
    return riders.with_columns(
        place=pl.when(second & (pl.col("rider_id") == "r12"))
        .then(1)
        .when(second & (pl.col("rider_id") == "r11"))
        .then(2)
        .otherwise("place")
        .cast(pl.Int16)
    )


def test_only_the_stage_races_that_have_a_card_are_listed():
    finishes, _, cards = tables()

    assert finishes["finish_id"].to_list() == ["2012-b-01", "2012-b-02", "2019-c"]
    assert stage_races(finishes, cards)["finish_id"].to_list() == STAGES


def test_a_card_read_back_from_the_tables_is_the_card_of_the_simulator():
    read, made = card(), start_card()

    assert read.field == made.field
    assert read.teams == tuple(f"team of {rider} at 2012-b-01" for rider in read.field)
    assert read.start == made.start
    assert [stage.finish_id for stage in read.stages] == STAGES
    for stage, other in zip(read.stages, made.stages, strict=True):
        assert np.array_equal(stage.log_strengths, other.log_strengths)


def test_the_stage_wins_of_the_page_are_those_of_the_simulator_at_the_same_seed():
    _, riders, _ = tables()

    shown = after_stage(riders, card(), 2)

    direct = simulate_race(start_card(), Scales.from_frozen(), DRAWS, SEED)
    assert shown.draws == DRAWS
    assert shown.seed == SEED
    columns = ["rider_id", "stage_wins", "stage_wins_exact", "at_least_one", "best_stage_p"]
    assert shown.riders.select(columns).equals(direct.riders.select(columns))


def test_the_wins_expected_add_up_to_the_stages_of_the_race_so_far():
    _, riders, _ = tables()

    for upto in (1, 2):
        shown = after_stage(riders, card(), upto)

        assert shown.riders["stage_wins_exact"].sum() == pytest.approx(upto)
        assert shown.teams["stage_wins_exact"].sum() == pytest.approx(upto)


def test_adding_a_stage_to_the_cut_only_adds_wins_to_the_draws_of_the_earlier_ones():
    _, riders, _ = tables()
    whole = card()

    one = after_stage(riders, whole, 1).riders.sort("rider_id")
    two = after_stage(riders, whole, 2).riders.sort("rider_id")

    added = two["stage_wins"] - one["stage_wins"]
    assert (added >= 0).all()
    assert added.sum() == pytest.approx(1)
    assert (two["at_least_one"] >= one["at_least_one"]).all()


def test_the_real_wins_are_those_of_the_stages_so_far_by_rider_and_by_team():
    _, riders, _ = tables()

    first = after_stage(riders, card(), 1)
    both = after_stage(riders, card(), 2)

    assert first.riders["actual_wins"].sum() == 1
    assert both.riders["actual_wins"].sum() == 2
    assert both.teams["actual_wins"].sum() == 2
    reported = actual_stage_wins(make_tables(), EDITION)
    winners = both.riders.filter(pl.col("actual_wins") > 0)["rider_id"].sort()
    assert winners.to_list() == reported.riders["rider_id"].sort().to_list()


def test_a_win_of_a_rider_outside_the_field_is_counted_apart_and_not_lost():
    _, riders, _ = tables()

    shown = after_stage(with_outsider_winning(riders), card(), 2)

    assert shown.outside_field == 1
    assert shown.riders["actual_wins"].sum() == 1


def test_what_happened_in_the_race_does_not_change_what_was_expected():
    finishes, riders, cards = tables()
    reversed_places = riders.with_columns(place=(100 - pl.col("place")).cast(pl.Int16))

    again = card_of(finishes, reversed_places, cards, EDITION)

    assert again.field == card().field
    assert again.teams == card().teams
    before = after_stage(riders, card(), 2).riders
    after = after_stage(reversed_places, again, 2).riders
    expected = ["rider_id", "stage_wins", "stage_wins_exact", "at_least_one", "best_stage"]
    assert after.select(expected).equals(before.select(expected))


def test_the_tables_of_the_page_list_the_riders_and_the_teams_by_what_is_expected():
    _, riders, _ = tables()
    shown = after_stage(riders, card(), 2)

    of_riders = rider_table(shown, NAMES_OF)
    of_teams = team_table(shown)

    assert of_riders.columns == [
        "rider",
        "team",
        "expected",
        "at_least_one",
        "real",
        "best_stage",
        "best_stage_chance",
    ]
    assert of_riders["expected"].is_sorted(descending=True)
    assert of_riders["rider"].null_count() == 0
    assert of_teams.columns == ["team", "expected", "at_least_one", "real"]
    assert of_teams["expected"].is_sorted(descending=True)
    assert of_teams["real"].sum() == 2


def test_each_stage_gives_its_real_winner_with_the_chance_the_card_gave_and_the_favourite():
    _, riders, _ = tables()

    found = stage_table(riders, card(), 2, NAMES_OF)

    assert found.columns == [
        "stage",
        "winner",
        "winner_chance",
        "favourite",
        "favourite_chance",
        "note",
    ]
    assert found.height == 2
    won = riders.filter(pl.col("finish_id") == "2012-b-01", pl.col("place") == 1)["name"]
    assert found["winner"][0] == won[0]
    assert (found["favourite_chance"] >= found["winner_chance"]).all()
    assert found["favourite_chance"].min() > 1 / len(card().field)


def test_a_winner_outside_the_field_has_no_chance_given():
    _, riders, _ = tables()

    found = stage_table(with_outsider_winning(riders), card(), 2, NAMES_OF)

    assert found["winner"][1] == NAMES_OF["r12"]
    assert found["winner_chance"][1] is None
    assert found["note"].to_list() == [None, "winner not in the field"]
