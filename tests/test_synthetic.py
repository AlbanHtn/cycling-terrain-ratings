import numpy as np
import polars as pl
import pytest

from cycling_ratings.synthetic import (
    FIELD,
    FINISHES_PER_CLASS,
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    RIDERS,
    draw_peloton,
    recovery,
)
from cycling_ratings.terrain import CLASSES


@pytest.fixture(scope="module")
def pelotons():
    return [draw_peloton(np.random.default_rng(seed)) for seed in RECOVERY_SEEDS]


def mean_places(peloton):
    """A rating per class with no model in it: the mean place, the better the higher."""
    return (
        peloton.results.join(peloton.finishes, on="finish_id")
        .group_by("rider_id", "terrain")
        .agg(rating=-pl.col("rank").mean())
        .pivot(on="terrain", index="rider_id", values="rating")
    )


def test_every_finish_ranks_its_whole_field_from_the_winner(pelotons):
    finishes = pelotons[0].results.group_by("finish_id").agg("rank", "rider_id")

    assert finishes.height == sum(FINISHES_PER_CLASS.values())
    for ranks, riders in finishes.select("rank", "rider_id").iter_rows():
        assert ranks == list(range(1, FIELD + 1))
        assert len(set(riders)) == FIELD


def test_each_class_has_its_number_of_finishes(pelotons):
    counts = dict(pelotons[0].finishes.group_by("terrain").len().iter_rows())

    assert counts == FINISHES_PER_CLASS
    assert set(counts) == set(CLASSES)


def test_the_same_seed_draws_the_same_peloton():
    first = draw_peloton(np.random.default_rng(3))
    second = draw_peloton(np.random.default_rng(3))

    assert first.strengths.equals(second.strengths)
    assert first.finishes.equals(second.finishes)
    assert first.results.equals(second.results)


def test_results_carry_enough_signal_to_recover_every_class(pelotons):
    for peloton in pelotons:
        scores = recovery(peloton, mean_places(peloton))

        assert set(scores) == set(CLASSES)
        assert min(scores.values()) >= RECOVERY_THRESHOLD


def test_overall_strength_alone_recovers_no_class(pelotons):
    for peloton in pelotons:
        overall_only = peloton.strengths.select(
            "rider_id", *[pl.col("overall").alias(terrain) for terrain in CLASSES]
        )

        assert max(recovery(peloton, overall_only).values()) < RECOVERY_THRESHOLD


def test_without_terrain_spread_every_class_has_the_overall_strength():
    strengths = draw_peloton(np.random.default_rng(0), terrain_sd=0.0).strengths

    assert strengths.height == RIDERS
    for terrain in CLASSES:
        assert strengths[terrain].equals(strengths["overall"])


def test_recovery_compares_each_rider_with_their_own_strength(pelotons):
    peloton = pelotons[0]
    truth = peloton.strengths.drop("overall").reverse()

    assert recovery(peloton, truth) == pytest.approx(dict.fromkeys(CLASSES, 1.0))


@pytest.mark.parametrize(
    "spoil",
    [
        lambda ratings: ratings.head(RIDERS - 1),
        lambda ratings: ratings.with_columns(flat=pl.lit(None, pl.Float64)),
        lambda ratings: ratings.with_columns(flat=pl.lit(float("nan"))),
    ],
)
def test_recovery_refuses_a_rider_without_a_rating(pelotons, spoil):
    peloton = pelotons[0]

    with pytest.raises(ValueError):
        recovery(peloton, spoil(peloton.strengths.drop("overall")))
