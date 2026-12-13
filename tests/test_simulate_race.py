from dataclasses import replace

import numpy as np
import polars as pl
import pytest
from test_eval_report import RIDERS, make_tables

from cycling_ratings.evaluate import winner_probabilities
from cycling_ratings.forecasts import Tables
from cycling_ratings.ratings.plackett_luce import Setting
from cycling_ratings.simulate_race import (
    Scales,
    SpreadPlackettLuce,
    actual_stage_wins,
    race_card,
    simulate_places,
    simulate_race,
)

SCALES = Scales(win=1.0, top10=0.8)
EDITION = "2012-race-3"


def new_model():
    return SpreadPlackettLuce(Setting(prior=1, rho=1))


def with_teams(tables):
    teams = {rider: f"team-{number % 4}" for number, rider in enumerate(RIDERS)}
    results = tables.results.with_columns(
        team=pl.col("rider_id").replace_strict(teams), restored=pl.lit(False)
    )
    return Tables(tables.races, tables.finishes, results)


@pytest.fixture(scope="module")
def tables():
    return with_teams(make_tables((2011, 2012)))


@pytest.fixture(scope="module")
def card(tables):
    return race_card(tables, new_model, EDITION)


def test_the_card_has_the_field_of_the_first_stage_and_the_stages_in_order(tables, card):
    first = tables.results.filter(pl.col("finish_id") == f"{EDITION}-01")

    assert card.field == tuple(sorted(first["rider_id"]))
    assert [stage.finish_id for stage in card.stages] == [f"{EDITION}-0{n}" for n in (1, 2, 3)]
    assert [stage.terrain for stage in card.stages] == ["flat", "flat", None]
    assert card.teams == tuple(f"team-{RIDERS.index(rider) % 4}" for rider in card.field)


def test_the_ratings_are_those_of_the_start_and_nothing_is_learnt_during_the_race(tables, card):
    # the stages of one terrain class have the same strengths: no stage teaches the next one
    assert np.array_equal(card.stages[0].log_strengths, card.stages[1].log_strengths)


def test_what_was_not_known_at_the_start_does_not_change_the_card(tables, card):
    unknown = pl.col("finish_id").str.starts_with("2012-race-3-02") | pl.col(
        "finish_id"
    ).str.starts_with("2012-race-3-03")
    later = pl.col("finish_id").str.starts_with("2012-race-4") | pl.col(
        "finish_id"
    ).str.starts_with("2012-race-5")
    results = tables.results.with_columns(
        rank=pl.when(unknown | later).then(1000 - pl.col("rank")).otherwise(pl.col("rank"))
    )

    again = race_card(Tables(tables.races, tables.finishes, results), new_model, EDITION)

    assert again.field == card.field
    for stage, other in zip(card.stages, again.stages, strict=True):
        assert np.array_equal(stage.log_strengths, other.log_strengths)
    assert np.array_equal(card.rating_variance, again.rating_variance)


def exact_win_probabilities(card, scales):
    return np.array(
        [winner_probabilities(scales.win * stage.log_strengths) for stage in card.stages]
    )


def test_the_simulated_stage_wins_converge_to_the_exact_probabilities(card):
    found = simulate_race(card, SCALES, draws=40_000, seed=3)
    exact = exact_win_probabilities(card, SCALES)

    riders = found.riders.sort("rider_id")
    expected = exact.sum(axis=0)
    assert np.abs(riders["stage_wins"].to_numpy() - expected).max() < 0.02
    assert np.abs(riders["stage_wins_exact"].to_numpy() - expected).max() < 1e-9
    at_least_one = 1 - np.prod(1 - exact, axis=0)
    assert np.abs(riders["at_least_one"].to_numpy() - at_least_one).max() < 0.01


def test_each_stage_has_one_winner_so_the_wins_add_up_to_the_stages(card):
    found = simulate_race(card, SCALES, draws=2_000, seed=1)

    assert found.riders["stage_wins"].sum() == pytest.approx(len(card.stages))
    assert found.teams["stage_wins"].sum() == pytest.approx(len(card.stages))


def test_a_team_wins_at_least_as_often_as_each_of_its_riders(card):
    found = simulate_race(card, SCALES, draws=5_000, seed=2)
    best = found.riders.group_by("team").agg(pl.col("at_least_one").max().alias("best"))

    joined = found.teams.join(best, on="team")
    assert (joined["at_least_one"] >= joined["best"] - 1e-12).all()


def test_the_best_stage_of_a_rider_is_the_stage_where_they_are_likeliest_to_win(card):
    found = simulate_race(card, SCALES, draws=500, seed=2)
    exact = exact_win_probabilities(card, SCALES)
    labels = [stage.label for stage in card.stages]

    row = found.riders.sort("rider_id").row(0, named=True)
    assert row["best_stage"] == labels[int(exact[:, 0].argmax())]


def test_the_same_seed_gives_the_same_table_and_another_seed_another(card):
    first = simulate_race(card, SCALES, draws=1_000, seed=5)

    assert simulate_race(card, SCALES, draws=1_000, seed=5).riders.equals(first.riders)
    assert not simulate_race(card, SCALES, draws=1_000, seed=6).riders.equals(first.riders)
    assert first.seed == 5
    assert first.draws == 1_000


def test_the_places_of_a_finish_add_up_and_the_win_is_exact(card):
    found = simulate_places(card, 0, SCALES, draws=4_000, seed=1)

    assert found["p_podium"].sum() == pytest.approx(3.0)
    assert found["p_top10"].sum() == pytest.approx(10.0)
    assert found["p_win"].sum() == pytest.approx(1.0)
    exact = winner_probabilities(SCALES.win * card.stages[0].log_strengths)
    assert np.allclose(found.sort("rider_id")["p_win"].to_numpy(), exact)
    assert found["place_10"].min() >= 1
    assert (found["place_10"] <= found["median_place"]).all()
    assert (found["median_place"] <= found["place_90"]).all()
    assert found["place_90"].max() <= len(card.field)


def test_the_stronger_rider_is_placed_higher(card):
    found = simulate_places(card, 0, SCALES, draws=4_000, seed=1).sort("p_top10")

    strengths = dict(zip(card.field, card.stages[0].log_strengths, strict=True))
    weakest, strongest = found["rider_id"][0], found["rider_id"][-1]
    assert strengths[strongest] >= strengths[weakest]


def test_the_uncertainty_is_shared_by_the_stages_of_a_draw_and_is_off_by_default(card):
    assert (card.rating_variance > 0).all()
    # a rating that is very uncertain, so that the effect is plain
    wide = replace(card, rating_variance=np.full(len(card.field), 4.0))

    off = simulate_race(wide, SCALES, draws=30_000, seed=4)
    on = simulate_race(wide, SCALES, draws=30_000, seed=4, uncertainty=True)

    # one error of the rating per draw, shared by the three stages: the wins of a rider go
    # together, so the chance of at least one win falls while the wins expected do not move
    favourite = off.riders.sort("stage_wins")["rider_id"][-1]
    row_off = off.riders.filter(pl.col("rider_id") == favourite).row(0, named=True)
    row_on = on.riders.filter(pl.col("rider_id") == favourite).row(0, named=True)
    assert row_on["at_least_one"] < row_off["at_least_one"] - 0.02
    assert off.uncertainty is False and on.uncertainty is True
    assert on.riders["stage_wins"].sum() == pytest.approx(len(card.stages))


def test_the_uncertainty_widens_the_places(card):
    wide = replace(card, rating_variance=np.full(len(card.field), 4.0))

    off = simulate_places(wide, 0, SCALES, draws=8_000, seed=2).sort("rider_id")
    on = simulate_places(wide, 0, SCALES, draws=8_000, seed=2, uncertainty=True).sort("rider_id")

    assert (on["place_90"] - on["place_10"]).sum() > (off["place_90"] - off["place_10"]).sum()


def test_the_real_stage_wins_are_counted_by_rider_and_by_team(tables, card):
    found = actual_stage_wins(tables, EDITION)

    winners = tables.results.filter(
        pl.col("finish_id").str.starts_with(EDITION) & (pl.col("rank") == 1)
    )
    assert found.riders["actual_wins"].sum() == winners.height
    assert found.teams["actual_wins"].sum() == winners.height


def test_the_real_wins_are_put_next_to_the_simulated_ones(tables, card):
    found = simulate_race(card, SCALES, draws=500, seed=1).with_actual(
        actual_stage_wins(tables, EDITION)
    )

    assert found.riders["actual_wins"].sum() == len(card.stages)
    assert found.teams["actual_wins"].sum() == len(card.stages)
    assert found.riders.height == len(card.field)
