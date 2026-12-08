from datetime import date

import numpy as np
import pytest

from cycling_ratings.forecasts import Finish
from cycling_ratings.ratings.points import PointsRanking, Uniform

START = date(2013, 6, 1)


def finish(*winners_first, ended=date(2013, 5, 1), tier="first", kind="stages"):
    ranking = tuple((rider, rank) for rank, rider in enumerate(winners_first, start=1))
    return Finish("finish", ended, tier, kind, None, ranking)


def points(*finishes, field):
    model = PointsRanking()
    for run in finishes:
        model.update(run)
    return model.points(field, START)


def test_the_first_ten_places_take_the_points_of_the_scale():
    riders = [f"r{number:02d}" for number in range(11)]

    found = points(finish(*riders), field=riders)

    assert found.tolist() == [100, 70, 50, 40, 32, 24, 18, 12, 8, 5, 0]


@pytest.mark.parametrize(
    ("tier", "kind", "expected"),
    [
        ("first", "one_day", 300),
        ("second", "stages", 50),
        ("second", "one_day", 150),
    ],
)
def test_one_day_races_weigh_more_and_the_second_tier_less(tier, kind, expected):
    assert points(finish("a", tier=tier, kind=kind), field=["a"]).tolist() == [expected]


def test_points_older_than_365_days_are_dropped():
    inside = finish("a", ended=date(2012, 6, 1))
    outside = finish("b", ended=date(2012, 5, 31))

    assert points(inside, outside, field=["a", "b"]).tolist() == [100, 0]


def test_strength_falls_with_the_rank_by_points_in_the_field():
    model = PointsRanking(theta=2.0)
    model.update(finish("c", "a"))

    found = model.log_strengths(["a", "b", "c", "d"], None, START)

    # c is first, a second, b and d share the ranks 3 and 4
    assert found == pytest.approx(-2.0 * np.log([2, 3.5, 1, 3.5]))


def test_a_copy_learns_on_its_own():
    model = PointsRanking()
    model.update(finish("a"))

    model.copy().update(finish("a"))

    assert model.points(["a"], START).tolist() == [100]


def test_the_uniform_floor_gives_every_rider_the_same_strength():
    model = Uniform()
    model.update(finish("a", "b"))

    assert model.copy().log_strengths(["a", "b", "c"], "flat", START).tolist() == [0, 0, 0]
