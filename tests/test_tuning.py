import numpy as np

from cycling_ratings.ratings.elo import Setting
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    RIDERS,
    draw_peloton,
)
from cycling_ratings.tuning import (
    PELOTON_CHOICE_SEEDS,
    PELOTON_GRID,
    PELOTON_SETTING,
    choose_on_peloton,
    elo_ratings,
    lowest_recoveries,
)


def test_the_peloton_grid_is_the_one_that_was_written_down():
    assert len(PELOTON_GRID) == 35
    assert {setting.v0 for setting in PELOTON_GRID} == {0.25, 0.5, 1, 2, 4}
    assert {setting.m for setting in PELOTON_GRID} == {1, 2, 4, 8, 16, 32, 64}
    assert all(setting.places is setting.half_life is None for setting in PELOTON_GRID)


def test_the_seeds_that_choose_are_not_those_that_judge():
    assert list(PELOTON_CHOICE_SEEDS) == [100, 101, 102, 103, 104]
    assert not set(PELOTON_CHOICE_SEEDS) & set(RECOVERY_SEEDS)


def test_every_rider_of_a_peloton_gets_a_rating_on_every_class():
    peloton = draw_peloton(np.random.default_rng(0), terrain_sd=0.0)

    rated = elo_ratings(peloton, Setting(v0=1, m=4))

    assert rated.height == RIDERS
    assert rated["flat"].equals(rated["cobbles"])


def test_the_choice_has_the_highest_of_the_lowest_and_the_first_of_a_tie():
    grid = [Setting(1, 1), Setting(1, 2), Setting(1, 4), Setting(1, 8)]
    scores = {1: [0.99, 0.5], 2: [0.9, 0.9], 4: [0.9, 0.95], 8: [0.8, 0.99]}

    assert choose_on_peloton(grid, lambda setting: scores[setting.m]) == (
        Setting(1, 2),
        {setting: scores[setting.m] for setting in grid},
    )


def test_the_elo_recovers_the_strengths_of_the_pelotons_that_judge_it():
    assert min(lowest_recoveries(PELOTON_SETTING, RECOVERY_SEEDS)) >= RECOVERY_THRESHOLD
