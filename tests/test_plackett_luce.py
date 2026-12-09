from datetime import date, timedelta
from functools import partial

import numpy as np
import pytest
from test_eval_report import make_tables

from cycling_ratings.eval_report import check_replay
from cycling_ratings.forecasts import Finish
from cycling_ratings.ratings.plackett_luce import PlackettLuce, Setting, posterior
from cycling_ratings.terrain import CLASSES

DAY = date(2012, 3, 1)


def finish(*riders, ended=DAY, ranks=None, terrain=None):
    ranks = ranks or range(1, len(riders) + 1)
    return Finish(
        finish_id="f",
        ended=ended,
        tier="first",
        kind="one_day",
        terrain=terrain,
        ranking=tuple(zip(riders, ranks, strict=True)),
    )


def ratings(model, riders, on=DAY, terrain=None):
    return model.log_strengths(list(riders), terrain, on).tolist()


def after(setting, *finishes):
    model = PlackettLuce(setting)
    for one in finishes:
        model.update(one)
    return model


def log_posterior(strengths, mu, variance, ranks, places):
    """The objective written out rider by rider, apart from the code under test."""
    total = -np.sum((strengths - mu) ** 2 / (2 * variance))
    for rider, rank in enumerate(ranks):
        if places is None or rank <= places:
            behind = [other for other, theirs in enumerate(ranks) if theirs >= rank]
            total += strengths[rider] - np.log(np.sum(np.exp(strengths[behind])))
    return total


def numerical_derivatives(function, at, step=1e-5):
    size = len(at)
    gradient, hessian = np.zeros(size), np.zeros((size, size))
    unit = np.eye(size) * step
    for i in range(size):
        gradient[i] = (function(at + unit[i]) - function(at - unit[i])) / (2 * step)
        for j in range(size):
            hessian[i, j] = (
                function(at + unit[i] + unit[j])
                - function(at + unit[i] - unit[j])
                - function(at - unit[i] + unit[j])
                + function(at - unit[i] - unit[j])
            ) / (4 * step**2)
    return gradient, hessian


MU = np.array([0.3, -0.1, 0.2, 0.0, -0.4])
VARIANCE = np.array([1.0, 2.0, 1.5, 1.0, 0.5])
RANKS = np.array([1, 2, 2, 4, 5])


@pytest.mark.parametrize("places", [None, 1, 2, 3])
def test_the_strengths_are_the_mode_of_the_posterior(places):
    mode, _ = posterior(MU, VARIANCE, RANKS, places)

    gradient, _ = numerical_derivatives(
        lambda s: log_posterior(s, MU, VARIANCE, RANKS, places), mode
    )
    assert np.abs(gradient).max() < 1e-6


def test_the_variances_are_the_diagonal_of_minus_the_inverse_second_derivative():
    mode, variances = posterior(MU, VARIANCE, RANKS, None)

    _, hessian = numerical_derivatives(
        lambda s: log_posterior(s, MU, VARIANCE, RANKS, None), mode, step=1e-4
    )

    assert variances == pytest.approx(np.diag(np.linalg.inv(-hessian)), rel=1e-4)


def test_two_riders_with_nothing_else_known_sit_at_the_root_of_a_hand_equation():
    for variance in (0.25, 1.0, 4.0):
        mode, _ = posterior(np.zeros(2), np.full(2, variance), np.array([1, 2]), None)

        x = mode[0]
        assert mode[1] == pytest.approx(-x)
        assert x * (1 + np.exp(2 * x)) == pytest.approx(variance)
    assert x > 0


def test_riders_who_tie_get_the_same_strength_whatever_their_order():
    mu, variance = np.array([0.3, 0.1, 0.1, -0.2]), np.array([1.0, 1.0, 1.0, 1.0])
    ranks = np.array([1, 2, 2, 4])
    mode, _ = posterior(mu, variance, ranks, 3)
    swapped, _ = posterior(mu[[0, 2, 1, 3]], variance[[0, 2, 1, 3]], ranks, 3)

    assert mode[1] == pytest.approx(mode[2])
    assert swapped == pytest.approx(mode[[0, 2, 1, 3]], abs=1e-12)


def test_riders_behind_the_places_read_are_not_set_against_each_other():
    model = after(Setting(prior=1, places=1), finish("a", "b", "c", "d"))

    winner, *others = ratings(model, "abcd")
    assert winner > 0
    assert others[0] < 0
    assert others == pytest.approx([others[0]] * 3)


def test_a_rider_who_wins_gains_and_one_who_loses_falls():
    model = after(Setting(prior=1), finish("a", "b", "c"))

    first, second, third = ratings(model, "abc")
    assert first > second > third
    assert first > 0 > third


def test_a_rider_who_is_better_known_moves_less():
    old = [finish("a", "b"), finish("b", "a")]
    model = after(Setting(prior=1), *old, *old)
    before = ratings(model, "a")[0]

    model.update(finish("a", "n"))

    new = after(Setting(prior=1), finish("a", "n"))
    assert ratings(model, "a")[0] - before < ratings(new, "a")[0]


def test_the_variance_of_a_rider_shrinks_with_what_a_finish_says():
    model = after(Setting(prior=2), finish("a", "b", "c"))

    rating, variance = model._riders["a"][:2]
    assert 0 < variance < 2
    assert rating > 0


def test_with_a_rho_of_zero_the_deviations_stay_at_zero():
    model = after(
        Setting(prior=1, rho=0),
        finish("a", "b", "c", terrain="flat"),
        finish("c", "a", "b", terrain="mountain"),
    )

    for terrain in (*CLASSES, None):
        assert ratings(model, "abc", terrain=terrain) == ratings(model, "abc")


def test_a_class_takes_its_share_of_a_win_in_proportion_to_the_variances():
    model = after(Setting(prior=1, rho=3), finish("a", "b", terrain="flat"))

    overall = ratings(model, "ab")
    flat = ratings(model, "ab", terrain="flat")
    deviation = [flat[0] - overall[0], flat[1] - overall[1]]
    assert deviation[0] == pytest.approx(3 * overall[0])
    assert deviation[1] == pytest.approx(3 * overall[1])
    assert ratings(model, "ab", terrain="hilly") == pytest.approx(overall)


def test_a_finish_without_a_class_leaves_the_deviations_alone():
    model = after(Setting(prior=1, rho=1), finish("a", "b"))

    assert ratings(model, "ab", terrain="flat") == pytest.approx(ratings(model, "ab"))
    assert model._riders["a"][3 : 3 + len(CLASSES)] == (0.0,) * len(CLASSES)


def test_the_variances_of_a_class_follow_the_conditioning_of_the_two_parts():
    setting = Setting(prior=1, rho=3)
    model = after(setting, finish("a", "b", "c", terrain="flat"))

    prior, deviation_prior = 1.0, 3.0
    total = prior + deviation_prior
    _, w = posterior(np.zeros(3), np.full(3, total), np.array([1, 2, 3]), None)
    spread = prior * deviation_prior / total
    state = model._riders["a"]
    assert state[1] == pytest.approx(spread + (prior / total) ** 2 * w[0])
    flat = CLASSES.index("flat")
    assert state[3 + len(CLASSES) + flat] == pytest.approx(
        spread + (deviation_prior / total) ** 2 * w[0]
    )


def test_a_rating_halves_in_a_half_life_and_the_variance_grows_back_to_its_prior():
    model = after(Setting(prior=1, half_life=365), finish("a", "b"))
    start = ratings(model, "ab")
    later = DAY + timedelta(days=365)

    assert ratings(model, "ab", on=later) == pytest.approx([value / 2 for value in start])
    far = DAY + timedelta(days=365 * 40)
    assert ratings(model, "ab", on=far) == pytest.approx([0, 0], abs=1e-9)
    assert model._at(["a"], far.toordinal())[0, 1] == pytest.approx(1.0)


def test_without_a_half_life_nothing_decays():
    model = after(Setting(prior=1), finish("a", "b"))

    assert ratings(model, "ab", on=DAY + timedelta(days=4000)) == ratings(model, "ab")


def test_a_new_rider_is_at_zero_and_a_finish_of_one_rider_is_not_read():
    model = after(Setting(prior=1), finish("a"))

    assert ratings(model, ["a", "new"]) == [0.0, 0.0]


def test_a_copy_learns_apart_from_the_model_it_comes_from():
    model = after(Setting(prior=1), finish("a", "b"))
    kept = ratings(model, "ab")

    copy = model.copy()
    copy.update(finish("b", "a"))

    assert ratings(model, "ab") == kept
    assert ratings(copy, "ab") != kept


def test_a_field_of_150_riders_reading_every_place_is_updated():
    riders = [f"r{number:03d}" for number in range(150)]

    model = after(Setting(prior=1, rho=1), finish(*riders, terrain="flat"))

    strengths = np.array(ratings(model, riders, terrain="flat"))
    assert np.all(np.diff(strengths) < 0)


def test_every_forecast_of_the_replay_is_the_same_to_the_last_bit():
    models = {
        "global": partial(PlackettLuce, Setting(prior=1, places=3, half_life=365)),
        "terrain": partial(PlackettLuce, Setting(prior=1, places=10, half_life=730, rho=1)),
    }

    check_replay(make_tables(), models, ["2012-race-1-02", "2012-race-3-03"])
