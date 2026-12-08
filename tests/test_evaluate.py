from datetime import date

import numpy as np
import pytest

from cycling_ratings.evaluate import (
    average_ranks,
    bootstrap_difference,
    calibration_slope,
    calibration_slope_interval,
    fit_scale,
    fit_top10_scale,
    score,
    top10_probabilities,
    winner_probabilities,
)
from cycling_ratings.forecasts import Forecast, Target

RIDERS = tuple(f"r{number:02d}" for number in range(30))


def forecast(log_strengths, field=RIDERS, finish_id="race"):
    target = Target(finish_id, "race", 2012, "conditional", "flat", date(2012, 5, 1), field)
    return Forecast(target, np.asarray(log_strengths, dtype=float))


def ranking(*winners_first):
    return tuple((rider, rank) for rank, rider in enumerate(winners_first, start=1))


def test_winner_probabilities_are_proportional_to_the_strengths():
    assert winner_probabilities(np.log([1.0, 3.0])) == pytest.approx([0.25, 0.75])


def test_equal_strengths_give_the_exact_share_of_the_top_10():
    assert top10_probabilities(np.zeros(40), "race") == pytest.approx(np.full(40, 0.25))
    assert top10_probabilities(np.zeros(4), "race") == pytest.approx(np.ones(4))


def test_the_top_10_is_drawn_the_same_way_for_a_finish_every_time():
    strengths = np.linspace(0, 2, 30)

    first = top10_probabilities(strengths, "race")

    assert np.array_equal(first, top10_probabilities(strengths, "race"))
    assert not np.array_equal(first, top10_probabilities(strengths, "other race"))
    assert first.sum() == pytest.approx(10)
    assert first[-1] > first[0]


def test_tied_values_share_their_mean_rank():
    assert average_ranks(np.array([3.0, 9.0, 3.0, 1.0])).tolist() == [2.5, 4.0, 2.5, 1.0]


def test_a_finish_forecast_in_the_order_it_ended():
    found = score(forecast(-np.arange(30)), ranking(*RIDERS))

    assert found.left_out is None
    assert found.log_loss == pytest.approx(-np.log(winner_probabilities(-np.arange(30))[0]))
    assert found.spearman == pytest.approx(1.0)
    assert found.outcomes.tolist() == [1] * 10 + [0] * 20
    assert found.brier == pytest.approx(np.mean((found.top10 - found.outcomes) ** 2))


def test_a_finish_forecast_with_equal_strengths_has_no_rank_correlation():
    found = score(forecast(np.zeros(30)), ranking(*RIDERS))

    assert found.log_loss == pytest.approx(np.log(30))
    assert found.brier == pytest.approx(10 / 30 * 20 / 30)
    assert found.spearman is None


def test_a_rider_of_the_field_who_is_not_classified_is_outside_the_top_10():
    found = score(forecast(np.zeros(3), field=("a", "b", "c")), ranking("b", "z", "a"))

    assert found.outcomes.tolist() == [1, 1, 0]


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (ranking("z", "a"), "winner outside the field"),
        ((("a", 1), ("b", 1)), "two winners"),
    ],
)
def test_finishes_that_cannot_be_scored_say_why(result, reason):
    found = score(forecast(np.zeros(2), field=("a", "b")), result)

    assert found.left_out == reason


def test_the_scale_that_produced_the_winners_is_found_again():
    rng = np.random.default_rng(0)
    scores = [rng.normal(size=20) for _ in range(4000)]
    winners = [rng.choice(20, p=winner_probabilities(1.7 * values)) for values in scores]

    assert fit_scale(scores, winners) == pytest.approx(1.7, abs=0.1)


def test_calibration_slope_is_one_for_true_probabilities_and_below_when_too_sharp():
    rng = np.random.default_rng(0)
    true = rng.uniform(0.02, 0.9, 50_000)
    outcomes = (rng.random(true.size) < true).astype(int)
    sharper = 1 / (1 + np.exp(-2 * np.log(true / (1 - true))))

    assert calibration_slope(true, outcomes) == pytest.approx(1.0, abs=0.03)
    assert calibration_slope(sharper, outcomes) == pytest.approx(0.5, abs=0.02)


def test_calibration_slope_takes_probabilities_of_0_and_1():
    probabilities = np.array([0.0, 0.0, 0.3, 0.7, 1.0, 1.0])

    assert np.isfinite(calibration_slope(probabilities, np.array([0, 1, 0, 1, 0, 1])))


def test_the_interval_of_a_difference_resamples_whole_editions():
    editions = ["a"] * 50 + ["b"] * 50
    differences = [1.0] * 50 + [-1.0] * 50

    mean, low, high = bootstrap_difference(differences, editions)

    assert mean == 0.0
    assert (low, high) == (-1.0, 1.0)


def test_the_top_10_can_be_given_strengths_of_its_own():
    strengths = -np.arange(30.0)

    plain = score(forecast(strengths), ranking(*RIDERS))
    flat = score(forecast(strengths), ranking(*RIDERS), top10_strengths=np.zeros(30))

    assert flat.log_loss == plain.log_loss
    assert flat.top10 == pytest.approx(np.full(30, 10 / 30))
    assert flat.spearman == plain.spearman


def test_the_scale_that_produced_the_top_10_is_found_again():
    rng = np.random.default_rng(0)
    scores = [rng.normal(size=30) for _ in range(600)]
    outcomes = []
    for values in scores:
        order = np.argsort(-(0.8 * values + rng.gumbel(size=30)))
        outcomes.append(np.isin(np.arange(30), order[:10]).astype(int))
    finish_ids = [f"finish-{number}" for number in range(600)]

    assert fit_top10_scale(scores, outcomes, finish_ids) == pytest.approx(0.8, abs=0.1)


def test_a_best_scale_at_the_edge_of_the_search_is_refused():
    scores = [np.arange(30.0)] * 20
    outcomes = [(np.arange(30) >= 20).astype(int)] * 20

    with pytest.raises(RuntimeError):
        fit_top10_scale(scores, outcomes, [f"finish-{number}" for number in range(20)])


def test_the_scale_is_found_when_newton_alone_would_go_back_and_forth():
    # one rider far above 99 others wins one finish in two: the scale is log(99) / 40
    scores = [np.array([40.0] + [0.0] * 99)] * 2

    scale = fit_scale(scores, [0, 1])

    assert scale == pytest.approx(np.log(99) / 40)


def calibration_data(slopes, riders=400, seed=0):
    """One edition per slope, whose outcomes follow the logit of the probabilities by that much."""
    rng = np.random.default_rng(seed)
    probabilities, outcomes, editions = [], [], []
    for number, slope in enumerate(slopes):
        said = rng.uniform(0.05, 0.95, riders)
        true = 1 / (1 + np.exp(-slope * np.log(said / (1 - said))))
        probabilities.append(said)
        outcomes.append((rng.random(riders) < true).astype(int))
        editions += [f"edition-{number}"] * riders
    return np.concatenate(probabilities), np.concatenate(outcomes), np.array(editions)


def test_the_interval_of_a_slope_resamples_whole_editions():
    probabilities, outcomes, editions = calibration_data([1.0])

    low, high = calibration_slope_interval(probabilities, outcomes, editions)

    # one edition drawn each time: every resample is the data
    assert low == high == pytest.approx(calibration_slope(probabilities, outcomes))


def test_editions_that_disagree_widen_the_interval_of_a_slope():
    data = calibration_data([1.0] * 6)

    alike = calibration_slope_interval(*data)
    unlike = calibration_slope_interval(*calibration_data([0.4, 1.6] * 3))

    assert alike[0] < calibration_slope(*data[:2]) < alike[1]
    assert unlike[1] - unlike[0] > 2 * (alike[1] - alike[0])


def test_a_slope_has_no_interval_when_a_resample_has_no_finite_slope():
    probabilities, outcomes, editions = calibration_data([1.0, 1.0], riders=50)
    # in the second edition, exactly the riders above one half make it
    second = editions == "edition-1"
    outcomes = np.where(second, probabilities > 0.5, outcomes).astype(int)

    assert calibration_slope_interval(probabilities, outcomes, editions) is None
