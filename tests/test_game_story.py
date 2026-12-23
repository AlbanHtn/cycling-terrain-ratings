"""What the result of the game says of a scenario, of the rider chosen and of the real finish."""

from pathlib import Path

import pytest
from node import answer

from cycling_ratings.catalogue import editions
from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game
from cycling_ratings.places import read_places

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOURMALET = "2019-tour-de-france-13"


@pytest.fixture(scope="module", params=SHOWCASE)
def said(request):
    return game(*load(DATA), request.param, seed=1)


@pytest.fixture(scope="module")
def tourmalet():
    return game(*load(DATA), TOURMALET, seed=1)


def one(name, *given):
    return answer("story.mjs", [[name, *given]])[0]


def comparisons(said):
    """The comparison of the first scenario for each rider chosen in turn."""
    scenario = said["scenarios"][0]
    calls = [["comparison", said, scenario, chosen] for chosen in range(len(said["riders"]))]
    return scenario, answer("story.mjs", calls)


def edition(tour, season, *ids):
    stages = [{"stage": str(n), **({"id": i} if i else {})} for n, i in enumerate(ids, start=1)]
    return {"tour": tour, "season": season, "stages": stages}


LIST = [edition("giro", 2013, None, "a"), edition("tour", 2020, "b", None, "c")]


def test_a_stage_is_offered_when_it_can_be_played():
    said = one("offered", LIST)

    assert [part["stage"]["id"] for part in said] == ["a", "b", "c"]
    assert [part["edition"]["season"] for part in said] == [2013, 2020, 2020]


def test_the_count_and_the_seasons_are_read_from_the_list():
    assert one("extent", LIST) == [3, 2013, 2020]


def test_every_grand_tour_has_an_edition_in_every_season_of_the_list():
    listed = editions(*load(DATA), read_places(DATA / "places.csv"))
    seasons = range(2013, 2021)

    assert one("extent", listed) == [366, 2013, 2020]
    assert {(part["tour"], part["season"]) for part in listed} == {
        (tour, season) for tour in ("tour", "giro", "vuelta") for season in seasons
    }


@pytest.mark.parametrize(
    ("wanted", "turn", "sent", "expected"),
    [
        # the race asked for
        ("a", 2, {"game": {"finish_id": "a"}, "turn": 2}, "open"),
        # the race of an address, at the opening
        ("a", 0, {"game": {"finish_id": "a"}, "turn": 0}, "open"),
        # the same one again, when the page runs for another reason
        (None, 0, {"game": {"finish_id": "a"}, "turn": 0}, None),
        # the race asked for before the last one
        ("b", 3, {"game": {"finish_id": "a"}, "turn": 2}, None),
        ("b", 3, {"game": {"finish_id": "a"}, "turn": 0}, None),
        # no race: the answer to the last request, to an earlier one, or to none
        ("b", 3, {"game": None, "turn": 3}, "unavailable"),
        ("b", 3, {"game": None, "turn": 2}, None),
        ("b", 3, {"game": None, "turn": 0}, None),
        (None, 3, {"game": None, "turn": 3}, None),
    ],
)
def test_only_the_last_stage_asked_for_is_opened_and_once(wanted, turn, sent, expected):
    assert one("reply", wanted, turn, sent) == expected


@pytest.mark.parametrize(
    ("p_win", "expected"), [(0.07035, 7), (0.01, 1), (0.00999, 0), (0.0149, 1), (0.118, 12)]
)
def test_a_chance_under_1_in_100_is_not_rounded_up(p_win, expected):
    assert one("chances", p_win) == expected


@pytest.mark.parametrize(
    ("rider", "expected"),
    [
        ({"p_win": 0.07035, "podium": 1673, "top10": 4650}, [7, 10, 30, 53]),
        ({"p_win": 0.003, "podium": 90, "top10": 700}, [0, 1, 6, 93]),
        ({"p_win": 0.0099, "podium": 100, "top10": 100}, [0, 1, 0, 99]),
        ({"p_win": 0.02, "podium": 140, "top10": 120}, [2, 0, 0, 98]),
    ],
)
def test_the_dots_show_the_chance_announced(rider, expected):
    assert one("dots", rider, 10_000) == expected


def test_the_dots_of_every_rider_add_up_to_100(said):
    riders = said["riders"]
    shares = answer("story.mjs", [["dots", rider, said["draws"]] for rider in riders])
    chances = answer("story.mjs", [["chances", rider["p_win"]] for rider in riders])

    assert all(sum(share) == 100 and min(share) >= 0 for share in shares)
    assert [share[0] for share in shares] == chances


@pytest.mark.parametrize(
    ("finish_id", "winner"),
    [
        ("2019-tour-de-france-13", {"short": "Pinot", "count": 7}),
        ("2019-tour-de-france-10", {"short": "Ewan", "count": 12}),
        ("2019-tour-de-france-07", {"short": "T. De Gendt", "count": 0}),
    ],
)
def test_the_result_says_what_the_model_gave_the_real_winner(finish_id, winner):
    said = game(*load(DATA), finish_id, seed=1)
    others = [r for r in said["riders"] if r["name"] != said["real"]["top"][0]["name"]]

    assert one("winnerGiven", said) == winner
    # the forecast may not have known the winner
    assert one("winnerGiven", {**said, "riders": others}) is None


def test_the_real_finish_is_the_one_of_the_tables(tourmalet):
    real = one("comparison", tourmalet, tourmalet["scenarios"][0], 0)["real"]

    assert [(row["place"], row["short"], row["seconds"]) for row in real] == [
        (1, "Pinot", 0),
        (2, "Alaphilippe", 6),
        (3, "Kruijswijk", 6),
        (4, "Buchmann", 8),
        (5, "Bernal", 8),
    ]


def test_a_rider_not_classified_in_the_real_finish_has_no_place(tourmalet):
    names = [rider["name"] for rider in tourmalet["riders"]]
    chosen = names.index("Maximilian SCHACHMANN")

    real = one("comparison", tourmalet, tourmalet["scenarios"][0], chosen)["real"]

    assert real[-1] == {"place": None, "short": "Schachmann", "seconds": None, "mine": True}


def test_a_rider_from_6th_to_10th_keeps_their_real_gap(tourmalet):
    sixth = tourmalet["real"]["top"][5]
    chosen = [rider["name"] for rider in tourmalet["riders"]].index(sixth["name"])

    real = one("comparison", tourmalet, tourmalet["scenarios"][0], chosen)["real"]

    assert real[-1]["place"] == 6
    assert real[-1]["seconds"] == sixth["gap_seconds"]


def test_the_chosen_rider_is_marked_once_on_each_side(said):
    scenario, compared = comparisons(said)
    places = said["real"]["places"]

    for chosen, sides in enumerate(compared):
        for rows in sides.values():
            (mine,) = [row for row in rows if row["mine"]]
            assert mine["short"] == said["riders"][chosen]["short"]
            assert len(rows) == (5 if mine["place"] and mine["place"] <= 5 else 6)
        assert [row["place"] for row in sides["scenario"] if row["mine"]] == [
            scenario["order"].index(chosen) + 1
        ]
        assert [row["place"] for row in sides["real"] if row["mine"]] == [places[chosen]]


def test_a_gap_of_the_scenario_that_may_be_repeated_is_not_given(said):
    scenario, compared = comparisons(said)
    gaps = scenario["gaps"]

    for sides in compared:
        for row in sides["scenario"]:
            gap = gaps[row["place"] - 1]
            assert row["seconds"] == (gap if gap == 0 or gap < gaps[-1] else None)


def test_the_outcome_is_the_one_of_the_scenario(said):
    calls = [["outcome", said, scenario, 3] for scenario in said["scenarios"]]
    chances = [rider["p_win"] for rider in said["riders"]]

    for scenario, told in zip(said["scenarios"], answer("story.mjs", calls), strict=True):
        winner = said["riders"][scenario["order"][0]]
        assert told == {
            "place": scenario["order"].index(3) + 1,
            "winner": winner["short"],
            "surprise": winner["p_win"] < 0.01,
            "often": round(100 * sum(p for p in chances if p < 0.01)),
        }


def test_a_surprise_is_a_winner_given_less_than_1_chance_in_100(tourmalet):
    for chance, surprise in ((0.0099, True), (0.01, False)):
        riders = [{**rider, "p_win": chance} for rider in tourmalet["riders"]]
        told = one("outcome", {**tourmalet, "riders": riders}, tourmalet["scenarios"][0], 0)
        assert told["surprise"] is surprise
