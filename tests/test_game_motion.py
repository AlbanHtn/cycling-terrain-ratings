"""The movement of the final: where it leads, and that no moment of it contradicts another."""

from itertools import pairwise
from pathlib import Path

import pytest
from node import answer

from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game

DATA = Path(__file__).resolve().parents[1] / "app/data"
# most seconds lost per kilometre watched
MOST = {"mountain": 30, "hilly": 15, "flat": 12}


@pytest.fixture(scope="module", params=SHOWCASE)
def said(request):
    return game(*load(DATA), request.param, seed=1)


@pytest.fixture(scope="module", params=[1, 5, 10])
def km(request):
    return request.param


def one(name, *given):
    return answer("motion.mjs", [[name, *given]])[0]


def films(said, km, salt=0):
    """A film per scenario, the rider chosen changing from one to the next."""
    size = len(said["riders"])
    return answer(
        "motion.mjs",
        [
            ["film", scenario, n % size, km, n + salt, said["terrain"]]
            for n, scenario in enumerate(said["scenarios"])
        ],
    )


def starts(riders):
    return answer("motion.mjs", [["stateAt", film, 0] for film in riders])


def test_every_rider_crosses_the_line_at_the_place_and_gap_of_the_scenario(said, km):
    for scenario, crossings in zip(said["scenarios"], one("ends", said, km), strict=True):
        order, gaps = scenario["order"], scenario["gaps"]
        for chosen, crossed in enumerate(crossings):
            places = sorted({*range(8), order.index(chosen)})
            assert crossed == [[order[i], i + 1, gaps[i]] for i in places]


def test_no_moment_of_the_final_contradicts_itself(said, km):
    for film in one("along", said, km, 100):
        before = {}
        for state in film:
            assert state[0]["seconds"] == 0
            for ahead, behind in pairwise(state):
                assert ahead["offset"] < behind["offset"]
                assert ahead["rank"] < behind["rank"]
                assert ahead["seconds"] <= behind["seconds"]
            for rider in state:
                assert rider["seconds"] >= before.get(rider["rider"], 0)
                before[rider["rider"]] = rider["seconds"]


def test_the_same_scenario_gives_the_same_final(said, km):
    riders = films(said, km)
    again, other = films(said, km), films(said, km, salt=1)

    assert again == riders
    assert starts(other) != starts(riders)


def test_no_rider_jumps(said, km):
    assert max(one("farthest", said, km, 600, 8)) < 0.4


def test_a_rider_loses_no_more_than_the_terrain_allows(said, km):
    for film, start in zip(one("ends", said, km), starts(films(said, km)), strict=True):
        ends = {rider: seconds for crossed in film for rider, _, seconds in crossed}
        for rider in start:
            assert ends[rider["rider"]] - rider["seconds"] <= MOST[said["terrain"]] * km + 1


def test_the_pack_follows_the_scenario_at_every_moment(said, km):
    assert one("pack", said, km, 60) == []


def test_the_last_to_finish_are_the_first_to_drop(said, km):
    for film in films(said, km):
        drops = [rider["drop"] for rider in film if not rider["before"]]
        assert all(later < earlier for earlier, later in pairwise(drops))


def test_a_rider_dropped_before_the_start_already_has_their_place(said, km):
    behind = [rider for start in starts(films(said, km)) for rider in start if rider["before"]]

    assert behind
    assert all(rider["rank"] == rider["place"] for rider in behind)


def test_the_colours_tell_the_riders_apart(said, km):
    for n, film in enumerate(films(said, km)):
        colours = [rider["colour"] for rider in film]
        assert len(set(colours)) == len(colours)
        assert set(colours) <= {None, *range(8)}
        for rider in film:
            assert rider["mine"] == (rider["rider"] == n % len(said["riders"]))
            assert (rider["colour"] is None) == rider["mine"]
            if rider["rider"] < 8 and not rider["mine"]:
                assert rider["colour"] == rider["rider"]


def test_the_start_does_not_give_the_winner_away(said, km):
    # a winner farther ahead than a rider can lose starts alone; the others lead as often as chance
    # has it among the riders still together
    final = films(said, km)
    leading = [start[0]["place"] == 1 for start in starts(final)]
    together = [sum(not r["before"] for r in film if r["place"] <= 8) for film in final]
    fair = sum(1 / riders for riders in together)

    assert abs(sum(leading) - fair) < 0.06 * len(leading)


def test_a_gap_that_may_be_repeated_is_not_told(said, km):
    for scenario, film in zip(said["scenarios"], films(said, km), strict=True):
        gaps = scenario["gaps"]
        for rider in film:
            gap = gaps[rider["place"] - 1]
            assert rider["told"] == (gap == 0 or gap < gaps[-1])


def test_the_final_lasts_what_was_decided():
    lasting = {
        1: {"normal": 25, "fast": 12, "ultra": 6},
        5: {"normal": 45, "fast": 22, "ultra": 11},
        10: {"normal": 60, "fast": 30, "ultra": 15},
    }

    for km, speeds in lasting.items():
        for speed, seconds in speeds.items():
            assert one("finalSeconds", km, speed) == seconds


CLOCK = {"u": 0, "roll": 0, "seconds": 0, "paused": False, "done": False}


def tick(*given):
    return answer("motion.mjs", [["advance", *given]])[0]


@pytest.mark.parametrize(
    ("km", "speed", "seconds"),
    [(1, "normal", 25), (1, "fast", 12), (1, "ultra", 6), (5, "normal", 45), (10, "ultra", 15)],
)
def test_the_clock_runs_the_final_for_what_was_decided_then_the_line(km, speed, seconds):
    (lasted,) = answer("motion.mjs", [["elapsed", km, speed, 0.05]])

    assert lasted == pytest.approx(seconds + 3, abs=0.1)


def test_a_paused_clock_stands_still():
    paused = {**CLOCK, "u": 0.4, "seconds": 9, "paused": True}

    assert tick(paused, 0.05, 5, "normal") == paused


def test_a_late_frame_moves_the_final_by_a_tenth_of_a_second_at_most():
    moved = tick(CLOCK, 30, 1, "normal")

    assert moved["u"] == pytest.approx(0.1 / 25)
    assert moved["seconds"] == pytest.approx(0.1)


def test_changing_the_speed_changes_the_clock_and_not_the_place_in_the_final():
    half = {**CLOCK, "u": 0.5}

    assert tick(half, 1, 5, "normal")["u"] < tick(half, 1, 5, "ultra")["u"]
    assert tick(half, 0, 5, "ultra")["u"] == 0.5


def test_the_result_comes_only_after_the_line_has_been_crossed():
    at_the_line = {**CLOCK, "u": 0.999}

    crossing = tick(at_the_line, 0.1, 5, "normal")
    assert (crossing["u"], crossing["roll"], crossing["done"]) == (1, 0, False)
    assert tick({**crossing, "roll": 0.99}, 0.1, 5, "normal")["done"] is True


def announced(km, speed, pause=None):
    (said,) = answer("motion.mjs", [["announcements", km, speed, 1 / 60, pause]])
    return said


def test_five_kilometres_at_normal_speed_are_announced_four_times():
    assert [fifth for fifth, _ in announced(5, "normal")] == [1, 2, 3, 4]


@pytest.mark.parametrize("km", [1, 5, 10])
@pytest.mark.parametrize("speed", ["normal", "fast", "ultra"])
def test_a_final_is_announced_at_least_once_and_never_twice_within_four_seconds(km, speed):
    said = announced(km, speed)
    times = [seconds for _, seconds in said]

    assert said
    assert all(
        later - earlier >= 4 - 1e-9 for earlier, later in zip(times, times[1:], strict=False)
    )
    assert [fifth for fifth, _ in said] == sorted({fifth for fifth, _ in said})


def test_a_paused_final_announces_nothing():
    # paused from the tenth second on: the first fifth is passed at nine seconds, no other comes
    said = announced(5, "normal", [10, 1000])

    assert [fifth for fifth, _ in said] == [1]


def test_nothing_is_announced_at_the_start_or_at_the_line():
    calls = [
        ["announced", {**CLOCK, "u": 0.19, "seconds": 8}, None],
        ["announced", {**CLOCK, "u": 1, "seconds": 50}, {"fifth": 4, "seconds": 36}],
        ["announced", {**CLOCK, "u": 1, "seconds": 15}, {"fifth": 3, "seconds": 11}],
    ]

    assert answer("motion.mjs", calls) == [None, None, None]
