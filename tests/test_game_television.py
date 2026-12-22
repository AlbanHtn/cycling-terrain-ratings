"""The final as television shows it: what the picture says, at any moment of it."""

import re
from itertools import product
from pathlib import Path

import pytest
from node import GAME, answer

from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOULOUSE = "2019-tour-de-france-10"
# wide enough for every name to be written whole
SCREEN = (712, 464)


@pytest.fixture(scope="module", params=SHOWCASE)
def said(request):
    return game(*load(DATA), request.param, seed=1)


@pytest.fixture(scope="module")
def toulouse():
    return game(*load(DATA), TOULOUSE, seed=1)


def drawn(said, scenario, chosen, km=5, u=0.5, roll=0, size=(343, 300)):
    return answer("television.mjs", [["drawn", said, scenario, chosen, km, u, roll, size]])[0]


def pictures(said, moments, size):
    """The pictures of several moments: (scenario, rider chosen, kilometres, share ridden)."""
    calls = [["drawn", said, *moment, 0, size] for moment in moments]
    return answer("television.mjs", calls)


GREY = "#aab3b9"


def gaps_written(texts):
    return [text for text in texts if re.fullmatch(r"\+\d+:\d\d|même temps", text)]


@pytest.mark.parametrize(("u", "roll"), [(0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1)])
def test_the_word_simulation_stays_in_the_picture_of_the_whole_final(said, u, roll):
    assert "SIMULATION" in drawn(said, 0, 0, u=u, roll=roll)["texts"]


def test_the_five_first_and_their_gaps_at_the_line_are_those_of_the_scenario(said):
    for n in range(0, 200, 25):
        scenario = said["scenarios"][n]
        picture = drawn(said, n, scenario["order"][0], u=1, roll=1, size=SCREEN)["texts"]
        top = scenario["order"][:5]
        gaps = scenario["gaps"][:5]
        last = scenario["gaps"][-1]
        told = [
            "même temps" if gap == 0 else f"+{gap // 60}:{gap % 60:02d}"
            for gap in gaps[1:]
            if gap == 0 or gap < last
        ]

        for rider in top:
            assert said["riders"][rider]["short"] in picture
        assert gaps_written(picture) == told


def test_the_gap_that_may_be_repeated_is_never_written(said):
    # the last classified shares the last gap, unless everyone is in the time of the winner
    last = {
        n: scenario["order"][-1]
        for n, scenario in enumerate(said["scenarios"])
        if scenario["gaps"][-1]
    }
    assert len(last) > 180

    moments = [(n, rider, 5, 1) for n, rider in last.items()]
    for n, picture in zip(last, pictures(said, moments, SCREEN), strict=True):
        gap = said["scenarios"][n]["gaps"][-1]
        assert picture["mine"]["told"] is False
        assert not [text for text in picture["texts"] if f"+{gap // 60}:{gap % 60:02d}" in text]


def test_a_rider_out_of_the_frame_is_named_with_his_place_and_gap(said):
    scenario = said["scenarios"][3]
    chosen = scenario["order"][30]
    picture = drawn(said, 3, chosen, u=1, roll=0)
    short = said["riders"][chosen]["short"]
    (label,) = [text for text in picture["texts"] if text.startswith("◀")]

    assert re.fullmatch(
        rf"◀ {re.escape(short)} {picture['mine']['rank']}e(, \+\d+:\d\d|, même temps)?", label
    )


def test_a_rider_of_the_bunch_out_of_the_frame_is_given_the_same_time(toulouse):
    n = next(n for n, scenario in enumerate(toulouse["scenarios"]) if scenario["gaps"][60] == 0)
    chosen = toulouse["scenarios"][n]["order"][60]

    picture = drawn(toulouse, n, chosen, u=1)

    assert f"◀ {toulouse['riders'][chosen]['short']} 61e, même temps" in picture["texts"]


def test_the_bunch_is_drawn_in_grey(toulouse):
    moments = [(n, 0, 5, 0) for n in range(0, 200, 20)]

    assert all(GREY in picture["colours"] for picture in pictures(toulouse, moments, SCREEN))


def test_a_rider_in_grey_is_never_named(said):
    chosen = {n: said["scenarios"][n]["order"][60] for n in range(0, 200, 20)}
    moments = [(n, rider, 5, u) for n, rider in chosen.items() for u in (0, 0.5, 1)]

    for (n, rider, *_), picture in zip(moments, pictures(said, moments, SCREEN), strict=True):
        shown = {*said["scenarios"][n]["order"][:8], rider}
        others = {r["short"] for i, r in enumerate(said["riders"]) if i not in shown}
        assert not others & {*picture["texts"]}


def test_the_road_climbs_as_the_terrain_does():
    mountain, hilly, flat = answer(
        "scenery.mjs", [[f"SCENERY.{t}.slope"] for t in ("mountain", "hilly", "flat")]
    )

    assert mountain > hilly > flat == 0


def test_the_scenery_is_that_of_the_terrain(said):
    others = answer("scenery.mjs", [[f"SCENERY.{t}.leaves"] for t in ("mountain", "hilly", "flat")])
    (leaves,) = answer("scenery.mjs", [[f"SCENERY.{said['terrain']}.leaves"]])

    assert {*others} & {*drawn(said, 0, 0, u=0.2, size=SCREEN)["colours"]} == {leaves}


def test_the_yellow_of_the_rider_chosen_is_in_no_scenery():
    assert "f2b705" not in (GAME / "scenery.mjs").read_text(encoding="utf-8").lower()


def test_the_longest_name_leaves_room_for_the_distance_left(said):
    names = [rider["short"] for rider in said["riders"]]
    longest = names.index("Janse Van Rensburg")
    moments = product(range(0, 200, 40), [longest], [1, 5, 10], [0, 0.5, 1])

    for picture in pictures(said, moments, (328, 204)):
        written = picture["written"]
        (left,) = [w["left"] for w in written if re.match("Il reste|Arrivée", w["text"])]
        # both have a margin of 6 pixels around what they say
        assert max(w["right"] for w in written if gaps_written([w["text"]])) + 12 < left
        cut = [w["text"] for w in written if w["text"].endswith("…")]
        assert any("Janse Van Rensburg".startswith(text[:-1]) for text in cut)


def test_a_name_that_fits_is_written_whole(said):
    names = [rider["short"] for rider in said["riders"]]
    longest = names.index("Janse Van Rensburg")

    texts = drawn(said, 0, longest, u=1, size=SCREEN)["texts"]

    assert "Janse Van Rensburg" in texts
    assert not [text for text in texts if text.endswith("…")]


def test_the_rider_in_the_frame_is_not_pointed_at_from_the_edge(said):
    picture = drawn(said, 3, said["scenarios"][3]["order"][0], u=0.2)

    assert not [text for text in picture["texts"] if text.startswith("◀")]


def test_the_picture_leaves_nothing_to_chance(said):
    first = drawn(said, 7, 12, u=0.63, roll=0)
    second = drawn(said, 7, 12, u=0.63, roll=0)

    assert first == second
    assert first["calls"] > 100


@pytest.mark.parametrize("finish_id", SHOWCASE)
@pytest.mark.parametrize("km", [1, 5, 10])
def test_every_moment_of_every_final_can_be_drawn_on_a_phone_and_a_screen(finish_id, km):
    said_there = game(*load(DATA), finish_id, seed=2)

    (pictures,) = answer("television.mjs", [["sweep", said_there, km, 8]])

    assert pictures == 2 * 10 * 4 * 9
