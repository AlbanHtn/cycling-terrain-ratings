from datetime import date, timedelta

import pytest

from cycling_ratings.forecasts import Finish
from cycling_ratings.ratings.elo import Elo, Setting

DAY = date(2012, 3, 1)


def finish(*riders, ended=DAY, ranks=None):
    ranks = ranks or range(1, len(riders) + 1)
    return Finish(
        finish_id="f",
        ended=ended,
        tier="first",
        kind="one_day",
        terrain=None,
        ranking=tuple(zip(riders, ranks, strict=True)),
    )


def ratings(model, riders, on=DAY):
    return model.log_strengths(list(riders), None, on).tolist()


def after(setting, *finishes):
    model = Elo(setting)
    for one in finishes:
        model.update(one)
    return model


def test_a_duel_between_two_new_riders():
    model = after(Setting(v0=1, m=1), finish("a", "b"))

    # g = 0.5, h = 0.25, the variance falls to 0.8
    assert ratings(model, "ab") == pytest.approx([0.4, -0.4])


def test_a_finish_counts_for_m_duels_whatever_the_field():
    model = after(Setting(v0=1, m=2), finish("a", "b", "c"))

    assert ratings(model, "abc") == pytest.approx([2 / 3, 0, -2 / 3])


def test_riders_behind_the_places_read_are_not_set_against_each_other():
    model = after(Setting(v0=1, m=3, places=1), finish("a", "b", "c", "d"))

    winner, *others = ratings(model, "abcd")
    assert winner > 0
    assert others[0] < 0
    assert others == pytest.approx([others[0]] * 3)


def test_riders_who_tie_get_the_same_rating():
    model = after(Setting(v0=1, m=2), finish("a", "b", "c", ranks=(1, 2, 2)))

    assert ratings(model, "b") == pytest.approx(ratings(model, "c"))


def test_a_rider_who_is_better_known_moves_less():
    old = [finish("a", "b"), finish("b", "a")]
    model = after(Setting(v0=1, m=4), *old, *old)
    before = ratings(model, "a")[0]

    model.update(finish("a", "n"))

    # the same duel for both: only their variances differ
    assert 0 < ratings(model, "a")[0] - before < -ratings(model, "n")[0]


def test_a_rating_halves_after_its_half_life_without_a_finish():
    model = after(Setting(v0=1, m=1, half_life=100), finish("a", "b"))

    assert ratings(model, "ab", DAY + timedelta(days=100)) == pytest.approx([0.2, -0.2])


def test_without_a_half_life_a_rating_is_kept():
    model = after(Setting(v0=1, m=1), finish("a", "b"))

    assert ratings(model, "ab", DAY + timedelta(days=1000)) == pytest.approx([0.4, -0.4])


def test_an_idle_rider_moves_like_a_new_one_again():
    setting = Setting(v0=1, m=4, half_life=10)
    model = after(setting, finish("a", "b"), finish("b", "a"), finish("a", "b"))

    model.update(finish("a", "b", ended=DAY + timedelta(days=10_000)))

    assert ratings(model, "ab", DAY + timedelta(days=10_000)) == pytest.approx(
        ratings(after(setting, finish("a", "b")), "ab")
    )


def test_a_date_before_the_last_finish_ages_nothing():
    # the stages of a race are all dated at its end, after the start of the race
    model = after(Setting(v0=1, m=1, half_life=10), finish("a", "b"))

    assert ratings(model, "ab", DAY - timedelta(days=5)) == pytest.approx([0.4, -0.4])


def test_a_copy_learns_apart():
    model = after(Setting(v0=1, m=1), finish("a", "b"))

    model.copy().update(finish("b", "a"))

    assert ratings(model, "ab") == pytest.approx([0.4, -0.4])
