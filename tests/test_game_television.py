"""The final as television shows it: what the picture says, at any moment of it."""

import re
from pathlib import Path

import pytest
from node import answer

from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOURMALET = "2019-tour-de-france-13"


@pytest.fixture(scope="module")
def said():
    return game(*load(DATA), TOURMALET, seed=1)


def drawn(said, scenario, chosen, km=5, u=0.5, roll=0, size=(343, 300)):
    return answer("television.mjs", [["drawn", said, scenario, chosen, km, u, roll, size]])[0]


def gaps_written(texts):
    return [text for text in texts if re.fullmatch(r"\+\d+:\d\d|même temps", text)]


@pytest.mark.parametrize(("u", "roll"), [(0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1)])
def test_the_word_simulation_stays_in_the_picture_of_the_whole_final(said, u, roll):
    assert "SIMULATION" in drawn(said, 0, 0, u=u, roll=roll)["texts"]


def test_the_five_first_and_their_gaps_at_the_line_are_those_of_the_scenario(said):
    for n in range(0, 200, 25):
        scenario = said["scenarios"][n]
        picture = drawn(said, n, scenario["order"][0], u=1, roll=1)["texts"]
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
    for n in range(200):
        scenario = said["scenarios"][n]
        last_to_finish = scenario["order"][-1]
        picture = drawn(said, n, last_to_finish, u=1, roll=1)

        # the last classified shares the last gap, so it is the one that is not told
        assert picture["mine"]["told"] is False
        gap = scenario["gaps"][-1]
        assert not [text for text in picture["texts"] if f"+{gap // 60}:{gap % 60:02d}" in text]


def test_a_rider_out_of_the_frame_is_named_with_his_place_and_gap(said):
    scenario = said["scenarios"][3]
    chosen = scenario["order"][30]
    picture = drawn(said, 3, chosen, u=1, roll=0)
    short = said["riders"][chosen]["short"]
    (label,) = [text for text in picture["texts"] if text.startswith("◀")]

    assert re.fullmatch(rf"◀ {re.escape(short)} {picture['mine']['rank']}e(, \+\d+:\d\d)?", label)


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
