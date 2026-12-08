from datetime import date, timedelta
from functools import partial
from itertools import count

import numpy as np
import polars as pl
import pytest

from cycling_ratings.eval_report import MODELS, check_replay, evaluate, read_tables, render
from cycling_ratings.evaluate import top10_probabilities
from cycling_ratings.forecasts import Tables, forecasts
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Elo, Setting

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


WITH_ELO = MODELS | {
    "elo": partial(Elo, Setting(step=4)),
    "elo_terrain": partial(Elo, Setting(step=4, rho=1)),
}


@pytest.fixture(scope="module")
def evaluation():
    return evaluate(make_tables(), range(2012, 2013), models=WITH_ELO)


def test_the_elos_scored_are_those_whose_settings_were_chosen():
    assert list(MODELS) == ["reference", "elo", "elo_terrain", "floor"]
    assert MODELS["elo"]().setting == SETTING
    assert MODELS["elo_terrain"]().setting == TERRAIN_SETTING


def test_every_model_is_scored_on_the_same_finishes(evaluation):
    by_model = {
        model: sorted(group["finish_id"]) for (model,), group in evaluation.scores.group_by("model")
    }

    assert by_model["reference"] == by_model["floor"] == by_model["elo"] == by_model["elo_terrain"]
    assert all(finish.startswith("2012") for finish in by_model["floor"])
    assert len(by_model["floor"]) == 18


def test_a_fitted_model_has_two_numbers_and_the_floor_none(evaluation):
    assert sorted(evaluation.numbers) == ["elo", "elo_terrain", "reference"]
    assert all(scale > 0 for scale, _ in evaluation.numbers.values())


def test_the_top10_of_a_model_uses_the_second_number_times_beta(evaluation):
    tables, finish = make_tables(), "2012-race-1-02"
    beta, multiple = evaluation.numbers["elo"]
    found = forecasts(tables, WITH_ELO["elo"], [finish])[finish]
    placed = tables.results.filter((pl.col("finish_id") == finish) & (pl.col("rank") <= 10))
    made = np.isin(found.target.field, placed["rider_id"])

    expected = np.mean(
        (top10_probabilities(multiple * beta * found.log_strengths, finish) - made) ** 2
    )

    scored = evaluation.scores.filter((pl.col("model") == "elo") & (pl.col("finish_id") == finish))
    assert 0.1 < multiple < 1.5
    assert scored["brier"].item() == pytest.approx(expected)


def test_the_numbers_come_from_the_development_seasons_whatever_is_scored(evaluation):
    tables = make_tables(seasons=(2011, 2012, 2019))

    later = evaluate(tables, range(2019, 2020), models=WITH_ELO)

    assert later.numbers == evaluation.numbers
    assert all(finish.startswith("2019") for finish in later.scores["finish_id"])
    assert "in sample" not in render(later, replayed=5)
    assert "in sample" in render(evaluation, replayed=5)


def test_the_report_gives_every_model_for_both_groups(evaluation):
    report = render(evaluation, replayed=5)

    assert "## Stages with an earlier stage" in report
    assert "## One-day races and first stages" in report
    assert report.count("| reference |") == report.count("| floor |") == 2
    assert report.count("| elo |") == 2
    assert report.count("elo minus reference") == 2
    assert "## Calibration of the top 10, elo" in report
    assert "no class" in report


def test_the_slope_of_every_fitted_model_comes_with_its_interval(evaluation):
    report = render(evaluation, replayed=5)

    slopes = {
        model: [
            line.split("|")[7].strip()
            for line in report.splitlines()
            if line.startswith(f"| {model} |")
        ]
        for model in ("reference", "elo", "elo_terrain", "floor")
    }
    # the later stages come first; the other group of these tables is very small
    assert all(" to " in slopes[model][0] for model in ("reference", "elo", "elo_terrain"))
    assert all("(" in slopes[model][1] for model in ("reference", "elo", "elo_terrain"))
    assert not any("(" in slope for slope in slopes["floor"])


def test_the_report_sets_the_elo_by_terrain_against_the_global_one(evaluation):
    report = render(evaluation, replayed=5)

    assert report.count("| elo_terrain |") == 2
    assert report.count("- elo_terrain minus elo: log loss") == 2


def test_every_model_is_replayed_and_one_that_changes_stops_the_run():
    instances = count()

    class Drifting:
        def __init__(self):
            self.number = next(instances)

        def copy(self):
            return self

        def update(self, finish):
            pass

        def log_strengths(self, field, terrain, start):
            return np.arange(len(field)) * float(self.number)

    tables = make_tables()
    sample = ["2012-race-1-02"]

    check_replay(tables, WITH_ELO, sample)
    with pytest.raises(RuntimeError, match="drifting"):
        check_replay(tables, WITH_ELO | {"drifting": Drifting}, sample)


def test_a_finish_left_out_is_counted():
    tables = make_tables()
    winner = (pl.col("finish_id") == "2012-race-0-02") & (pl.col("rank") == 1)
    results = tables.results.with_columns(
        rider_id=pl.when(winner).then(pl.lit("stranger")).otherwise("rider_id")
    )

    found = evaluate(
        Tables(tables.races, tables.finishes, results), range(2012, 2013), models=WITH_ELO
    )

    assert found.left_out == {("later_stage", "winner outside the field"): 1}
    assert found.scores.height == 4 * 17


def test_seasons_after_the_last_one_asked_are_never_read(tmp_path):
    tables = make_tables(seasons=(2018, 2019, 2020))
    for name in ("races", "finishes", "results"):
        getattr(tables, name).write_parquet(tmp_path / f"{name}.parquet")

    found = read_tables(tmp_path, last_season=2018)

    assert found.races["year"].unique().to_list() == [2018]
    assert found.finishes.height == 18
    assert found.results.height == 18 * len(RIDERS)
