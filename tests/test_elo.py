from datetime import date, timedelta

import numpy as np
import pytest

from cycling_ratings.forecasts import Finish
from cycling_ratings.ratings.elo import Elo, Setting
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
    model = Elo(setting)
    for one in finishes:
        model.update(one)
    return model


def test_a_duel_between_two_new_riders():
    model = after(Setting(step=1), finish("a", "b"))

    # g = 0.5, h = 0.25, the variance falls to 0.8
    assert ratings(model, "ab") == pytest.approx([0.4, -0.4])


def test_the_step_of_a_rider_does_not_grow_with_the_field():
    model = after(Setting(step=2), finish("a", "b", "c"))

    assert ratings(model, "abc") == pytest.approx([2 / 3, 0, -2 / 3])


def test_riders_behind_the_places_read_are_not_set_against_each_other():
    model = after(Setting(step=3, places=1), finish("a", "b", "c", "d"))

    winner, *others = ratings(model, "abcd")
    assert winner > 0
    assert others[0] < 0
    assert others == pytest.approx([others[0]] * 3)


def test_riders_who_tie_get_the_same_rating():
    model = after(Setting(step=2), finish("a", "b", "c", ranks=(1, 2, 2)))

    assert ratings(model, "b") == pytest.approx(ratings(model, "c"))


def test_a_rider_who_is_better_known_moves_less():
    old = [finish("a", "b"), finish("b", "a")]
    model = after(Setting(step=4), *old, *old)
    before = ratings(model, "a")[0]

    model.update(finish("a", "n"))

    # the same duel for both: only their variances differ
    assert 0 < ratings(model, "a")[0] - before < -ratings(model, "n")[0]


def test_a_rating_halves_after_its_half_life_without_a_finish():
    model = after(Setting(step=1, half_life=100), finish("a", "b"))

    assert ratings(model, "ab", DAY + timedelta(days=100)) == pytest.approx([0.2, -0.2])


def test_without_a_half_life_a_rating_is_kept():
    model = after(Setting(step=1), finish("a", "b"))

    assert ratings(model, "ab", DAY + timedelta(days=1000)) == pytest.approx([0.4, -0.4])


def test_an_idle_rider_moves_like_a_new_one_again():
    setting = Setting(step=4, half_life=10)
    model = after(setting, finish("a", "b"), finish("b", "a"), finish("a", "b"))

    model.update(finish("a", "b", ended=DAY + timedelta(days=10_000)))

    assert ratings(model, "ab", DAY + timedelta(days=10_000)) == pytest.approx(
        ratings(after(setting, finish("a", "b")), "ab")
    )


def test_a_date_before_the_last_finish_ages_nothing():
    # the stages of a race are all dated at its end, after the start of the race
    model = after(Setting(step=1, half_life=10), finish("a", "b"))

    assert ratings(model, "ab", DAY - timedelta(days=5)) == pytest.approx([0.4, -0.4])


def test_a_copy_learns_apart():
    model = after(Setting(step=1), finish("a", "b"))

    model.copy().update(finish("b", "a"))

    assert ratings(model, "ab") == pytest.approx([0.4, -0.4])


def test_a_duel_on_a_class_moves_the_rating_and_the_deviation_of_that_class():
    model = after(Setting(step=1, rho=1), finish("a", "b", terrain="flat"))

    # V = 2, h = 0.25: each of the two parts takes 1 / 1.5 of g = 0.5
    assert ratings(model, "ab", terrain="flat") == pytest.approx([2 / 3, -2 / 3])
    assert ratings(model, "ab", terrain="itt") == pytest.approx([1 / 3, -1 / 3])
    assert ratings(model, "ab") == pytest.approx([1 / 3, -1 / 3])


def test_a_duel_on_a_class_says_less_about_the_step_of_the_rating():
    model = after(Setting(step=1, rho=1), finish("a", "b", terrain="flat"))

    model.update(finish("a", "b"))

    # the step is 1 x 1.25 / 1.5 after the first duel
    step, expected = 1.25 / 1.5, 1 / (1 + np.exp(-2 / 3))
    moved = step / (1 + step * expected * (1 - expected)) * (1 - expected)
    assert ratings(model, "a") == pytest.approx([1 / 3 + moved])


def test_a_finish_without_a_class_leaves_the_deviations_alone():
    model = after(Setting(step=1, rho=4), finish("a", "b"))

    assert ratings(model, "ab") == pytest.approx([0.4, -0.4])
    for terrain in CLASSES:
        assert ratings(model, "ab", terrain=terrain) == ratings(model, "ab")


def test_with_rho_at_0_the_classes_change_nothing_to_the_last_bit():
    rng = np.random.default_rng(0)
    riders = [f"r{number}" for number in range(12)]
    orders = [rng.permutation(riders)[:8] for _ in range(60)]
    classes = [None if number % 7 == 0 else CLASSES[number % 5] for number in range(60)]
    setting = Setting(step=8, places=3, half_life=30)
    days = [DAY + timedelta(days=3 * number) for number in range(60)]

    classed = after(
        setting,
        *(finish(*o, ended=d, terrain=c) for o, d, c in zip(orders, days, classes, strict=True)),
    )
    plain = after(setting, *(finish(*o, ended=d) for o, d in zip(orders, days, strict=True)))

    for terrain in (None, *CLASSES):
        assert ratings(classed, riders, days[-1], terrain) == ratings(plain, riders, days[-1])


def test_a_deviation_ages_from_the_last_finish_whatever_its_class():
    setting = Setting(step=1, half_life=100, rho=1)
    model = after(setting, finish("a", "b", terrain="flat"))
    later = DAY + timedelta(days=100)

    assert ratings(model, "a", later, "flat") == pytest.approx([1 / 3])

    model.update(finish("a", "b", ended=later))
    deviation = ratings(model, "a", later, "flat")[0] - ratings(model, "a", later)[0]
    assert deviation == pytest.approx(1 / 6)


def test_an_idle_rider_moves_like_a_new_one_on_a_class_too():
    setting = Setting(step=4, half_life=10, rho=0.25)
    model = after(setting, finish("a", "b", terrain="flat"), finish("b", "a", terrain="flat"))
    much_later = DAY + timedelta(days=10_000)

    model.update(finish("a", "b", ended=much_later, terrain="flat"))

    assert ratings(model, "ab", much_later, "flat") == pytest.approx(
        ratings(after(setting, finish("a", "b", terrain="flat")), "ab", terrain="flat")
    )
