from itertools import permutations

import numpy as np
import pytest

from cycling_ratings.simulate import draw_orders, place_frequencies

# One point, with enough draws that the Monte Carlo error stays near a tenth of it.
TOLERANCE = 0.01
DRAWS = 200_000
CHUNK = 20_000


def exact_places(weights):
    """Plackett-Luce probability of each rider (row) at each place (column)."""
    riders = len(weights)
    total = sum(weights)
    places = np.zeros((riders, riders))
    # reached[mask]: probability that the riders of mask fill the first places, in any order
    reached = [1.0] + [0.0] * ((1 << riders) - 1)
    for taken in range((1 << riders) - 1):
        left = total - sum(w for i, w in enumerate(weights) if taken >> i & 1)
        for rider, weight in enumerate(weights):
            if not taken >> rider & 1:
                probability = reached[taken] * weight / left
                places[rider, taken.bit_count()] += probability
                reached[taken | 1 << rider] += probability
    return places


def simulated_places(log_strengths, seed):
    rng = np.random.default_rng(seed)
    chunks = [
        place_frequencies(draw_orders(log_strengths, CHUNK, rng)) for _ in range(DRAWS // CHUNK)
    ]
    return np.mean(chunks, axis=0)


def test_exact_reference_agrees_with_every_possible_order():
    weights = [4.0, 2.0, 1.0, 0.5]
    expected = np.zeros((4, 4))
    for order in permutations(range(4)):
        probability, left = 1.0, sum(weights)
        for rider in order:
            probability *= weights[rider] / left
            left -= weights[rider]
        for place, rider in enumerate(order):
            expected[rider, place] += probability

    assert exact_places(weights) == pytest.approx(expected)


def test_simulated_places_match_the_exact_probabilities():
    log_strengths = np.linspace(2.0, -2.0, 14)

    simulated = simulated_places(log_strengths, seed=0)

    assert np.abs(simulated - exact_places(np.exp(log_strengths).tolist())).max() < TOLERANCE


def test_wins_in_a_full_field_follow_the_share_of_strength():
    log_strengths = np.concatenate([[4.0, 3.0], np.linspace(2.0, -2.0, 174)])
    weights = np.exp(log_strengths)

    wins = simulated_places(log_strengths, seed=0)[:, 0]

    assert np.abs(wins - weights / weights.sum()).max() < TOLERANCE


def test_each_draw_places_every_rider_once():
    orders = draw_orders([1.0, 0.0, -1.0], 50, np.random.default_rng(0))

    assert orders.shape == (50, 3)
    assert (np.sort(orders, axis=1) == [0, 1, 2]).all()


def test_place_frequencies_count_riders_by_row_and_places_by_column():
    orders = np.array([[2, 0, 1], [2, 1, 0], [0, 2, 1], [2, 0, 1]])

    assert place_frequencies(orders).tolist() == [
        [0.25, 0.5, 0.25],
        [0.0, 0.25, 0.75],
        [0.75, 0.25, 0.0],
    ]


def test_the_same_seed_draws_the_same_orders():
    first = draw_orders([1.0, 0.0, -1.0], 100, np.random.default_rng(7))
    second = draw_orders([1.0, 0.0, -1.0], 100, np.random.default_rng(7))

    assert (first == second).all()


def test_uncertain_strengths_are_drawn_anew_for_each_race():
    nodes, node_weights = np.polynomial.hermite_e.hermegauss(80)
    gap = 2.0 + np.hypot(2.0, 1.0) * nodes
    expected = (node_weights / node_weights.sum()) @ (1 / (1 + np.exp(-gap)))

    rng = np.random.default_rng(0)
    orders = draw_orders([2.0, 0.0], DRAWS, rng, sd=[2.0, 1.0])

    assert place_frequencies(orders)[0, 0] == pytest.approx(expected, abs=TOLERANCE)


@pytest.mark.parametrize(
    ("log_strengths", "sd"),
    [
        ([1.0, np.nan], None),
        ([[1.0, 0.0]], None),
        ([1.0, 0.0], [0.5, -0.5]),
        ([1.0, 0.0], [0.5, np.nan]),
        ([1.0, 0.0], [0.5]),
    ],
)
def test_strengths_that_cannot_be_raced_are_refused(log_strengths, sd):
    with pytest.raises(ValueError):
        draw_orders(log_strengths, 10, np.random.default_rng(0), sd=sd)
