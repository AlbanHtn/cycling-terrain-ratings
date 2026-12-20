from dataclasses import replace
from datetime import date
from itertools import permutations

import numpy as np
import polars as pl
import pytest
from test_eval_report import RIDERS, make_tables

from cycling_ratings.evaluate import winner_probabilities
from cycling_ratings.forecasts import Tables, _finishes_by_edition
from cycling_ratings.ratings.plackett_luce import Setting
from cycling_ratings.simulate_race import (
    ActualWins,
    Scales,
    SpreadPlackettLuce,
    actual_stage_wins,
    race_card,
    race_cards,
    simulate_places,
    simulate_race,
)
from cycling_ratings.terrain import CLASSES

# far from each other, so that using one in place of the other changes the figures
SCALES = Scales(win=1.3, top10=0.5)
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
    unknown = pl.col("finish_id").str.starts_with(EDITION)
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
    found = simulate_places(card, 0, SCALES, draws=4_000, seed=1).sort("rider_id")

    strengths = card.stages[0].log_strengths
    assert np.ptp(strengths) > 0.5
    assert found["p_top10"][int(strengths.argmax())] > found["p_top10"][int(strengths.argmin())]
    ranked = np.argsort(np.argsort(strengths))
    placed = np.argsort(np.argsort(found["p_top10"].to_numpy()))
    assert np.corrcoef(ranked, placed)[0, 1] > 0.9


def exact_podium(log_strengths, scale):
    weights = np.exp(scale * log_strengths)
    total = weights.sum()
    found = np.zeros(len(weights))
    for first, second, third in permutations(range(len(weights)), 3):
        chance = (
            weights[first]
            / total
            * weights[second]
            / (total - weights[first])
            * weights[third]
            / (total - weights[first] - weights[second])
        )
        found[[first, second, third]] += chance
    return found


def test_the_podium_is_drawn_at_the_scale_of_the_top_10(card):
    found = simulate_places(card, 0, SCALES, draws=40_000, seed=7).sort("rider_id")

    exact = exact_podium(card.stages[0].log_strengths, SCALES.top10)
    assert np.abs(found["p_podium"].to_numpy() - exact).max() < 0.02
    wrong = exact_podium(card.stages[0].log_strengths, SCALES.win)
    assert np.abs(wrong - exact).max() > 0.05


def test_the_win_does_not_depend_on_the_scale_of_the_top_10_and_the_podium_does(card):
    flat = Scales(win=SCALES.win, top10=1e-6)

    found = simulate_places(card, 0, flat, draws=40_000, seed=7)

    assert np.abs(found["p_podium"].to_numpy() - 3 / len(card.field)).max() < 0.02
    exact = winner_probabilities(SCALES.win * card.stages[0].log_strengths)
    assert np.allclose(found.sort("rider_id")["p_win"].to_numpy(), exact)
    assert np.ptp(exact) > 0.01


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


def test_the_error_of_a_class_is_shared_by_the_stages_of_that_class(card):
    # only the deviation of the classes is uncertain: the two flat stages share one error and the
    # third stage has none, so its chance stays exact
    noisy = replace(
        card,
        rating_variance=np.zeros(len(card.field)),
        deviation_variance=np.full((len(card.field), len(CLASSES)), 4.0),
    )

    on = simulate_race(noisy, SCALES, draws=60_000, seed=4, uncertainty=True)

    exact = exact_win_probabilities(card, SCALES)
    row = on.riders.sort("stage_wins").row(-1, named=True)
    index = card.field.index(row["rider_id"])
    flat = (row["stage_wins"] - exact[2, index]) / 2
    independent = 1 - (1 - flat) ** 2 * (1 - exact[2, index])
    assert row["at_least_one"] < independent - 0.01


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


def test_a_win_outside_the_field_is_counted_apart_and_not_lost(tables, card):
    actual = actual_stage_wins(tables, EDITION)
    outsider = pl.DataFrame(
        {"rider_id": ["outsider"], "actual_wins": [1]}, schema=actual.riders.schema
    )
    extra = ActualWins(riders=pl.concat([actual.riders, outsider]), teams=actual.teams)

    found = simulate_race(card, SCALES, draws=500, seed=1)

    assert found.with_actual(actual).outside_field == 0
    beyond = found.with_actual(extra)
    assert beyond.outside_field == 1
    assert beyond.riders["actual_wins"].sum() + beyond.outside_field == len(card.stages) + 1


def overlapping(tables):
    """The third race of 2012 is still running when the fourth starts."""
    end = pl.when(pl.col("edition_id") == "2012-race-2").then(date(2012, 3, 23))
    return Tables(
        tables.races.with_columns(end_date=end.otherwise("end_date")),
        tables.finishes,
        tables.results,
    )


def learnt_by_hand(tables, edition_id, field):
    editions = _finishes_by_edition(tables)
    start = tables.races.row(by_predicate=pl.col("edition_id") == edition_id, named=True)[
        "start_date"
    ]
    over = tables.races.filter(pl.col("end_date") < start)
    model = new_model()
    for edition in over.sort("end_date", "start_date", "edition_id")["edition_id"]:
        for finish in editions[edition]:
            model.update(finish)
    return [model.log_strengths(field, finish.terrain, start) for finish in editions[edition_id]]


def test_cards_built_in_one_pass_hold_only_what_had_ended_at_the_start_of_each_race(tables):
    changed = overlapping(tables)
    names = ["2012-race-4", "2012-race-1", "2012-race-3"]

    together = race_cards(changed, new_model, names)

    assert sorted(together) == sorted(names)
    for name in names:
        expected = learnt_by_hand(changed, name, together[name].field)
        for stage, strengths in zip(together[name].stages, expected, strict=True):
            assert np.array_equal(stage.log_strengths, strengths)


def test_a_race_without_a_date_has_no_card(tables):
    undated = pl.when(pl.col("edition_id") == EDITION).then(None).otherwise("start_date")
    changed = Tables(tables.races.with_columns(start_date=undated), tables.finishes, tables.results)

    with pytest.raises(ValueError, match=EDITION):
        race_cards(changed, new_model, [EDITION])
