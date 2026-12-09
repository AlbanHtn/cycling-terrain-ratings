import numpy as np

from cycling_ratings.ratings.plackett_luce import Setting
from cycling_ratings.synthetic import RECOVERY_SEEDS, RIDERS, draw_peloton
from cycling_ratings.terrain import CLASSES
from cycling_ratings.tuning import PELOTON_CHOICE_SEEDS
from cycling_ratings.tuning_plackett_luce import (
    PELOTON_GRID,
    PELOTON_SETTING,
    choose,
    peloton_ratings,
    render,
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
