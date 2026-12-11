from datetime import date

import polars as pl
import pytest
from test_eval_2019 import JUDGED, WITH_PLACKETT_LUCE, below, staged_tables

from cycling_ratings.eval_2021 import (
    Coverage,
    Expected,
    c3_verdict,
    c4_verdict,
    check_classes,
    check_dates,
    confirmed_from_types,
    coverage,
    measure_test,
    render_test,
    run_season,
)
from cycling_ratings.eval_report import evaluate
from cycling_ratings.forecasts import Tables
from cycling_ratings.test_season import Steps, StoppedRunError, up_to


def test_c3_is_met_when_both_differences_are_below_0_and_exclude_it():
    assert c3_verdict(below(-0.2), below(-0.01, -0.02, -0.005)).startswith("C3 is met")


def test_c3_is_not_distinguishable_when_an_interval_holds_0():
    found = c3_verdict(below(-0.2), below(-0.001, -0.002, 0.001))

    assert found.startswith("C3 is not distinguishable")
    assert "Brier" in found


def test_c3_is_not_met_when_a_difference_is_not_below_0():
    found = c3_verdict(below(0.05, -0.1, 0.2), below(-0.01, -0.02, -0.005))

    assert found.startswith("C3 is not met")
    assert "log loss" in found


def test_c4_reads_the_slope_against_its_bounds():
    assert c4_verdict(1.02, (0.95, 1.09)).startswith("C4 is met")
    assert c4_verdict(1.25, (1.1, 1.4)).startswith("C4 is not met")
    assert "0.95 to 1.09" in c4_verdict(1.02, (0.95, 1.09))


def season_tables(terrains, sources, labels=("1", "2", "3")):
    races = pl.DataFrame(
        {
            "edition_id": ["2021-tour", "2020-tour"],
            "year": [2021, 2020],
            "competition": ["Tour", "Tour"],
            "start_date": [date(2021, 4, 5), date(2020, 4, 5)],
        }
    )
    rows = [
        {
            "finish_id": f"2021-tour-0{order}",
            "edition_id": "2021-tour",
            "stage_order": order,
            "stage_label": label,
            "terrain": terrain,
            "terrain_source": source,
        }
        for order, (label, terrain, source) in enumerate(
            zip(labels, terrains, sources, strict=True), start=1
        )
    ]
    rows.append(
        {
            "finish_id": "2020-tour-01",
            "edition_id": "2020-tour",
            "stage_order": 1,
            "stage_label": "1",
            "terrain": "mountain",
            "terrain_source": "stage list",
        }
    )
    results = pl.DataFrame(
        schema={
            "finish_id": pl.String,
            "rider_id": pl.String,
            "rank": pl.Int64,
            "restored": pl.Boolean,
            "team": pl.String,
        }
    )
    return Tables(races, pl.DataFrame(rows), results)


ANNOUNCED = pl.DataFrame(
    {"competition": ["Tour", "Tour"], "stage": ["1", "2"], "terrain": ["flat", "hilly"]}
)
LISTED = ("stage list", "stage list", "stage list")


def test_stages_classed_as_announced_pass_and_those_not_announced_are_counted():
    tables = season_tables(("flat", "hilly", "mountain"), LISTED)

    found = check_classes(tables, 2021, ANNOUNCED)

    assert (found.listed, found.matched, found.not_announced, found.unclassed) == (3, 2, 1, 0)


def test_an_announced_stage_left_without_a_class_is_counted():
    tables = season_tables(("flat", None, None), ("stage list", "none", "none"))

    found = check_classes(tables, 2021, ANNOUNCED)

    assert (found.listed, found.matched, found.unclassed) == (1, 1, 1)


def test_no_stage_matched_to_the_announced_types_stops_the_run():
    tables = season_tables(("flat", "hilly", None), LISTED, labels=("4", "5", "6"))

    with pytest.raises(StoppedRunError, match="no stage"):
        check_classes(tables, 2021, ANNOUNCED)


def test_a_stage_classed_otherwise_than_announced_stops_the_run():
    tables = season_tables(("flat", "mountain", None), LISTED)

    with pytest.raises(StoppedRunError, match="2021-tour-02"):
        check_classes(tables, 2021, ANNOUNCED)


def test_a_class_from_the_results_file_is_not_checked_against_the_pages():
    tables = season_tables(("flat", "itt", None), ("stage list", "discipline", "none"))

    found = check_classes(tables, 2021, ANNOUNCED)

    assert (found.listed, found.matched, found.not_announced) == (1, 1, 0)


def test_a_later_stage_is_confirmed_by_its_revision_or_by_the_results_file():
    tables = season_tables(("flat", "hilly", "itt"), ("stage list", "stage list", "discipline"))
    table = pl.DataFrame(
        {"competition": ["Tour", "Tour"], "stage": ["1", "2"], "outcome": ["same", "changed"]}
    )

    assert confirmed_from_types(tables, 2021, table).finishes == {"2021-tour-03"}
    table = table.with_columns(outcome=pl.lit("same"))
    found = confirmed_from_types(tables, 2021, table)
    assert found.finishes == {"2021-tour-02", "2021-tour-03"}
    assert "2 of the 2 types" in found.note


def test_no_confirmed_stage_stops_the_run():
    tables = season_tables(("flat", "hilly", None), LISTED)
    table = pl.DataFrame({"competition": ["Tour"], "stage": ["9"], "outcome": ["same"]})

    with pytest.raises(StoppedRunError, match="confirmed"):
        confirmed_from_types(tables, 2021, table)


EDITIONS = pl.DataFrame(
    {
        "competition": ["Tour"],
        "start_date": [date(2021, 4, 5)],
        "end_date": [date(2021, 4, 7)],
        "date_source": ["edition page"],
    }
)


def dated(start):
    tables = season_tables(("flat", "hilly", None), LISTED)
    races = tables.races.with_columns(
        start_date=pl.when(pl.col("year") == 2021).then(start).otherwise(pl.col("start_date")),
        end_date=pl.lit(date(2021, 4, 7)),
        date_source=pl.lit("edition page"),
    )
    return Tables(races, tables.finishes, tables.results)


def test_the_dates_of_the_season_must_be_those_fixed_beforehand():
    check_dates(dated(pl.lit(date(2021, 4, 5))), 2021, EDITIONS)

    with pytest.raises(StoppedRunError, match="dates"):
        check_dates(dated(pl.lit(None, dtype=pl.Date)), 2021, EDITIONS)


def test_the_coverage_names_the_last_edition_and_those_without_dates():
    races = pl.DataFrame(
        {
            "edition_id": ["a", "b", "c", "d"],
            "year": [2021, 2021, 2021, 2020],
            "competition": ["Early", "Late", "Undated", "Older"],
            "start_date": [date(2021, 3, 1), date(2021, 9, 26), None, date(2020, 10, 1)],
            "end_date": [date(2021, 3, 1), date(2021, 9, 26), None, date(2020, 10, 1)],
        }
    )

    found = coverage(Tables(races, pl.DataFrame(), pl.DataFrame()), 2021)

    assert found.last == ("Late", date(2021, 9, 26))
    assert found.undated == ["Undated"]


@pytest.fixture(scope="module")
def report():
    tables = staged_tables()
    tables = Tables(
        tables.races.with_columns(competition=pl.col("edition_id")),
        tables.finishes,
        tables.results,
    )
    numbers = evaluate(tables, JUDGED, models=WITH_PLACKETT_LUCE).numbers
    confirmed = {f"2019-race-{number}-02" for number in range(5)}
    measures = measure_test(tables, 2019, numbers, confirmed, models=WITH_PLACKETT_LUCE)
    found = Coverage(last=("2019-race-5", date(2019, 4, 8)), undated=["Lost race"])
    checks = ["2 riders were renamed.", "3 stages have no type announced."]
    return render_test(measures, found, 5, checks, head="abc1234", reruns=["A first run stopped."])


def test_the_report_gives_the_criteria_and_cites_both_commits(report):
    assert report.startswith("# The test season, 2019")
    assert "`babfcac`" in report
    assert "`abc1234`" in report
    assert "| C3 | plackett_luce minus reference, log loss of the winner | 12 |" in report
    assert "| C3 | plackett_luce minus reference, Brier score of the top 10 | 12 |" in report
    assert "| C4 | calibration slope of the top 10 of plackett_luce | 12 |" in report
    assert "C3 is " in report
    assert "C4 is " in report


def test_the_report_gives_the_ablation_and_the_lines_beside_it(report):
    for line in (
        "| all finishes | 12 | elo_terrain minus elo |",
        "| all finishes | 12 | plackett_luce minus elo_terrain |",
        "| confirmed types alone | 5 | plackett_luce minus reference |",
        "| confirmed types alone | 5 | plackett_luce minus elo_terrain |",
        "| no empty place in the first ten | 12 | plackett_luce minus reference |",
    ):
        assert line in report
    for heading in (
        "## Stages with an earlier stage",
        "## One-day races and first stages",
        "## Tiers",
        "## By terrain class",
        "### Calibration of the top 10, plackett_luce",
        "### Calibration of the top 10, floor",
        "## Replay",
    ):
        assert heading in report


def test_the_report_gives_the_coverage_and_the_checks(report):
    assert "2019-race-5, which ends on 2019-04-08 by its page" in report
    assert "Lost race" in report
    assert "- 2 riders were renamed.\n- 3 stages have no type announced." in report
    assert "## Runs" in report
    assert "A first run stopped." in report


def test_a_stage_classed_otherwise_than_announced_stops_the_run_before_anything_is_scored():
    tables = dated(pl.lit(date(2021, 4, 5)))
    tables = Tables(
        tables.races,
        tables.finishes.with_columns(terrain=pl.Series(["flat", "mountain", None, "mountain"])),
        tables.results,
    )
    steps = Steps(
        refuse_written=lambda: None,
        check_repository=lambda: None,
        check_inputs=lambda: None,
        check_pages=lambda: None,
        fit_numbers=lambda: {},
        build=lambda load_test: tables,
        written=lambda: up_to(tables, 2020),
    )

    def never(*args, **kwargs):
        raise AssertionError("scored")

    with pytest.raises(StoppedRunError, match="not classed as announced"):
        run_season(
            lambda frame: frame,
            2021,
            steps,
            Expected(EDITIONS, ANNOUNCED, never),
            models={"never": never},
        )
