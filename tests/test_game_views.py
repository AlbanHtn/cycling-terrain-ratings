"""What the views of the final have in common, and what each of the two new ones shows."""

from itertools import product
from pathlib import Path

import pytest
from node import answer

from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game

DATA = Path(__file__).resolve().parents[1] / "app/data"
VIEWS = ("television", "helicopter")
# a phone, the same one with the bars of its browser, a screen
LARGE = ((343, 375), (358, 228), (712, 464))
SMALL = ((166, 90), (238, 226))


@pytest.fixture(scope="module", params=SHOWCASE)
def said(request):
    return game(*load(DATA), request.param, seed=1)


def drawn(view, said, moments, size, small=False):
    """The pictures of several moments: (scenario, rider chosen, share ridden, share crossed)."""
    calls = [
        ["drawn", view, said, n, chosen, 5, u, roll, size, small] for n, chosen, u, roll in moments
    ]
    return answer("motion.mjs", calls)


def finishers(said, places, u=(0, 0.5, 1)):
    """Moments of ten scenarios, the rider who finishes at each of these places being chosen."""
    return [
        (n, said["scenarios"][n]["order"][place], share, 0)
        for n, place, share in product(range(0, 200, 20), places, u)
    ]


@pytest.mark.parametrize("view", VIEWS)
def test_the_large_view_always_says_simulation(said, view):
    moments = [(0, 0, u, roll) for u, roll in ((0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1))]

    for picture in drawn(view, said, moments, LARGE[0]):
        assert picture["texts"].count("SIMULATION") == 1


@pytest.mark.parametrize("size", SMALL)
@pytest.mark.parametrize("view", VIEWS)
def test_a_small_view_names_only_the_rider_chosen(said, view, size):
    moments = finishers(said, (0, 3, 60))
    pictures = drawn(view, said, moments, size, small=True)

    for (_, chosen, *_), picture in zip(moments, pictures, strict=True):
        assert picture["texts"] in ([], [said["riders"][chosen]["short"]])
    assert any(picture["texts"] for picture in pictures)


@pytest.mark.parametrize("view", VIEWS)
def test_a_view_leaves_nothing_to_chance(said, view):
    first, second = drawn(view, said, [(7, 12, 0.63, 0)] * 2, LARGE[0])

    assert first == second
    assert first["calls"] > 100


@pytest.mark.parametrize("km", [1, 5, 10])
@pytest.mark.parametrize("view", VIEWS)
def test_every_view_can_be_drawn_at_every_moment(said, view, km):
    (pictures,) = answer("motion.mjs", [["sweep", view, said, km, 8]])

    assert pictures == 4 * 10 * 4 * 9


@pytest.mark.parametrize("size", LARGE)
def test_no_name_of_the_helicopter_is_under_what_is_written_over_it(said, size):
    moments = finishers(said, (0, 5, 12, 20), u=(0.2, 0.7, 1))

    for picture in drawn("helicopter", said, moments, size):
        written = picture["written"]
        start = picture["texts"].index("1")
        names, over = written[:start], written[start:]
        assert names
        # letters are 12 pixels high at least, with a margin around what they say
        for name, other in product(names, over):
            apart = abs(name["y"] - other["y"]) >= 18
            assert apart or name["right"] < other["left"] or other["right"] < name["left"]


def test_the_helicopter_sees_farther_than_television(said):
    moments = finishers(said, (12, 20, 30))
    television, helicopter = (
        [picture["behind"] for picture in drawn(view, said, moments, LARGE[0])]
        for view in ("television", "helicopter")
    )

    assert any(tv and not above for tv, above in zip(television, helicopter, strict=True))
    assert not any(above and not tv for tv, above in zip(television, helicopter, strict=True))
