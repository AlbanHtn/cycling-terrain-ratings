"""What the views of the final have in common, and what each of the two new ones shows."""

from itertools import product
from pathlib import Path

import pytest
from node import answer

from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game

DATA = Path(__file__).resolve().parents[1] / "app/data"
VIEWS = ("television", "helicopter", "map")
TERRAINS = ("mountain", "hilly", "flat")
# a phone, the same one with the bars of its browser, a screen
LARGE = ((343, 375), (358, 260), (712, 480))
# a small phone, a phone on its side
SHORTS = ((288, 164), (532, 208))
SMALL = ((166, 90), (238, 226))


@pytest.fixture(scope="module", params=SHOWCASE)
def said(request):
    return game(*load(DATA), request.param, seed=1)


def drawn(view, said, moments, size, small=False, km=5):
    """The pictures of several moments: (scenario, rider chosen, share ridden, share crossed)."""
    calls = [
        ["drawn", view, said, n, chosen, km, u, roll, size, small] for n, chosen, u, roll in moments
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


@pytest.mark.parametrize(
    ("size", "high"), [((288, 164), 13), ((343, 375), 343 / 25), ((712, 480), 19)]
)
@pytest.mark.parametrize("view", VIEWS)
def test_what_is_written_in_a_view_grows_with_it(said, view, size, high):
    first = said["scenarios"][0]["order"][0]
    (picture,) = drawn(view, said, [(0, first, 1, 0)], size)
    written = {text["text"]: text["size"] for text in picture["written"]}

    assert written["SIMULATION"] == pytest.approx(high)
    assert written[said["riders"][first]["short"]] == pytest.approx(high)
    assert all('"Barlow Condensed"' in text["font"] for text in picture["written"])


def overlap(one, other):
    # what is written has a margin around it, of 0.3 of its height above and below
    beside = one["right"] < other["left"] or other["right"] < one["left"]
    return not beside and abs(one["y"] - other["y"]) < 0.75 * (one["size"] + other["size"])


@pytest.mark.parametrize("size", SHORTS)
def test_a_short_view_ranks_three_riders_and_the_one_chosen(said, size):
    chosen = said["scenarios"][0]["order"][20]
    (picture,) = drawn("television", said, [(0, chosen, 1, 0)], size)
    ranks = [text for text in picture["texts"] if text.isdigit()]

    assert ranks == ["1", "2", "3", "21"]


@pytest.mark.parametrize("size", SHORTS)
def test_the_map_of_a_short_view_has_no_marks(said, size):
    (picture,) = drawn("map", said, [(0, 0, 0.5, 0)], size)

    assert not {"4 km", "3 km", "2 km", "1 km"} & set(picture["texts"])


@pytest.mark.parametrize("size", (*LARGE, *SHORTS))
@pytest.mark.parametrize("view", ["television", "helicopter"])
def test_no_name_is_under_what_is_written_over_the_view(said, view, size):
    moments = finishers(said, (0, 5, 12, 20), u=(0.2, 0.7, 1))
    under = 0

    for picture in drawn(view, said, moments, size):
        written = picture["written"]
        start = picture["texts"].index("1")
        names = [text for text in written[:start] if text["text"] != "ARRIVÉE"]
        over = written[start:]
        assert names
        under += any(overlap(name, other) for name, other in product(names, over))
    # a short view may leave television no free place, with letters wider here than they are
    assert under <= (len(moments) * 0.05 if size in SHORTS and view == "television" else 0)


def test_the_helicopter_sees_farther_than_television(said):
    moments = finishers(said, (12, 20, 30))
    television, helicopter = (
        [picture["behind"] for picture in drawn(view, said, moments, LARGE[0])]
        for view in ("television", "helicopter")
    )

    assert any(tv and not above for tv, above in zip(television, helicopter, strict=True))
    assert not any(above and not tv for tv, above in zip(television, helicopter, strict=True))


def shares(*calls):
    return answer("map.mjs", [["shareOnMap", *given] for given in calls])


def test_a_gap_on_the_map_is_a_distance_at_the_pace_of_the_terrain():
    head, behind = shares((0, 0.5, 5, "flat"), (60, 0.5, 5, "flat"))

    # 60 s at 14 m/s is 840 m, of the 5 km that fill 84% of the road drawn
    assert head - behind == pytest.approx(0.84 * 840 / 5000)


def test_the_first_reaches_the_end_of_the_road_with_the_line():
    calls = [(0, 1, km, terrain) for km, terrain in product((1, 5, 10), TERRAINS)]

    assert shares(*calls) == pytest.approx([1] * 9)


def test_a_rider_too_far_behind_waits_at_the_foot_of_the_road():
    calls = [(3000, u, km, t) for u, km, t in product((0, 0.5, 1), (1, 5), TERRAINS)]

    assert set(shares(*calls)) == {0}


@pytest.mark.parametrize("size", (*LARGE, *SMALL))
def test_everyone_is_on_the_map(said, size):
    width, height = size
    moments = finishers(said, (0, 60, -1))

    for picture in drawn("map", said, moments, size, small=size in SMALL):
        assert picture["behind"] is False
        assert len(picture["circles"]) == len(said["riders"])
        assert all(0 < x < width and 0 < y < height for x, y in picture["circles"])


@pytest.mark.parametrize(
    ("km", "marks"),
    [
        (1, ["800 m", "600 m", "400 m", "200 m"]),
        (5, ["4 km", "3 km", "2 km", "1 km"]),
        (10, ["8 km", "6 km", "4 km", "2 km"]),
    ],
)
def test_the_map_has_a_mark_every_fifth_of_the_final(said, km, marks):
    (picture,) = drawn("map", said, [(0, 0, 0.5, 0)], LARGE[0], km=km)

    assert picture["texts"][:4] == marks


@pytest.mark.parametrize("size", LARGE)
def test_the_name_on_the_map_is_not_hidden_and_hides_no_mark(said, size):
    moments = finishers(said, (0, 7, 40), u=(0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1))

    for (_, chosen, *_), picture in zip(moments, drawn("map", said, moments, size), strict=True):
        name, *over = picture["written"][4:]
        assert name["text"] == said["riders"][chosen]["short"]
        x, y = picture["circles"][-1]
        assert not (name["left"] < x < name["right"] and abs(name["y"] - y) < 12)
        assert not any(overlap(name, other) for other in over)
        assert not any(overlap(name, mark) for mark in picture["written"][:4])


@pytest.mark.parametrize("size", SHORTS)
def test_the_name_on_the_map_of_a_short_view_is_not_hidden(said, size):
    moments = finishers(said, (0, 7, 40), u=(0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1))

    for (_, chosen, *_), picture in zip(moments, drawn("map", said, moments, size), strict=True):
        name, *over = picture["written"]
        assert name["text"] == said["riders"][chosen]["short"]
        assert not any(overlap(name, other) for other in over)
