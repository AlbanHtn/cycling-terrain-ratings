from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from cycling_ratings.eval_report import evaluate, read_tables, render
from cycling_ratings.forecasts import Tables

RIDERS = [f"r{number:02d}" for number in range(15)]


def make_tables(seasons=(2011, 2012)):
    """Six three-stage races a season, the strongest riders more often in front."""
    rng = np.random.default_rng(0)
    strengths = np.linspace(2, 0, len(RIDERS))
    races, finishes, results = [], [], []
    for season in seasons:
        for number in range(6):
            edition = f"{season}-race-{number}"
            start = date(season, 3, 1) + timedelta(weeks=number)
            races.append(
                {
                    "edition_id": edition,
                    "year": season,
                    "tier": "first",
                    "kind": "stages",
                    "start_date": start,
                    "end_date": start + timedelta(days=2),
                }
            )
            for stage in (1, 2, 3):
                finish = f"{edition}-{stage:02d}"
                finishes.append(
                    {
                        "finish_id": finish,
                        "edition_id": edition,
                        "stage_order": stage,
                        "terrain": None if stage == 3 else "flat",
                    }
                )
                order = np.argsort(-(strengths + rng.gumbel(size=len(RIDERS))))
                results += [
                    {"finish_id": finish, "rider_id": RIDERS[rider], "rank": rank}
                    for rank, rider in enumerate(order, start=1)
                ]
    return Tables(pl.DataFrame(races), pl.DataFrame(finishes), pl.DataFrame(results))


@pytest.fixture(scope="module")
def evaluation():
    return evaluate(make_tables(), range(2012, 2013))


def test_the_reference_and_the_floor_are_scored_on_the_same_finishes(evaluation):
    by_model = {
        model: sorted(group["finish_id"]) for (model,), group in evaluation.scores.group_by("model")
    }

    assert by_model["reference"] == by_model["floor"]
    assert all(finish.startswith("2012") for finish in by_model["floor"])
    assert len(by_model["floor"]) == 18


def test_theta_favours_the_riders_with_more_points(evaluation):
    assert evaluation.theta > 0


def test_both_thetas_come_from_the_development_seasons_whatever_is_scored(evaluation):
    tables = make_tables(seasons=(2011, 2012, 2019))

    later = evaluate(tables, range(2019, 2020))

    assert (later.theta, later.theta_top10) == (evaluation.theta, evaluation.theta_top10)
    assert all(finish.startswith("2019") for finish in later.scores["finish_id"])
    assert "in sample" not in render(later, replayed=5)
    assert "in sample" in render(evaluation, replayed=5)


def test_the_report_gives_both_models_for_both_groups(evaluation):
    report = render(evaluation, replayed=5)

    assert "## Stages with an earlier stage" in report
    assert "## One-day races and first stages" in report
    assert report.count("| reference |") == report.count("| floor |") == 2
    assert "no class" in report


def test_a_finish_left_out_is_counted():
    tables = make_tables()
    winner = (pl.col("finish_id") == "2012-race-0-02") & (pl.col("rank") == 1)
    results = tables.results.with_columns(
        rider_id=pl.when(winner).then(pl.lit("stranger")).otherwise("rider_id")
    )

    found = evaluate(Tables(tables.races, tables.finishes, results), range(2012, 2013))

    assert found.left_out == {("later_stage", "winner outside the field"): 1}
    assert found.scores.height == 34


def test_seasons_after_the_last_one_asked_are_never_read(tmp_path):
    tables = make_tables(seasons=(2018, 2019, 2020))
    for name in ("races", "finishes", "results"):
        getattr(tables, name).write_parquet(tmp_path / f"{name}.parquet")

    found = read_tables(tmp_path, last_season=2018)

    assert found.races["year"].unique().to_list() == [2018]
    assert found.finishes.height == 18
    assert found.results.height == 18 * len(RIDERS)
