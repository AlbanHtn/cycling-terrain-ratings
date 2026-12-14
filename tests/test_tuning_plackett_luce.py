import os

import numpy as np
import pytest
from test_eval_report import RIDERS as FIELD
from test_eval_report import make_tables

from cycling_ratings.eval_report import rankings_of, wanted_finishes
from cycling_ratings.ratings.plackett_luce import Setting
from cycling_ratings.synthetic import RECOVERY_SEEDS, RIDERS, draw_peloton
from cycling_ratings.terrain import CLASSES
from cycling_ratings.tuning import PELOTON_CHOICE_SEEDS
from cycling_ratings.tuning_plackett_luce import (
    PELOTON_GRID,
    PELOTON_SETTING,
    REAL_AXES,
    SETTING,
    Races,
    choose,
    peloton_ratings,
    process_pool,
    recall,
    remember,
    render,
    score_in_parallel,
    score_on_races,
    search,
    settings_of,
    widen,
)


def test_the_peloton_grid_has_every_value_written_down_for_each_rho():
    priors = [0.25, 0.5, 1, 2, 4, 8, 16, 32, 64]

    assert len(PELOTON_GRID) == 36
    assert [setting.rho for setting in PELOTON_GRID] == [
        rho for rho in (0, 0.25, 1, 4) for _ in priors
    ]
    assert [setting.prior for setting in PELOTON_GRID[:9]] == priors
    assert all(setting.places is setting.half_life is None for setting in PELOTON_GRID)


def test_every_rider_of_a_peloton_gets_a_rating_on_every_class():
    peloton = draw_peloton(
        np.random.default_rng(0), finishes_per_class=dict.fromkeys(CLASSES, 2), terrain_sd=0.0
    )

    rated = peloton_ratings(peloton, Setting(prior=1))

    assert rated.height == RIDERS
    assert rated["flat"].equals(rated["cobbles"])
    assert rated["flat"].abs().max() > 0


def test_a_setting_with_deviations_gives_a_rating_by_class():
    peloton = draw_peloton(np.random.default_rng(0), finishes_per_class=dict.fromkeys(CLASSES, 4))

    rated = peloton_ratings(peloton, Setting(prior=1, rho=1))

    assert not rated["flat"].equals(rated["cobbles"])


def test_the_choice_is_made_among_settings_with_deviations_and_ties_go_to_the_first():
    scores = {
        Setting(1, rho=0): [0.99, 0.99],
        Setting(1, rho=1): [0.9, 0.9],
        Setting(2, rho=1): [0.9, 0.95],
        Setting(4, rho=1): [0.9, 0.95],
        Setting(1, rho=4): [0.8, 0.99],
    }

    assert choose(scores) == Setting(1, rho=1)


def test_the_seeds_that_choose_are_those_of_the_elo_and_not_those_that_judge():
    assert list(PELOTON_CHOICE_SEEDS) == [100, 101, 102, 103, 104]
    assert not set(PELOTON_CHOICE_SEEDS) & set(RECOVERY_SEEDS)


def test_the_report_gives_the_chosen_setting_and_the_correlations_that_judge_it():
    scores = {Setting(1, rho=0): [0.7, 0.6], Setting(1, rho=1): [0.95, 0.93]}

    report = render(scores, [0.95, 0.94, 0.96, 0.95, 0.95])

    assert "prior = 1, rho = 1" in report
    assert "0.9500, 0.9400, 0.9600, 0.9500, 0.9500" in report
    assert "(0.9 asked)" in report
    assert "0.6000" in report


def test_the_setting_recorded_from_the_peloton_is_in_the_grid_and_has_deviations():
    assert PELOTON_SETTING in PELOTON_GRID
    assert PELOTON_SETTING.rho > 0


def test_the_grid_of_real_races_has_every_product_of_the_one_written_down():
    assert REAL_AXES == {
        "places": (1, 3, 10, 20, None),
        "prior": (0.25, 1, 4),
        "half_life": (180, 365, 730, 1460, None),
        "rho": (0, 0.25, 1, 4),
    }
    assert len(set(settings_of(REAL_AXES))) == 300


def test_a_best_setting_inside_the_lists_or_at_a_natural_end_widens_nothing():
    assert widen(REAL_AXES, Setting(prior=1, places=10, half_life=730, rho=1)) is None
    assert widen(REAL_AXES, Setting(prior=1, places=None, half_life=None, rho=0)) is None
    assert widen(REAL_AXES, Setting(prior=1, places=1, half_life=365, rho=0.25)) is None


def test_a_best_setting_at_the_end_of_a_list_adds_the_next_value():
    low = widen(REAL_AXES, Setting(prior=0.25, places=3, half_life=180, rho=1))
    high = widen(REAL_AXES, Setting(prior=4, places=3, half_life=1460, rho=4))

    assert low == REAL_AXES | {
        "prior": (0.0625, 0.25, 1, 4),
        "half_life": (90, 180, 365, 730, 1460, None),
    }
    assert high == REAL_AXES | {
        "prior": (0.25, 1, 4, 16),
        "half_life": (180, 365, 730, 1460, 2920, None),
        "rho": (0, 0.25, 1, 4, 16),
    }


def test_the_search_goes_on_until_the_best_setting_is_inside():
    # the best of all has a prior of 128, beyond the end of the first list
    def score(settings):
        return [(abs(np.log2(setting.prior) - 7), 1.0) for setting in settings]

    best, scores = search(REAL_AXES, score)

    assert best.prior == 64
    assert {setting.prior for setting in scores} == {0.25, 1, 4, 16, 64, 256}


def test_between_exact_ties_the_smallest_rho_is_taken():
    best, _ = search(REAL_AXES, lambda settings: [(abs(s.prior - 1), 1.0) for s in settings])

    assert best.rho == 0


def test_a_setting_is_scored_on_the_later_stages_with_its_own_beta():
    tables = make_tables()
    fitting = wanted_finishes(tables, range(2012, 2013))
    rankings = rankings_of(tables, fitting)

    loss, beta = score_on_races(tables, Setting(prior=1, places=10, rho=1), fitting, rankings)

    assert beta > 0
    assert loss < np.log(len(FIELD))


def test_settings_scored_in_several_processes_give_those_of_one_process(tmp_path):
    tables = make_tables()
    for name in ("races", "finishes", "results"):
        getattr(tables, name).write_parquet(tmp_path / f"{name}.parquet")
    settings = [Setting(prior=1), Setting(prior=2, places=3, rho=1)]
    fitting = wanted_finishes(tables, range(2012, 2013))
    rankings = rankings_of(tables, fitting)

    several = score_in_parallel(settings, tmp_path, 2012, workers=2)

    alone = [score_on_races(tables, setting, fitting, rankings) for setting in settings]
    assert np.array(several) == pytest.approx(np.array(alone))


def test_the_report_gives_the_reference_the_floor_and_the_elos_next_to_the_settings():
    best = Setting(prior=1, places=10, half_life=1460, rho=1)
    races = Races(
        scores={best: (3.9, 1.1), Setting(prior=4): (4.5, 0.7)},
        best=best,
        used=[0.7, 0.8, 0.85, 0.95, 0.75],
        reference=4.09,
        floor=5.0,
        elos={"global Elo": 4.05, "Elo by terrain": 3.82},
    )
    scores = {Setting(1, rho=0): [0.7, 0.6], Setting(1, rho=1): [0.95, 0.93]}

    report = render(scores, [0.95] * 5, races)

    assert "## Real races, 2012 to 2018" in report
    assert "2 settings" in report
    assert "reference has 4.0900" in report
    assert "global Elo 4.0500" in report
    assert "Elo by terrain 3.8200" in report
    assert "4 of 5 under 0.9" in report
    assert "| 1 | 10 | 1 | 1460 | 3.9000 | 1.100 |" in report


def _tables_on_disk(tmp_path):
    tables = make_tables()
    for name in ("races", "finishes", "results"):
        getattr(tables, name).write_parquet(tmp_path / f"{name}.parquet")
    return tables


def test_a_score_written_to_the_cache_is_read_back_with_its_setting(tmp_path):
    cache = tmp_path / "scores.jsonl"
    setting = Setting(prior=0.25, places=None, half_life=730, rho=4)

    remember(cache, 2018, setting, (3.5, 0.9))

    assert recall(cache, 2018) == {setting: (3.5, 0.9)}


def test_a_line_from_another_season_or_another_model_or_cut_short_is_not_read(tmp_path):
    cache = tmp_path / "scores.jsonl"
    kept = Setting(prior=1)
    remember(cache, 2018, kept, (3.5, 0.9))
    remember(cache, 2017, Setting(prior=2), (3.0, 1.0))
    with cache.open("a", encoding="utf-8") as lines:
        lines.write('{"code": "another", "season": 2018, "setting": [4, null, null, 0]')
        lines.write(', "loss": 1.0, "beta": 1.0}' + chr(10))
        lines.write('{"code": "cut sho')

    assert recall(cache, 2018) == {kept: (3.5, 0.9)}


def test_a_setting_already_in_the_cache_is_not_scored_again(tmp_path):
    _tables_on_disk(tmp_path)
    cache = tmp_path / "scores.jsonl"
    cached, new = Setting(prior=1), Setting(prior=2, places=3, rho=1)
    remember(cache, 2012, cached, (99.0, 99.0))

    found = score_in_parallel([cached, new], tmp_path, 2012, workers=2, cache=cache)

    assert found[0] == (99.0, 99.0)
    assert found[1][0] < 10
    assert recall(cache, 2012)[new] == found[1]


def test_each_setting_scored_is_reported_with_the_count_and_the_log_loss(tmp_path):
    _tables_on_disk(tmp_path)
    lines = []
    settings = [Setting(prior=1), Setting(prior=2)]

    found = score_in_parallel(
        settings, tmp_path, 2012, workers=2, cache=tmp_path / "s.jsonl", log=lines.append
    )

    assert len(lines) == 2
    assert all(line.startswith(("1/2", "2/2")) for line in lines)
    assert f"{found[0][0]:.4f}" in lines[0] + lines[1]


def test_each_process_of_a_pool_computes_on_one_thread():
    names = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS")

    with process_pool(2) as pool:
        found = list(pool.map(os.getenv, names))

    assert found == ["1"] * len(names)


def test_a_pool_never_forks_a_process_whose_threads_are_running(monkeypatch):
    options = {}
    monkeypatch.setattr(
        "cycling_ratings.tuning_plackett_luce.ProcessPoolExecutor",
        lambda workers, **given: options.update(given),
    )

    process_pool(2)

    assert options["mp_context"].get_start_method() == "spawn"


def test_the_setting_recorded_from_real_races_reads_some_places_and_has_deviations():
    assert SETTING.places is not None
    assert SETTING.rho > 0
    assert SETTING.half_life is not None
