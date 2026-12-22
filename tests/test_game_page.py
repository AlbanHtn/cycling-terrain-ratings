"""The page of the game, run on the published tables, and the texts it shows."""

import json
import re
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from node import GAME, answer
from streamlit.testing.v1 import AppTest

from cycling_ratings.course import load
from cycling_ratings.game import game

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app/data"
TOURMALET = "2019-tour-de-france-13"


def opened(seed=None):
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=60)
    if seed is not None:
        app.query_params["seed"] = seed
    return app.run()


def sent(app):
    (component,) = app.get("bidi_component")
    return json.loads(component.proto.json)


def french(name, *given):
    said = answer("texts.mjs", [[f"TEXTS.fr.{name}", *given]])[0]
    return said.replace("\u00a0", " ") if isinstance(said, str) else said


def test_the_app_opens_on_the_game_of_the_tourmalet():
    app = opened(seed="482913")

    assert not app.exception
    assert sent(app) == game(*load(DATA), TOURMALET, seed=482913)
    assert not app.title


def test_a_visit_keeps_its_seed_and_another_visit_has_its_own():
    app = opened()
    first = sent(app)["seed"]

    assert sent(app.run())["seed"] == first
    assert len({first, *(sent(opened())["seed"] for _ in range(4))}) > 1


@pytest.mark.parametrize("asked", ["", "0", "-3", "1000000", "abc", "²", "9" * 5000])
def test_a_seed_that_cannot_be_read_is_replaced(asked):
    app = opened(seed=asked)

    assert not app.exception
    assert 1 <= sent(app)["seed"] <= 999_999


@pytest.mark.parametrize("page", ["course", "stage_race", "reliability"])
def test_the_other_pages_keep_their_title(page):
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=60)

    app.switch_page(f"app_pages/{page}.py").run()

    assert not app.exception
    assert [title.value for title in app.title] == ["Cycling Terrain Ratings"]


def test_the_script_sent_to_the_browser_is_one_module(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(ROOT / "app")
    from game_component import MODULES, assembled

    script = assembled(MODULES)
    (tmp_path / "game.mjs").write_text(script, encoding="utf-8")

    assert answer(tmp_path / "game.mjs", [["default.constructor.name"]]) == ["Function"]
    assert not [line for line in script.splitlines() if line.startswith("import")]
    assert {path.name for path in GAME.glob("*.mjs")} == set(MODULES)


def test_the_texts_name_the_stage_of_the_tables():
    finish = load(DATA)[0].row(by_predicate=pl.col("finish_id") == TOURMALET, named=True)
    stage = french("stages")[TOURMALET]
    day, month, year = stage["day"].split()

    assert stage["race"] == f"{finish['race']} {finish['season']}, étape {finish['stage']}"
    assert (stage["terrain"], finish["terrain"]) == ("Montagne", "mountain")
    assert month == "juillet"
    assert finish["start_date"] <= date(int(year), 7, int(day)) <= finish["end_date"]


def test_the_credits_are_in_the_game():
    said = json.dumps([french("independent"), french("credits")], ensure_ascii=False)

    for expected in (
        "sans lien avec les organisateurs",
        "CC BY 4.0",
        "CC BY-SA 4.0",
        "10.17632/mkzht8948x",
        "app/data/LICENSE.md",
    ):
        assert expected in said


@pytest.mark.parametrize(
    ("name", "given", "expected"),
    [
        ("chance", [0], "moins de 1 chance sur 100"),
        ("chance", [1], "1 chance sur 100"),
        ("chance", [7], "7 chances sur 100"),
        ("outcome", ["Pinot", 1], "Pinot gagne !"),
        ("outcome", ["Pinot", 12], "Pinot finit 12e"),
        (
            "wouldWin",
            ["Pinot", 7],
            "Selon le modèle, si on courait 100 fois, Pinot gagnerait environ 7 fois",
        ),
        (
            "wouldWin",
            ["Bak", 0],
            "Selon le modèle, si on courait 100 fois, Bak gagnerait moins d'une fois",
        ),
        (
            "surprise",
            ["Bak", 24],
            "Surprise : le modèle donnait à Bak moins de 1 chance sur 100. "
            "Pris ensemble, les coureurs dans ce cas gagnent environ 24 fois sur 100.",
        ),
        ("gap", [{"place": 1, "seconds": 0}], ""),
        ("gap", [{"place": 2, "seconds": 0}], "même temps"),
        ("gap", [{"place": 9, "seconds": 65}], "+1:05"),
        ("gap", [{"place": 40, "seconds": None}], ""),
        ("gap", [{"place": None, "seconds": None}], "non classé"),
        ("replay", [482913, 3], "Partie 482913, scénario 3"),
        ("watching", ["Pinot", 1], "Pinot, le dernier kilomètre"),
        ("watching", ["Pinot", 5], "Pinot, les 5 derniers kilomètres"),
        ("tv.remaining", [4.24], "Il reste 4,2 km"),
        ("tv.remaining", [0.804], "Il reste 810 m"),
        ("tv.remaining", [0], "Arrivée"),
        ("tv.offscreen", ["Pinot", 23, "+1:20"], "◀ Pinot 23e, +1:20"),
        ("tv.offscreen", ["Pinot", 23, ""], "◀ Pinot 23e"),
    ],
)
def test_the_texts_say_a_figure_as_it_is(name, given, expected):
    assert french(name, *given) == expected


def test_the_sentence_under_the_final_says_where_the_gaps_on_the_line_come_from():
    stage = french("stages")[TOURMALET]

    said = french("note", stage)

    assert said.startswith("Simulation, pas la vraie course.")
    assert "les écarts sur la ligne d'une autre étape de montagne d'un grand tour" in said
    assert "mis en scène" in said


def test_the_result_says_it_is_simulated_and_where_its_gaps_come_from():
    said = french("provenance", french("stages")[TOURMALET])
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    result = screens[screens.index("function result(") : screens.index("const SCREENS")]

    assert said.startswith("Ton scénario est une simulation")
    assert "l'ordre d'arrivée vient du modèle" in said
    assert "les écarts d'une autre étape de montagne d'un grand tour" in said
    assert "texts.provenance(stage)" in result


def test_the_game_does_not_promise_that_no_scenario_comes_back():
    assert "différent" not in french("promise", "10 000")


def test_the_game_never_speaks_of_betting():
    said = " ".join(path.read_text(encoding="utf-8") for path in GAME.glob("*.mjs"))

    assert not re.search(r"\b(miser|misez|mises|parier|pariez|pari)\b", said, re.IGNORECASE)
