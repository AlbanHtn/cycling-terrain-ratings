"""The scenarios of the game: who wins them, whose gaps they borrow and what they may read."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.forecast_views import field
from cycling_ratings.frozen import NUMBERS
from cycling_ratings.game import (
    GRAND_TOURS,
    SHOWCASE,
    complete_gaps,
    donors,
    game,
    scenario_orders,
    short_names,
)

DATA = Path(__file__).resolve().parents[1] / "app/data"
TOP10_MULTIPLE = NUMBERS["plackett_luce"][1]
P_WIN = np.array([0.6, 0.3, 0.1])
TOURMALET = "2019-tour-de-france-13"
TOULOUSE = "2019-tour-de-france-10"
SAINT_ETIENNE = "2019-tour-de-france-07"
GAPS = [0, 0, 4, 4, 9, 9, 9, 20, 31, 31, 45, 60]
PLAYED = ("played", date(2018, 6, 1), date(2018, 6, 9))


@pytest.fixture(scope="module")
def published():
    return load(DATA)


def finish(gaps, finish_id="f"):
    """The rows of one finish, a rider at each gap, in the order of the places."""
    count = len(gaps)
    return pl.DataFrame(
        {
            "finish_id": [finish_id] * count,
            "rider_id": [f"r{i:02d}" for i in range(count)],
            "name": [f"R{i:02d}" for i in range(count)],
            "team": ["T"] * count,
            "p_win": [1 / count] * count,
            "place": list(range(1, count + 1)),
            "gap_seconds": gaps,
            "gap_status": ["ok"] * count,
            "restored": [False] * count,
        }
    )


def stages(*rows, race="Tour de France"):
    """Hilly stages with an earlier stage. A row is (finish, start and end of its race)."""
    finish_ids, starts, ends = zip(*rows, strict=True)
    return pl.DataFrame(
        {
            "finish_id": finish_ids,
            "race": [race] * len(rows),
            "terrain": ["hilly"] * len(rows),
            "group": ["later_stage"] * len(rows),
            "start_date": starts,
            "end_date": ends,
        }
    )


def test_a_rider_wins_as_often_as_the_chance_shown():
    orders = scenario_orders(P_WIN, 20_000, np.random.default_rng(0))

    assert np.abs(np.bincount(orders[:, 0]) / 20_000 - P_WIN).max() < 0.01


def test_the_places_behind_the_winner_follow_the_scale_of_the_top_10():
    orders = scenario_orders(P_WIN, 400_000, np.random.default_rng(0))
    behind_the_first = orders[orders[:, 0] == 0]
    second, third = P_WIN[1:] ** TOP10_MULTIPLE

    share = (behind_the_first[:, 1] == 1).mean()

    assert share == pytest.approx(second / (second + third), abs=0.003)


@pytest.mark.parametrize("p_win", [[0.5, 0.0], [0.5, float("nan")]])
def test_a_rider_without_a_chance_is_refused(p_win):
    with pytest.raises(ValueError):
        scenario_orders(p_win, 1, np.random.default_rng(0))


def test_gaps_are_lent_only_by_races_over_before_the_start(published):
    finishes, riders = published
    known = (pl.col("end_date") < date(2019, 7, 6)) | (pl.col("finish_id") == TOURMALET)

    lent = donors(finishes, riders, TOURMALET)

    assert len(lent) == 118
    assert lent == donors(finishes.filter(known), riders, TOURMALET)


def test_only_the_grand_tours_lend_their_gaps():
    # their finishes spread the riders more than those of shorter races
    lends = ("lends", date(2018, 5, 1), date(2018, 5, 9))
    riders = pl.concat([finish(GAPS, "lends"), finish(list(range(15)), "played")])

    for race, lent in [
        ("Tour de France", [GAPS]),
        ("Giro d'Italia", [GAPS]),
        ("Vuelta a España", [GAPS]),
        ("La Vuelta ciclista a España", [GAPS]),
        ("Tour de Pologne", []),
    ]:
        finishes = pl.concat([stages(lends, race=race), stages(PLAYED)])
        assert donors(finishes, riders, "played") == lent


def test_the_names_of_the_grand_tours_are_those_of_the_table(published):
    finishes, _ = published
    known = finishes.filter(pl.col("race").is_in(GRAND_TOURS))

    assert set(known["race"]) == set(GRAND_TOURS)
    # three races a season from 2012 to 2020, whatever their name that year
    assert known["edition_id"].n_unique() == 27


@pytest.mark.parametrize(
    "unplayable",
    [
        pl.col("terrain") == "itt",
        (pl.col("group") == "conditional") & (pl.col("terrain") == "hilly"),
        pl.col("terrain").is_null() & (pl.col("group") == "later_stage"),
        (pl.col("race") == "Tour de Suisse")
        & (pl.col("group") == "later_stage")
        & (pl.col("terrain") == "mountain"),
    ],
    ids=["time trial", "field known afterwards", "no terrain", "not a grand tour"],
)
def test_a_finish_that_cannot_be_played_is_refused(published, unplayable):
    finishes, riders = published
    finish_id = finishes.filter(unplayable)["finish_id"][0]

    with pytest.raises(ValueError, match=finish_id):
        donors(finishes, riders, finish_id)


def test_a_finish_with_a_doubtful_gap_lends_nothing():
    unreadable = pl.when(pl.col("place") == 12).then(pl.lit("unreadable")).otherwise("gap_status")

    assert complete_gaps(finish(GAPS).reverse()) == GAPS
    assert complete_gaps(finish(GAPS).with_columns(gap_status=unreadable)) is None
    assert complete_gaps(finish([gap + 5 for gap in GAPS])) is None
    assert complete_gaps(finish([*GAPS[:7], 31, 20, *GAPS[9:]])) is None
    assert complete_gaps(finish(GAPS[:9])) is None


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_a_scenario_places_the_whole_field_behind_one_winner(published, finish_id):
    said = game(*published, finish_id, seed=1)

    assert len(said["scenarios"]) == 200
    for scenario in said["scenarios"]:
        assert sorted(scenario["order"]) == list(range(len(said["riders"])))
        assert len(scenario["gaps"]) == len(said["riders"])
        assert scenario["gaps"][0] == 0
        assert scenario["gaps"] == sorted(scenario["gaps"])


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_a_rider_wins_the_scenarios_as_often_as_the_game_says(published, finish_id):
    _, riders = published
    said = game(*published, finish_id, seed=1, draws=10_000, shown=10_000)
    p_win = np.array([rider["p_win"] for rider in said["riders"]])

    winners = [scenario["order"][0] for scenario in said["scenarios"]]

    assert np.abs(np.bincount(winners, minlength=p_win.size) / 10_000 - p_win).max() < 0.01
    assert p_win == pytest.approx(field(riders, finish_id)["p_win"].to_numpy(), abs=1e-5)


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_podiums_and_top_10_are_counted_over_every_draw(published, finish_id):
    _, riders = published
    said = game(*published, finish_id, seed=1)
    podium, top10 = (np.array([r[key] for r in said["riders"]]) for key in ("podium", "top10"))

    assert said["draws"] == 10_000
    assert podium.sum() == 3 * 10_000
    assert top10.sum() == 10 * 10_000
    # the tables follow one scale for the top 10, the scenarios draw their winner at another
    assert np.abs(top10 / 10_000 - field(riders, finish_id)["p_top10"].to_numpy()).max() < 0.05


def test_the_scenarios_are_the_first_of_the_draws_that_are_counted(published):
    said, every = (game(*published, TOURMALET, seed=1, draws=300, shown=n) for n in (200, 300))
    orders = [scenario["order"] for scenario in every["scenarios"]]

    assert [scenario["order"] for scenario in said["scenarios"]] == orders[:200]
    for key, places in (("podium", 3), ("top10", 10)):
        counted = np.bincount(np.array(orders)[:, :places].ravel(), minlength=len(said["riders"]))
        assert counted.tolist() == [rider[key] for rider in said["riders"]]


def test_the_scenarios_borrow_from_all_the_finishes_that_can_lend(published):
    lent = donors(*published, TOURMALET)
    said = game(*published, TOURMALET, seed=1, shown=5_000)
    size = len(said["riders"])

    borrowed = {tuple(scenario["gaps"]) for scenario in said["scenarios"]}

    assert borrowed == {tuple((gaps + gaps[-1:] * size)[:size]) for gaps in lent}


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_the_game_is_plain_json_and_follows_its_seed(published, finish_id):
    said = game(*published, finish_id, seed=1)

    assert json.loads(json.dumps(said)) == said
    assert len(json.dumps(said)) < 400_000
    assert game(*published, finish_id, seed=1) == said
    assert game(*published, finish_id, seed=2)["scenarios"] != said["scenarios"]


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_the_game_says_the_terrain_of_the_tables(published, finish_id):
    finishes, _ = published
    row = finishes.row(by_predicate=pl.col("finish_id") == finish_id, named=True)

    assert game(*published, finish_id, seed=1)["terrain"] == row["terrain"]


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_no_scenario_depends_on_the_real_finish(published, finish_id):
    finishes, riders = published
    played = pl.col("finish_id") == finish_id
    # a rider without a chance is in the table only because the finish classified them
    hidden = riders.filter(~played | pl.col("p_win").is_not_null()).with_columns(
        place=pl.when(played).then(None).otherwise("place"),
        gap_seconds=pl.when(played).then(999).otherwise("gap_seconds"),
        gap_status=pl.when(played).then(None).otherwise("gap_status"),
        restored=pl.when(played).then(None).otherwise("restored"),
    )
    said, blind = game(*published, finish_id, seed=1), game(finishes, hidden, finish_id, seed=1)

    assert said.pop("real") != blind.pop("real")
    assert said == blind


@pytest.mark.parametrize(
    ("finish_id", "restored"), [(TOURMALET, 0), (TOULOUSE, 2), (SAINT_ETIENNE, 2)]
)
def test_the_game_counts_the_places_put_back_among_the_first_ten(published, finish_id, restored):
    assert game(*published, finish_id, seed=1)["real"]["restored"] == restored


def test_a_doubtful_gap_of_the_real_finish_is_not_given():
    doubtful = pl.when(pl.col("place") == 2).then(pl.lit("contradicts_rank"))
    played = finish(list(range(15)), "played").with_columns(
        gap_status=doubtful.otherwise("gap_status")
    )
    finishes = stages(("lends", date(2018, 5, 1), date(2018, 5, 9)), PLAYED)
    riders = pl.concat([finish(GAPS, "lends"), played])

    said = game(finishes, riders, "played", seed=1, draws=20, shown=5)

    assert [rider["gap_seconds"] for rider in said["real"]["top"]] == [0, None, *range(2, 10)]


def test_the_real_finish_keeps_a_rider_the_forecast_did_not_know(published):
    said = game(*published, SAINT_ETIENNE, seed=1)
    top = said["real"]["top"]

    assert [rider["place"] for rider in top] == list(range(1, 11))
    assert top[0] == {
        "name": "Thomas DE GENDT",
        "short": "T. De Gendt",
        "place": 1,
        "gap_seconds": 0,
    }
    assert top[3] == {
        "name": "Michael James MATTHEWS",
        "short": "Matthews",
        "place": 4,
        "gap_seconds": 26,
    }
    assert "Michael James MATTHEWS" not in {rider["name"] for rider in said["riders"]}


def test_a_field_longer_than_the_finish_that_lends_repeats_its_last_gap():
    riders = pl.concat([finish(GAPS, "lends"), finish(list(range(15)), "played")])
    finishes = stages(("lends", date(2018, 5, 1), date(2018, 5, 9)), PLAYED)

    said = game(finishes, riders, "played", seed=1, draws=20, shown=5)

    assert [scenario["gaps"] for scenario in said["scenarios"]] == [[*GAPS, 60, 60, 60]] * 5


@pytest.mark.parametrize(
    ("end", "lent"), [(date(2018, 5, 31), [GAPS]), (date(2018, 6, 1), []), (date(2018, 6, 4), [])]
)
def test_a_race_not_over_before_the_day_of_the_start_lends_nothing(end, lent):
    riders = pl.concat([finish(GAPS, "lends"), finish(list(range(15)), "played")])
    finishes = stages(("lends", date(2018, 5, 25), end), PLAYED)

    assert donors(finishes, riders, "played") == lent


def test_a_race_with_no_finish_to_borrow_from_is_refused():
    with pytest.raises(ValueError, match="no earlier finish can lend its gaps to played"):
        game(stages(PLAYED), finish(list(range(15)), "played"), "played", seed=1)


@pytest.mark.parametrize(
    ("finish_id", "rank"), [(TOURMALET, 1), (TOULOUSE, 2), (SAINT_ETIENNE, 72)]
)
def test_the_showcase_shows_the_model_right_and_wrong(published, finish_id, rank):
    said = game(*published, finish_id, seed=1)
    chances = [rider["p_win"] for rider in said["riders"]]

    assert said["real"]["places"].index(1) == rank - 1
    assert said["riders"][rank - 1]["name"] == said["real"]["top"][0]["name"]
    assert chances == sorted(chances, reverse=True)


def test_riders_are_called_by_a_name_that_tells_them_apart():
    names = ["Adam YATES", "Simon Philip YATES", "Egan Arley BERNAL GOMEZ", "Greg VAN AVERMAET"]

    assert short_names(names) == ["A. Yates", "S. Yates", "Bernal", "Van Avermaet"]
    assert short_names(["Brandon McNULTY", "Edvald BOASSON-HAGEN"]) == ["McNulty", "Boasson Hagen"]


@pytest.mark.parametrize(
    ("names", "said"),
    [
        (["Alberto CONTADOR VELASCO"], ["Contador"]),
        (["Thomas DE GENDT", "Aime DE GENDT"], ["T. De Gendt", "A. De Gendt"]),
        (["Jesus HERRADA LOPEZ", "Jose HERRADA LOPEZ"], ["Je. Herrada", "Jo. Herrada"]),
        (["Sebastian HENAO GOMEZ", "Sergio Luis HENAO MONTOYA"], ["Seb. Henao", "Ser. Henao"]),
        (["Ivan SOSA", "Iker SOSA"], ["Iv. Sosa", "Ik. Sosa"]),
        (["Jon IZAGIRRE", "Jonathan IZAGIRRE"], ["Jon Izagirre", "Jona. Izagirre"]),
        (["Ivan GARCIA CORTINA", "Ivan GARCIA CORTINA"], ["Ivan GARCIA CORTINA"] * 2),
    ],
    ids=[
        "two surnames",
        "initials",
        "same initial",
        "three letters",
        "no usual name",
        "one first name starts the other",
        "same names",
    ],
)
def test_a_rider_is_called_by_the_name_in_use(names, said):
    assert short_names(names) == said


def test_no_stage_of_the_grand_tours_leaves_a_name_long_or_shared(published):
    finishes, riders = published
    stages = finishes.filter(
        pl.col("race").is_in(GRAND_TOURS),
        pl.col("group") == "later_stage",
        pl.col("terrain") != "itt",
        pl.col("season") >= 2013,
    )["finish_id"]
    at_fault = []
    for finish_id in stages:
        top = riders.filter(pl.col("finish_id") == finish_id, pl.col("place") <= 10)
        names = field(riders, finish_id)["name"].to_list()
        names += [name for name in top["name"] if name not in names]
        shorts = short_names(names)
        if len(set(shorts)) < len(shorts):
            at_fault.append((finish_id, "shared"))
        at_fault += [
            (finish_id, short)
            for name, short in zip(names, shorts, strict=True)
            if short == name or len(short) > 22
        ]

    assert stages.len() > 366
    assert at_fault == []


def test_riders_known_by_another_name_are_called_by_it():
    names = ["Magnus Cort NIELSEN", "Michael Valgren HUNDAHL", "Christopher JENSEN"]

    assert short_names(names) == ["Cort", "Valgren", "Juul-Jensen"]


def test_the_real_finish_calls_a_rider_as_the_scenarios_do(published):
    said = game(*published, SAINT_ETIENNE, seed=1)
    shorts = {rider["name"]: rider["short"] for rider in said["riders"]}
    top = {rider["name"]: rider["short"] for rider in said["real"]["top"]}

    assert top.pop("Michael James MATTHEWS") == "Matthews"
    assert top == {name: shorts[name] for name in top}


@pytest.mark.parametrize("finish_id", SHOWCASE)
def test_no_two_riders_of_the_showcase_share_a_short_name(published, finish_id):
    short = [rider["short"] for rider in game(*published, finish_id, seed=1)["riders"]]

    assert len(set(short)) == len(short)
