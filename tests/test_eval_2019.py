from functools import partial

import numpy as np
import polars as pl
import pytest
from test_eval_report import RIDERS, WITH_ELO, make_tables

from cycling_ratings.eval_2019 import (
    PLACKETT_LUCE,
    Difference,
    check_unchanged,
    confirmed_stages,
    follows_a_gap_or_unlisted,
    measure,
    only,
    plackett_luce_section,
    plackett_luce_verdict,
    reading,
    render,
    render_all,
    skipping,
    variant_losses,
    verdict,
    with_empty_place,
    without_model,
    without_restored,
)
from cycling_ratings.eval_report import evaluate, rankings_of, wanted_finishes
from cycling_ratings.forecasts import Tables, forecasts
from cycling_ratings.ratings import plackett_luce
from cycling_ratings.ratings.elo import TERRAIN_SETTING, Elo

DEV, JUDGED = range(2012, 2019), range(2019, 2020)


def staged_tables(seasons=(2011, 2012, 2019)):
    """The tables of the evaluation tests with the columns the sensitivities read."""
    tables = make_tables(seasons)
    finishes = tables.finishes.with_columns(
        stage_check=pl.lit("name"), listed_index=pl.col("stage_order") - 1
    )
    return Tables(tables.races, finishes, tables.results.with_columns(restored=pl.lit(False)))


def below(mean, low=-0.2, high=-0.1):
    return Difference(100, mean, low, high)


def test_a_model_beats_another_on_the_sign_of_the_mean_difference():
    assert reading(below(-0.15)) == "below 0"
    assert reading(below(-0.01, -0.2, 0.1)) == "below 0, not distinguishable from 0"
    assert reading(below(0.01, -0.1, 0.2)) == "not below 0, not distinguishable from 0"
    assert reading(below(0.3, 0.2, 0.4)) == "not below 0"


def test_the_ratings_by_terrain_are_dropped_when_c2_fails():
    found = verdict(c1=below(-0.2), c2=below(0.1, 0.05, 0.2), confirmed=below(0.1, 0.05, 0.2))

    assert found.retained == "elo"
    assert not found.back_to_scoping
    assert "dropped" in found.text


def test_the_ratings_by_terrain_are_retained_on_c2_alone_and_c1_is_said_to_fail():
    found = verdict(c1=below(0.1, 0.05, 0.2), c2=below(-0.2), confirmed=below(-0.1))

    assert found.retained == "elo_terrain"
    assert "does not beat the reference" in found.text
    assert "does not beat" not in verdict(below(-0.2), below(-0.2), below(-0.1)).text


def test_signs_that_differ_on_the_confirmed_types_send_the_question_back_to_scoping():
    found = verdict(c1=below(-0.2), c2=below(-0.2), confirmed=below(0.01, -0.1, 0.1))

    assert found.back_to_scoping
    assert "back to scoping" in found.text


def test_a_rank_held_by_no_row_among_the_first_ten_is_an_empty_place():
    tables = staged_tables()
    gap, tie, low = "2012-race-0-01", "2012-race-0-02", "2012-race-0-03"
    rank, finish = pl.col("rank"), pl.col("finish_id")
    results = tables.results.filter(~((finish == gap) & (rank == 3))).with_columns(
        rank=pl.when((finish == tie) & (rank == 5)).then(4).otherwise(rank)
    )
    results = results.filter(~((finish == low) & (rank == 11)))

    found = with_empty_place(Tables(tables.races, tables.finishes, results))

    assert found == {gap, tie}


def test_a_stage_follows_a_gap_when_the_list_has_a_stage_before_it_that_is_not_kept():
    tables = staged_tables()
    finish = pl.col("finish_id")
    finishes = tables.finishes.with_columns(
        listed_index=pl.when(finish == "2012-race-0-03")
        .then(3)
        .when(finish == "2012-race-1-02")
        .then(None)
        .otherwise("listed_index"),
        stage_check=pl.when(finish == "2012-race-2-02")
        .then(pl.lit("unlisted"))
        .otherwise("stage_check"),
    )

    found = follows_a_gap_or_unlisted(Tables(tables.races, finishes, tables.results))

    # an unknown place in the list shows no gap, neither for the stage nor for the next one
    assert found == {"2012-race-0-03", "2012-race-2-02"}


def test_restored_rows_leave_the_history_the_fields_and_the_results():
    tables = staged_tables()
    added = (pl.col("finish_id") == "2012-race-0-01") & (pl.col("rank") == 1)
    results = tables.results.with_columns(restored=added)

    found = without_restored(Tables(tables.races, tables.finishes, results))

    assert found.results.height == results.height - 1
    assert not found.results["restored"].any()


def test_a_finish_that_is_not_learnt_still_gives_the_field_of_the_next_one():
    tables = staged_tables()
    skipped, target = "2012-race-1-01", "2012-race-1-02"

    deaf = skipping(WITH_ELO, {skipped})
    found = forecasts(tables, deaf["elo"], [target])[target]
    learnt = forecasts(tables, WITH_ELO["elo"], [target, skipped])

    assert found.target == learnt[target].target
    assert len(found.target.field) == len(RIDERS)
    assert not np.array_equal(found.log_strengths, learnt[target].log_strengths)
    # what was known before the skipped stage, which has the same field, class and start
    assert np.array_equal(found.log_strengths, learnt[skipped].log_strengths)


@pytest.fixture(scope="module")
def evaluation():
    return evaluate(staged_tables(), JUDGED, models=WITH_ELO)


def test_numbers_that_are_given_are_not_fitted_again(evaluation):
    again = evaluate(staged_tables(), JUDGED, models=WITH_ELO, numbers=evaluation.numbers)

    assert again.numbers == evaluation.numbers
    assert again.scores.equals(evaluation.scores)

    doubled = {name: (2 * first, second) for name, (first, second) in evaluation.numbers.items()}
    other = evaluate(staged_tables(), JUDGED, models=WITH_ELO, numbers=doubled)
    assert not other.scores.equals(evaluation.scores)


def test_a_subset_of_finishes_keeps_their_scores_and_their_riders(evaluation):
    kept = {"2019-race-0-02", "2019-race-3-03"}

    found = only(evaluation, kept)

    assert set(found.scores["finish_id"]) == kept
    probabilities, outcomes, editions, finishes = found.top10["elo", "later_stage"]
    assert set(finishes) == kept
    assert probabilities.size == outcomes.size == editions.size == 2 * len(RIDERS)


def write_confirmed(path, tables, **changed):
    stages = (
        tables.finishes.join(tables.races, on="edition_id")
        .filter((pl.col("year") == 2019) & (pl.col("stage_order") >= 2))
        .filter(pl.col("terrain").is_not_null())
        .select("finish_id", "terrain")
        .with_columns(confirmed=pl.col("finish_id") != "2019-race-0-02")
    )
    for column, value in changed.items():
        stages = stages.with_columns(
            pl.when(pl.col("finish_id") == "2019-race-1-02")
            .then(pl.lit(value))
            .otherwise(column)
            .alias(column)
        )
    stages.write_csv(path)
    return path


def test_the_confirmed_stages_are_those_the_table_confirms(tmp_path):
    tables = staged_tables()
    path = write_confirmed(tmp_path / "types.csv", tables)

    found = confirmed_stages(path, tables, JUDGED)

    assert len(found) == 5
    assert "2019-race-0-02" not in found


def test_a_table_of_types_that_does_not_fit_the_stages_stops_the_run(tmp_path):
    tables = staged_tables()

    with pytest.raises(ValueError, match="2019-race-1-02"):
        confirmed_stages(
            write_confirmed(tmp_path / "types.csv", tables, terrain="hilly"), tables, JUDGED
        )
    with pytest.raises(ValueError, match="2019-race-1-02"):
        confirmed_stages(
            write_confirmed(tmp_path / "other.csv", tables, finish_id="2019-x-02"), tables, JUDGED
        )


def test_a_variant_of_the_classes_is_scored_with_a_beta_of_its_own():
    tables = staged_tables()
    fitted_on = wanted_finishes(tables, DEV)
    wanted = wanted_finishes(tables, JUDGED)
    rankings = rankings_of(tables, [*fitted_on, *wanted])
    models = {name: WITH_ELO[name] for name in ("reference", "floor")}
    models["elo_terrain"] = partial(Elo, TERRAIN_SETTING)
    expected = evaluate(tables, JUDGED, models=models)

    found = variant_losses(tables, TERRAIN_SETTING, fitted_on, wanted, rankings)

    scored = expected.scores.filter(
        (pl.col("model") == "elo_terrain") & (pl.col("group") == "later_stage")
    )
    assert found == pytest.approx(dict(scored.select("finish_id", "log_loss").iter_rows()))


@pytest.fixture(scope="module")
def measures():
    tables = staged_tables()
    confirmed = {f"2019-race-{number}-02" for number in range(5)}
    return measure(tables, JUDGED, confirmed, models=WITH_ELO, check=lambda numbers: None)


def test_the_numbers_are_checked_before_anything_else_is_measured():
    def refuse(numbers):
        assert sorted(numbers) == ["elo", "elo_terrain", "reference"]
        raise RuntimeError("numbers moved")

    with pytest.raises(RuntimeError, match="numbers moved"):
        measure(staged_tables(), JUDGED, set(), models=WITH_ELO, check=refuse)


def test_every_sensitivity_covers_the_judged_season_and_the_development_ones(measures):
    report = render(measures, replayed=5)

    for name in (
        "all finishes",
        "no empty place in the first ten",
        "no unlisted stage, none after a gap",
        "no restored row",
        "unlisted stages not learnt",
        "classes as built",
        "flat and hilly merged",
        "time trials and mountain alone",
        "dealt again within each edition, seed 2",
        "first",
    ):
        assert f"| {name} | 2019 |" in report
        assert f"| {name} | 2012 to 2018 |" in report


def test_the_report_reads_the_criteria_on_the_judged_season(measures):
    report = render(measures, replayed=5)

    assert report.startswith("# Forecasts of 2019")
    assert "| C1 | all finishes | 12 | elo_terrain minus reference |" in report
    assert "| C2 | all finishes | 12 | elo_terrain minus elo |" in report
    assert "| C2 | confirmed types alone | 5 | elo_terrain minus elo |" in report
    assert "| C2 | no empty place in the first ten | 12 |" in report
    assert "| elo_terrain | no empty place in the first ten |" in report
    assert "## Verdict" in report
    assert "## Stages with an earlier stage" in report
    assert "## Replay" in report


WITH_PLACKETT_LUCE = {
    **{name: model for name, model in WITH_ELO.items() if name != "floor"},
    PLACKETT_LUCE: partial(plackett_luce.PlackettLuce, plackett_luce.Setting(prior=1, rho=1)),
    "floor": WITH_ELO["floor"],
}


@pytest.fixture(scope="module")
def measures_with_plackett_luce():
    tables = staged_tables()
    confirmed = {f"2019-race-{number}-02" for number in range(5)}
    return measure(tables, JUDGED, confirmed, models=WITH_PLACKETT_LUCE, check=lambda numbers: None)


def test_without_plackett_luce_the_report_is_the_one_written_before_it(
    measures, measures_with_plackett_luce
):
    found = render(without_model(measures_with_plackett_luce, PLACKETT_LUCE), replayed=5)

    assert found == render(measures, replayed=5)
    assert PLACKETT_LUCE not in found


def test_earlier_lines_that_change_stop_the_run():
    written = "# Forecasts of 2019\n\nelo 3.8130\n"

    check_unchanged(written, written)
    check_unchanged(written + "\n## Plackett-Luce\n\nanything\n", written)
    with pytest.raises(RuntimeError, match="changed"):
        check_unchanged(written, written.replace("3.8130", "3.8131"))


def test_plackett_luce_is_retained_when_it_beats_the_elo_by_terrain():
    found = plackett_luce_verdict(below(-0.05, -0.1, 0.02), confirmed=below(-0.1))

    assert found.retained == PLACKETT_LUCE
    assert not found.back_to_scoping
    assert "not distinguishable from 0" in found.text


def test_the_elo_by_terrain_stays_when_plackett_luce_does_not_beat_it():
    found = plackett_luce_verdict(below(0.1, 0.05, 0.2), confirmed=below(0.1, 0.05, 0.2))

    assert found.retained == "elo_terrain"
    assert "not distinguishable" not in found.text


def test_plackett_luce_with_another_sign_on_the_confirmed_types_goes_back_to_scoping():
    found = plackett_luce_verdict(below(-0.2), confirmed=below(0.05, -0.1, 0.2))

    assert found.back_to_scoping
    assert "back to scoping" in found.text


def test_the_section_of_plackett_luce_compares_it_with_the_elo_by_terrain(
    measures_with_plackett_luce,
):
    parts, _ = plackett_luce_section(measures_with_plackett_luce)
    section = "\n\n".join(parts)

    assert section.startswith("## Plackett-Luce")
    assert "| all finishes | 12 | plackett_luce minus elo_terrain |" in section
    assert "| confirmed types alone | 5 | plackett_luce minus elo_terrain |" in section
    assert "| no empty place in the first ten | 12 | plackett_luce minus elo_terrain |" in section
    assert "| all finishes | 12 | plackett_luce minus reference |" in section
    assert "| all finishes | 12 | plackett_luce minus elo |" in section
    assert "| One-day races and first stages |" in section
    assert "| first |" in section
    assert "### Calibration of the top 10, plackett_luce" in section
    assert "### Verdict" in section


def test_the_full_report_adds_plackett_luce_after_the_lines_written_before(
    measures, measures_with_plackett_luce
):
    earlier = render(measures, replayed=5)

    report = render_all(measures_with_plackett_luce, replayed=5)

    assert report.startswith(earlier + "\n## Plackett-Luce\n")
    check_unchanged(report, earlier)
