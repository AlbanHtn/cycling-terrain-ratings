import warnings

import numpy as np
import pytest
from test_eval_report import RIDERS as FIELD
from test_eval_report import make_tables

from cycling_ratings.eval_report import rankings_of, wanted_finishes
from cycling_ratings.ratings.elo import Setting
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    RIDERS,
    TERRAIN_SD,
    draw_peloton,
)
from cycling_ratings.tuning import (
    PELOTON_CHOICE_SEEDS,
    PELOTON_GRID,
    PELOTON_SETTING,
    REAL_AXES,
    TERRAIN_AXES,
    TERRAIN_GRID,
    TERRAIN_PELOTON_SETTING,
    baselines,
    choose_on_peloton,
    elo_ratings,
    lowest_recoveries,
    render,
    render_terrain,
    score_on_races,
    search,
    settings_of,
    widen,
)


def test_the_peloton_grid_has_every_product_of_the_one_written_down():
    products = {v0 * m for v0 in (0.25, 0.5, 1, 2, 4) for m in (1, 2, 4, 8, 16, 32, 64)}

    assert [setting.step for setting in PELOTON_GRID] == sorted(products)
    assert all(setting.places is setting.half_life is None for setting in PELOTON_GRID)


def test_the_seeds_that_choose_are_not_those_that_judge():
    assert list(PELOTON_CHOICE_SEEDS) == [100, 101, 102, 103, 104]
    assert not set(PELOTON_CHOICE_SEEDS) & set(RECOVERY_SEEDS)


def test_every_rider_of_a_peloton_gets_a_rating_on_every_class():
    peloton = draw_peloton(np.random.default_rng(0), terrain_sd=0.0)

    rated = elo_ratings(peloton, Setting(step=4))

    assert rated.height == RIDERS
    assert rated["flat"].equals(rated["cobbles"])


def test_the_choice_has_the_highest_of_the_lowest_and_the_first_of_a_tie():
    grid = [Setting(1), Setting(2), Setting(4), Setting(8)]
    scores = {1: [0.99, 0.5], 2: [0.9, 0.9], 4: [0.9, 0.95], 8: [0.8, 0.99]}

    assert choose_on_peloton(grid, lambda setting: scores[setting.step]) == (
        Setting(2),
        {setting: scores[setting.step] for setting in grid},
    )


def test_the_elo_recovers_the_strengths_of_the_pelotons_that_judge_it():
    assert min(lowest_recoveries(PELOTON_SETTING, RECOVERY_SEEDS)) >= RECOVERY_THRESHOLD


def test_the_grid_of_real_races_has_every_product_of_the_one_written_down():
    assert REAL_AXES == {
        "places": (3, 10, 20, None),
        "step": tuple(sorted({v0 * m for v0 in (0.25, 1, 4) for m in (2, 8, 32)})),
        "half_life": (180, 365, 730, None),
    }
    assert len(set(settings_of(REAL_AXES))) == 80


def test_a_best_setting_inside_the_lists_or_at_a_natural_end_widens_nothing():
    assert widen(REAL_AXES, Setting(step=8, places=None, half_life=None)) is None
    assert widen(REAL_AXES, Setting(step=8, places=20, half_life=365)) is None


def test_the_longest_half_life_is_doubled_although_no_half_life_follows_it():
    wider = widen(REAL_AXES, Setting(step=8, places=20, half_life=730))

    assert wider == REAL_AXES | {"half_life": (180, 365, 730, 1460, None)}
    assert widen(wider, Setting(step=8, places=20, half_life=730)) is None


def test_a_best_setting_at_the_end_of_a_list_adds_the_next_value():
    low = widen(REAL_AXES, Setting(step=0.5, places=3, half_life=180))
    high = widen(REAL_AXES, Setting(step=128, places=10, half_life=365))

    assert low == {
        "places": (1, 3, 10, 20, None),
        "step": (0.125, 0.5, 2, 8, 32, 128),
        "half_life": (90, 180, 365, 730, None),
    }
    assert high["step"] == (0.5, 2, 8, 32, 128, 512)
    assert widen(low, Setting(step=8, places=1, half_life=365)) is None


def test_the_search_goes_on_until_the_best_setting_is_inside():
    # the best of all has a step of 512, beyond the end of the first list
    def score(setting):
        return (abs(np.log2(setting.step) - 9), 1.0)

    best, scores = search(REAL_AXES, score)

    assert best.step == 512
    assert {setting.step for setting in scores} == {0.5, 2, 8, 32, 128, 512, 2048}


def test_a_setting_is_scored_on_the_later_stages_with_its_own_beta():
    tables = make_tables()
    fitting = wanted_finishes(tables, range(2012, 2013))
    rankings = rankings_of(tables, fitting)

    loss, beta = score_on_races(tables, Setting(step=4), fitting, rankings)
    reference, floor = baselines(tables, fitting, rankings)

    assert beta > 0
    assert loss < floor == pytest.approx(np.log(len(FIELD)))
    assert reference < floor


def test_the_report_gives_the_reference_and_the_floor_next_to_the_settings():
    best = Setting(step=8, places=None, half_life=365)
    scores = {best: (4.0, 1.2), Setting(step=32, places=10): (4.5, 0.7)}

    report = render(
        {best: [0.99]}, [0.99], [0.91, 0.89, 0.88], best, scores, reference=4.1, floor=5.0
    )

    assert "4.1000" in report and "5.0000" in report
    assert report.index("| every | 8 | 365 | 4.0000 |") < report.index("| 10 | 32 | none |")


def test_the_report_says_what_the_peloton_gives_with_the_setting_used_on_races():
    best = Setting(step=2, places=3, half_life=730)

    report = render({best: [0.99]}, [0.99], [0.91, 0.89, 0.88], best, {best: (4.0, 1.2)}, 4.1, 5.0)

    assert "0.9100, 0.8900, 0.8800" in report
    assert "2 of 3 under 0.9" in report


def test_the_terrain_peloton_grid_has_the_steps_of_the_global_one_for_each_rho():
    steps = [setting.step for setting in PELOTON_GRID]

    assert len(TERRAIN_GRID) == 44
    assert [(s.rho, s.step) for s in TERRAIN_GRID] == [
        (rho, step) for rho in (0, 0.25, 1, 4) for step in steps
    ]
    assert all(setting.places is setting.half_life is None for setting in TERRAIN_GRID)


def test_a_rider_of_a_terrain_peloton_gets_one_rating_per_class():
    peloton = draw_peloton(np.random.default_rng(0))

    rated = elo_ratings(peloton, Setting(step=4, rho=1))

    assert not rated["flat"].equals(rated["hilly"])


def test_deviations_by_class_recover_more_than_one_rating_for_all_classes():
    seeds = range(1)

    with_deviations = lowest_recoveries(Setting(step=1, rho=1), seeds, TERRAIN_SD)
    without = lowest_recoveries(Setting(step=1), seeds, TERRAIN_SD)

    assert with_deviations[0] > without[0]


def test_the_elo_by_terrain_recovers_the_strengths_of_the_pelotons_that_judge_it():
    found = lowest_recoveries(TERRAIN_PELOTON_SETTING, RECOVERY_SEEDS, TERRAIN_SD)

    assert min(found) >= RECOVERY_THRESHOLD


def test_the_largest_step_of_the_terrain_grid_runs_without_a_warning():
    largest = max(TERRAIN_GRID, key=lambda setting: (setting.rho, setting.step))

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        lowest_recoveries(largest, range(1), TERRAIN_SD)


def test_the_terrain_grid_has_500_settings_and_holds_the_global_search():
    assert TERRAIN_AXES == {
        "places": (1, 3, 10, 20, None),
        "step": (0.5, 2, 8, 32, 128),
        "half_life": (180, 365, 730, 1460, None),
        "rho": (0, 0.25, 1, 4),
    }
    settings = settings_of(TERRAIN_AXES)
    assert len(set(settings)) == 500
    assert sum(setting.rho == 0 for setting in settings) == 125


def test_a_best_rho_at_the_top_adds_the_next_and_nothing_lies_below_0():
    wider = widen(TERRAIN_AXES, Setting(step=8, places=10, half_life=365, rho=4))

    assert wider == TERRAIN_AXES | {"rho": (0, 0.25, 1, 4, 16)}
    assert widen(TERRAIN_AXES, Setting(step=8, places=1, half_life=None, rho=0)) is None


def test_between_exact_ties_the_smallest_rho_is_taken():
    axes = TERRAIN_AXES | {"rho": (4, 1, 0, 0.25)}

    best, _ = search(axes, lambda setting: (abs(np.log2(setting.step) - 3), 1.0))

    assert best.rho == 0


def test_the_terrain_report_compares_each_rho_with_the_baselines():
    best = Setting(step=2, places=3, half_life=730, rho=1)
    plain = Setting(step=2, places=3, half_life=730)
    scores = {plain: (4.2, 1.8), best: (4.0, 1.5), Setting(step=8, places=3, rho=1): (4.1, 1.0)}

    report = render_terrain(
        {Setting(step=0.5, rho=1): [0.95]},
        [0.95, 0.93],
        [0.91, 0.89],
        best,
        scores,
        reference=4.3,
        floor=5.0,
    )

    assert "4.3000" in report and "5.0000" in report
    assert "1 of 2 under 0.9" in report
    by_rho = report[report.index("## Best setting for each rho") : report.index("## The 20 best")]
    assert "| 0 | 3 | 2 | 730 | 4.2000 |" in by_rho
    assert "| 1 | 3 | 2 | 730 | 4.0000 |" in by_rho
    assert "4.1000" not in by_rho
