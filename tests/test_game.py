"""The scenarios of the game: who wins them, whose gaps they borrow and what they may read."""

import numpy as np
import pytest

from cycling_ratings.frozen import NUMBERS
from cycling_ratings.game import scenario_orders

TOP10_MULTIPLE = NUMBERS["plackett_luce"][1]
P_WIN = np.array([0.6, 0.3, 0.1])


def test_a_rider_wins_as_often_as_the_chance_shown():
    orders = scenario_orders(P_WIN, 20_000, np.random.default_rng(0))

    assert np.abs(np.bincount(orders[:, 0]) / 20_000 - P_WIN).max() < 0.01


def test_the_places_behind_the_winner_follow_the_scale_of_the_top_10():
    orders = scenario_orders(P_WIN, 40_000, np.random.default_rng(0))
    behind_the_first = orders[orders[:, 0] == 0]
    second, third = P_WIN[1:] ** TOP10_MULTIPLE

    share = (behind_the_first[:, 1] == 1).mean()

    assert share == pytest.approx(second / (second + third), abs=0.01)


@pytest.mark.parametrize("p_win", [[0.5, 0.0], [0.5, float("nan")]])
def test_a_rider_without_a_chance_is_refused(p_win):
    with pytest.raises(ValueError):
        scenario_orders(p_win, 1, np.random.default_rng(0))
