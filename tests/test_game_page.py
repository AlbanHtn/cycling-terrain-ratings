"""The page of the game, run on the published tables, and the texts it shows."""

import base64
import json
import re
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from node import GAME, answer
from streamlit.testing.v1 import AppTest

from cycling_ratings.catalogue import editions
from cycling_ratings.course import load
from cycling_ratings.game import SHOWCASE, game
from cycling_ratings.places import read_places

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app/data"


def opened(seed=None, lang=None, stage=None, asked=None):
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=60)
    for name, value in (("seed", seed), ("lang", lang), ("stage", stage)):
        if value is not None:
            app.query_params[name] = value
    if asked is not None:
        app.session_state["game"] = {"asked": asked}
    return app.run()


def sent(app):
    (component,) = app.get("bidi_component")
    return json.loads(component.proto.json)


def told(language, name, *given):
    said = answer("texts.mjs", [[f"TEXTS.{language}.{name}", *given]])[0]
    return said.replace("\u00a0", " ") if isinstance(said, str) else said


def french(name, *given):
    return told("fr", name, *given)


def english(name, *given):
    return told("en", name, *given)


@pytest.fixture(scope="module")
def listed():
    """Finish: its edition, without the other stages, and itself, as the page is sent them."""
    return {
        stage["id"]: ({"tour": edition["tour"], "season": edition["season"]}, stage)
        for edition in editions(*load(DATA), read_places(DATA / "places.csv"))
        for stage in edition["stages"]
        if "id" in stage
    }


def described(language, edition, stage):
    said = answer("texts.mjs", [["described", language, edition, stage]])[0]
    return {
        key: value.replace("\u00a0", " ") if isinstance(value, str) else value
        for key, value in said.items()
    }


def test_the_app_opens_on_the_list_of_the_stages_and_no_race():
    app = opened(seed="482913")
    listed = editions(*load(DATA), read_places(DATA / "places.csv"))

    assert not app.exception
    assert sent(app) == {
        "language": "fr",
        "seed": 482913,
        "draws": 10_000,
        "editions": listed,
        "showcase": list(SHOWCASE),
        "turn": 0,
        "game": None,
    }
    assert "stage" not in app.query_params
    assert not app.title


def test_a_race_asked_for_is_sent_and_written_in_the_address():
    stage = "2019-tour-de-france-13"
    app = opened(seed="482913", asked={"stage": stage, "turn": 4})

    assert not app.exception
    assert sent(app)["turn"] == 4
    assert sent(app)["game"] == game(*load(DATA), stage, seed=482913)
    assert app.query_params["stage"] == stage


def test_a_request_that_cannot_be_met_leaves_the_address_alone():
    app = opened(seed="482913", stage="x", asked={"stage": "nowhere", "turn": 1})

    assert not app.exception
    assert sent(app)["game"] is None
    assert app.query_params["stage"] == "x"


def test_an_address_opens_its_stage():
    app = opened(seed="482913", stage="2019-tour-de-france-10")

    assert sent(app)["game"] == game(*load(DATA), "2019-tour-de-france-10", seed=482913)


@pytest.mark.parametrize("stage", ["", "abc", "2019-tour-de-france-01", "²" * 5000])
def test_an_address_that_names_no_stage_opens_the_home_screen(stage):
    app = opened(seed="482913", stage=stage)

    assert not app.exception
    assert sent(app)["game"] is None


def test_a_visit_keeps_its_seed_and_another_visit_has_its_own():
    app = opened()
    first = sent(app)["seed"]

    assert sent(app.run())["seed"] == first
    assert len({first} | {sent(opened())["seed"] for _ in range(4)}) > 1


@pytest.mark.parametrize("asked", ["", "0", "-3", "1000000", "abc", "²", "9" * 5000])
def test_a_seed_that_cannot_be_read_is_replaced(asked):
    app = opened(seed=asked)

    assert not app.exception
    assert 1 <= sent(app)["seed"] <= 999_999


@pytest.mark.parametrize(
    ("asked", "language"), [(None, "fr"), ("fr", "fr"), ("en", "en"), ("EN", "fr"), ("xx", "fr")]
)
def test_a_link_can_ask_for_english(asked, language):
    assert sent(opened(seed="482913", lang=asked))["language"] == language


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
    assert script.startswith("const FONTS = {")
    assert not [line for line in script.splitlines() if line.startswith("import")]
    assert {path.name for path in GAME.glob("*.mjs")} == set(MODULES)


def test_the_typeface_travels_with_the_component(monkeypatch):
    monkeypatch.syspath_prepend(ROOT / "app")
    from game_component import fonts

    said = fonts()

    assert set(said) == {"600", "700"}
    for weight, address in said.items():
        kind, held = address.split(",")
        letters = base64.b64decode(held)
        assert kind == "data:font/woff2;base64"
        assert letters == (GAME / f"fonts/barlow-condensed-{weight}.woff2").read_bytes()
        assert letters.startswith(b"wOF2")
        assert len(letters) < 30_000


def test_the_licence_of_the_typeface_is_beside_it():
    said = (GAME / "fonts/OFL.txt").read_text(encoding="utf-8")

    assert "The Barlow Project Authors" in said
    assert "SIL Open Font License, Version 1.1" in said


def test_the_two_languages_have_the_same_texts():
    french_shape, english_shape = answer("texts.mjs", [["shape", "fr"], ["shape", "en"]])

    assert french_shape == english_shape


def test_each_language_offers_the_other_one():
    assert french("language") == "fr"
    assert english("language") == "en"
    assert french("other") == {"language": "en", "name": "English"}
    assert english("other") == {"language": "fr", "name": "Français"}


TERRAINS = {"mountain": "Montagne", "hilly": "Vallonné", "flat": "Plat"}


@pytest.mark.parametrize(
    ("finish_id", "name", "question", "said_day", "terrain", "lent"),
    [
        (
            "2019-tour-de-france-13",
            "Le Tourmalet",
            "Qui gagne au Tourmalet ?",
            "20 juillet 2019",
            "Montagne",
            "sur une étape de montagne d'un grand tour précédent",
        ),
        (
            "2019-tour-de-france-10",
            "Toulouse",
            "Qui gagne à Toulouse ?",
            "17 juillet 2019",
            "Plat",
            "sur une étape de plat d'un grand tour précédent",
        ),
        (
            "2019-tour-de-france-07",
            "Saint-Étienne",
            "Qui gagne à Saint-Étienne ?",
            "13 juillet 2019",
            "Vallonné",
            "sur une étape vallonnée d'un grand tour précédent",
        ),
    ],
)
def test_the_texts_name_the_stages_of_the_tables(
    listed, finish_id, name, question, said_day, terrain, lent
):
    finish = load(DATA)[0].row(by_predicate=pl.col("finish_id") == finish_id, named=True)
    stage = described("fr", *listed[finish_id])
    day, month, year = stage["day"].split()

    assert stage["name"] == name
    assert stage["question"] == question
    assert stage["race"] == f"{finish['race']} {finish['season']}, étape {finish['stage']}"
    assert stage["terrain"] == TERRAINS[finish["terrain"]] == terrain
    assert stage["day"] == said_day
    assert month == "juillet"
    assert finish["start_date"] <= date(int(year), 7, int(day)) <= finish["end_date"]
    # where the gaps come from is said under the final and in the result
    assert f"Les écarts viennent d'autres coureurs, {lent}." in french("note", stage)
    assert f"les écarts viennent d'autres coureurs, {lent}." in french("provenance", stage)


@pytest.mark.parametrize(
    ("finish_id", "question", "said_day", "terrain", "lent"),
    [
        (
            "2019-tour-de-france-13",
            "Who wins at the Tourmalet?",
            "20 July 2019",
            "mountain",
            "on a mountain stage of an earlier grand tour",
        ),
        (
            "2019-tour-de-france-10",
            "Who wins in Toulouse?",
            "17 July 2019",
            "flat",
            "on a flat stage of an earlier grand tour",
        ),
        (
            "2019-tour-de-france-07",
            "Who wins in Saint-Étienne?",
            "13 July 2019",
            "hilly",
            "on a hilly stage of an earlier grand tour",
        ),
    ],
)
def test_the_english_texts_name_the_stages_of_the_tables(
    listed, finish_id, question, said_day, terrain, lent
):
    finish = load(DATA)[0].row(by_predicate=pl.col("finish_id") == finish_id, named=True)
    stage = described("en", *listed[finish_id])
    day, month, year = stage["day"].split()

    assert stage["name"] == described("fr", *listed[finish_id])["name"]
    assert stage["question"] == question
    assert stage["race"] == f"{finish['season']} {finish['race']}, stage {finish['stage']}"
    assert stage["terrain"].lower() == finish["terrain"] == terrain
    assert stage["day"] == said_day
    assert month == "July"
    assert finish["start_date"] <= date(int(year), 7, int(day)) <= finish["end_date"]
    assert f"The gaps come from other riders, {lent}." in english("note", stage)
    assert f"the gaps come from other riders, {lent}." in english("provenance", stage)


@pytest.mark.parametrize("language", ["fr", "en"])
def test_only_the_races_of_the_home_screen_are_named_by_hand(language):
    assert set(told(language, "named")) == set(SHOWCASE)


GIRO = {"tour": "giro", "season": 2014}
OROPA = {
    "stage": "14",
    "day": "2014-05-24",
    "start": ["Agliè", "Agliè"],
    "finish": ["Oropa", "Oropa"],
    "id": "2014-giro-d-italia-13",
    "terrain": "mountain",
    "riders": 170,
}


def test_any_stage_is_described_in_french():
    assert described("fr", GIRO, OROPA) == {
        "name": "Oropa",
        "question": "Oropa : qui gagne ?",
        "race": "Giro 2014, étape 14",
        "terrain": "Montagne",
        "day": "24 mai 2014",
        "lent": "sur une étape de montagne d'un grand tour précédent",
        "tuned": True,
    }


def test_any_stage_is_described_in_english():
    assert described("en", GIRO, OROPA) == {
        "name": "Oropa",
        "question": "Oropa: who wins?",
        "race": "2014 Giro, stage 14",
        "terrain": "Mountain",
        "day": "24 May 2014",
        "lent": "on a mountain stage of an earlier grand tour",
        "tuned": True,
    }


def test_a_place_has_its_name_in_each_language():
    stage = OROPA | {"finish": ["London", "Londres"]}

    assert described("fr", GIRO, stage)["name"] == "Londres"
    assert described("en", GIRO, stage)["name"] == "London"


@pytest.mark.parametrize(
    ("day", "in_french", "in_english"),
    [
        ("2014-06-01", "1er juin 2014", "1 June 2014"),
        ("2014-08-31", "31 août 2014", "31 August 2014"),
        ("2020-10-21", "21 octobre 2020", "21 October 2020"),
    ],
)
def test_the_day_of_a_stage_is_said_as_it_is_written(day, in_french, in_english):
    stage = OROPA | {"day": day}

    assert described("fr", GIRO, stage)["day"] == in_french
    assert described("en", GIRO, stage)["day"] == in_english


@pytest.mark.parametrize(("season", "tuned"), [(2013, True), (2018, True), (2019, False)])
def test_the_seasons_the_settings_were_chosen_on_are_told_apart(season, tuned):
    assert described("fr", GIRO | {"season": season}, OROPA)["tuned"] is tuned


@pytest.mark.parametrize("language", ["fr", "en"])
def test_every_stage_offered_has_its_texts(listed, language):
    said = answer("texts.mjs", [["described", language, *held] for held in listed.values()])

    assert len(said) == 366
    for stage in said:
        assert all(stage[key] for key in ("name", "question", "race", "terrain", "day", "lent"))
        assert "undefined" not in " ".join(map(str, stage.values()))


@pytest.mark.parametrize(
    ("language", "name", "given", "expected"),
    [
        ("fr", "every", [], "Toutes les étapes"),
        ("en", "every", [], "Every stage"),
        ("fr", "random", [], "Une étape au hasard"),
        ("en", "random", [], "A stage at random"),
        (
            "fr",
            "offered",
            [366, 2013, 2020],
            "366 finals du Tour, du Giro et de la Vuelta, de 2013 à 2020.",
        ),
        (
            "fr",
            "offered",
            [1, 2013, 2020],
            "1 final du Tour, du Giro et de la Vuelta, de 2013 à 2020.",
        ),
        (
            "en",
            "offered",
            [366, 2013, 2020],
            "366 finales of the Tour, the Giro and the Vuelta, 2013 to 2020.",
        ),
        (
            "en",
            "offered",
            [1, 2013, 2020],
            "1 finale of the Tour, the Giro and the Vuelta, 2013 to 2020.",
        ),
        ("fr", "pickStage", [], "Choisis ton étape"),
        ("en", "pickStage", [], "Pick your stage"),
        (
            "fr",
            "absent",
            [8],
            "En gris, 8 étapes à ne pas jouer : contre-la-montre, début de course ou "
            "données incomplètes.",
        ),
        (
            "fr",
            "absent",
            [1],
            "En gris, 1 étape à ne pas jouer : contre-la-montre, début de course ou "
            "données incomplètes.",
        ),
        (
            "en",
            "absent",
            [8],
            "In grey, 8 stages that cannot be played: time trial, start of a race or "
            "incomplete data.",
        ),
        (
            "en",
            "absent",
            [1],
            "In grey, 1 stage that cannot be played: time trial, start of a race or "
            "incomplete data.",
        ),
        ("fr", "loading", [], "Chargement de l'étape…"),
        ("en", "loading", [], "Loading the stage…"),
        ("fr", "silent", [], "Le serveur ne répond pas. Réessaie."),
        ("en", "silent", [], "The server does not answer. Try again."),
        ("fr", "unavailable", [], "Cette étape ne peut pas être jouée."),
        ("en", "unavailable", [], "This stage cannot be played."),
        ("fr", "anotherStage", [], "Une autre étape"),
        ("en", "anotherStage", [], "Another stage"),
        ("fr", "home", [], "Accueil"),
        ("en", "home", [], "Home"),
        (
            "fr",
            "tuned",
            [],
            "Les réglages du modèle ont été choisis sur 2012-2018 : il peut paraître meilleur "
            "qu'il n'est sur cette étape.",
        ),
        (
            "en",
            "tuned",
            [],
            "The settings of the model were chosen on 2012-2018: it may look better than it is "
            "on this stage.",
        ),
        (
            "fr",
            "chancesGiven",
            [],
            "Les chances données par le modèle, à partir des résultats connus avant le départ.",
        ),
        (
            "en",
            "chancesGiven",
            [],
            "The chances the model gave, from the results known before the start.",
        ),
        (
            "fr",
            "restored",
            [2],
            "2 places reconstituées parmi les dix premiers : ces lignes manquent dans le fichier. "
            "Pour chacune, un seul coureur convient ; sa place et son écart sont repris d'une "
            "étape précédente de la course.",
        ),
        (
            "fr",
            "restored",
            [1],
            "1 place reconstituée parmi les dix premiers : cette ligne manque dans le fichier. Un "
            "seul coureur convient ; sa place et son écart sont repris d'une étape précédente de "
            "la course.",
        ),
        (
            "en",
            "restored",
            [2],
            "2 places put back among the first ten: these rows are missing from the file. Only one "
            "rider fits each; their place and gap are those of an earlier stage of the race.",
        ),
        (
            "en",
            "restored",
            [1],
            "1 place put back among the first ten: this row is missing from the file. Only one "
            "rider fits; their place and gap are those of an earlier stage of the race.",
        ),
        (
            "fr",
            "listed",
            ["Montagne", "24 mai", "Agliè"],
            "Montagne, 24 mai. Départ : Agliè",
        ),
        ("en", "listed", ["Mountain", "24 May", "Agliè"], "Mountain, 24 May. Start: Agliè"),
    ],
)
def test_the_texts_around_the_list_of_the_stages(language, name, given, expected):
    assert told(language, name, *given) == expected


@pytest.mark.parametrize(
    ("language", "said"),
    [("fr", "Montagne, 1er juin. Départ : Anvers"), ("en", "Mountain, 1 June. Start: Antwerp")],
)
def test_a_line_of_the_list_gives_the_terrain_the_day_and_the_start(language, said):
    stage = OROPA | {"day": "2014-06-01", "start": ["Antwerp", "Anvers"]}

    line = answer("texts.mjs", [["lineOf", language, stage]])[0]
    assert line.replace("\u00a0", " ") == said


def screen(name, following):
    """The code of one screen of the game."""
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    return screens[screens.index(f"function {name}(") : screens.index(f"function {following}(")]


def test_the_home_screen_leads_to_every_stage_under_the_three_cards():
    home = screen("home", "stages")

    after = [home.index(sign) for sign in ('class: "cards"', "texts.every", "texts.random")]
    assert after == sorted(after)
    assert home.index("texts.random") < home.index("texts.offered(") < home.index("footer(")


def test_the_list_of_the_stages_is_a_screen_of_its_own():
    page = (GAME / "game.html").read_text(encoding="utf-8")
    stages = screen("stages", "choice")

    assert 'data-screen="stages"' in page
    assert "texts.absent(" in stages and "lineOf(" in stages
    # the ribbon says nothing that the lines do not
    assert '"aria-hidden": "true"' in stages


def test_what_is_awaited_is_seen_and_heard():
    page = (GAME / "game.html").read_text(encoding="utf-8")
    texts = answer("texts.mjs", [["TEXTS.fr.loading"], ["TEXTS.fr.silent"]])

    assert re.search(r'<p[^>]*class="notice"[^>]*aria-hidden="true"', page)
    assert all(texts)


def test_the_result_leads_to_another_stage_and_says_what_to_know_of_this_one():
    result = screen("result", "about")

    assert "texts.anotherStage" in result and "texts.home" in result
    assert "game.real" in result and "texts.restored(" in result
    assert "stage.tuned" in result and "texts.tuned" in result


@pytest.mark.parametrize("language", ["fr", "en"])
def test_the_grand_tours_are_named(language):
    assert told(language, "tours") == {
        "tour": "Tour de France",
        "giro": "Giro",
        "vuelta": "Vuelta",
    }


@pytest.mark.parametrize(
    ("language", "verdict"),
    [("fr", "ne le jugent pas"), ("en", "are no test of it")],
)
def test_the_third_answer_says_which_seasons_made_the_model(language, verdict):
    _, said = told(language, "about")[2]

    assert "2012-2018" in said and "2019" in said
    assert verdict in said


@pytest.mark.parametrize(
    ("language", "towns"),
    [("fr", "villes de départ et d'arrivée"), ("en", "start and finish towns")],
)
def test_the_credits_say_the_towns_come_from_wikipedia(language, towns):
    (line,) = [line for line in told(language, "credits") if "wikipedia.org" in str(line)]

    assert towns in line[0]


@pytest.mark.parametrize(
    ("language", "independent"),
    [
        ("fr", "sans lien avec les organisateurs"),
        ("en", "not affiliated with the organisers"),
    ],
)
def test_the_credits_are_in_the_game(language, independent):
    said = json.dumps(
        [told(language, "independent"), told(language, "credits")], ensure_ascii=False
    )

    for expected in (
        independent,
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
        ("outcome", ["Pinot", 1], "Dans ce scénario, Pinot gagne !"),
        ("outcome", ["Pinot", 12], "Dans ce scénario, Pinot finit 12e"),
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
            "Mais, selon lui, tous les coureurs à moins de 1 chance sur 100 réunis gagneraient "
            "environ 24 fois sur 100.",
        ),
        (
            "given",
            ["Ewan", 12],
            "Avant le départ, le modèle donnait à Ewan 12 chances sur 100.",
        ),
        (
            "given",
            ["T. De Gendt", 0],
            "Avant le départ, le modèle donnait à T. De Gendt moins de 1 chance sur 100.",
        ),
        ("tableGap", [{"place": 1, "seconds": 0}], ""),
        ("tableGap", [{"place": 2, "seconds": 0}], "+0:00"),
        ("tableGap", [{"place": 9, "seconds": 65}], "+1:05"),
        ("tableGap", [{"place": 40, "seconds": None}], ""),
        ("tableGap", [{"place": None, "seconds": None}], "non classé"),
        ("gap", [{"place": 1, "seconds": 0}], ""),
        ("gap", [{"place": 2, "seconds": 0}], "même temps"),
        ("gap", [{"place": 9, "seconds": 65}], "+1:05"),
        ("gap", [{"place": 40, "seconds": None}], ""),
        ("gap", [{"place": None, "seconds": None}], "non classé"),
        ("replay", ["Toulouse", 482913, 3], "Toulouse, partie 482913, scénario 3"),
        ("watching", ["Pinot", 1], "Pinot, le dernier kilomètre"),
        ("watching", ["Pinot", 5], "Pinot, les 5 derniers kilomètres"),
        ("tv.remaining", [4.24], "Il reste 4,2 km"),
        ("tv.remaining", [0.804], "Il reste 810 m"),
        ("tv.remaining", [0], "Arrivée"),
        ("enlarge", ["Hélicoptère"], "Agrandir : Hélicoptère"),
        ("view", ["Carte"], "Carte du final simulé"),
        ("tv.mark", [2.0000000000000004], "2 km"),
        ("tv.mark", [0.6000000000000001], "600 m"),
        ("tv.offscreen", ["Pinot", 23, "+1:20"], "◀ Pinot 23e, +1:20"),
        ("tv.offscreen", ["Pinot", 23, ""], "◀ Pinot 23e"),
    ],
)
def test_the_texts_say_a_figure_as_it_is(name, given, expected):
    assert french(name, *given) == expected


@pytest.mark.parametrize(
    ("name", "given", "expected"),
    [
        ("number", [10000], "10,000"),
        ("chance", [0], "less than 1 chance in 100"),
        ("chance", [1], "1 chance in 100"),
        ("chance", [7], "7 chances in 100"),
        ("outcome", ["Pinot", 1], "In this scenario, Pinot wins!"),
        (
            "wouldWin",
            ["Pinot", 7],
            "According to the model, if this were raced 100 times, Pinot would win about 7 times",
        ),
        (
            "wouldWin",
            ["Bak", 1],
            "According to the model, if this were raced 100 times, Bak would win about once",
        ),
        (
            "wouldWin",
            ["Bak", 0],
            "According to the model, if this were raced 100 times, Bak would win less than once",
        ),
        (
            "surprise",
            ["Bak", 24],
            "Surprise: the model gave Bak less than 1 chance in 100. "
            "But by its own count, all the riders given less than 1 in 100, taken together, "
            "would win about 24 times out of 100.",
        ),
        ("given", ["Ewan", 12], "Before the start, the model gave Ewan 12 chances in 100."),
        (
            "given",
            ["T. De Gendt", 0],
            "Before the start, the model gave T. De Gendt less than 1 chance in 100.",
        ),
        ("tableGap", [{"place": 1, "seconds": 0}], ""),
        ("tableGap", [{"place": 2, "seconds": 0}], "+0:00"),
        ("tableGap", [{"place": 9, "seconds": 65}], "+1:05"),
        ("tableGap", [{"place": None, "seconds": None}], "not classified"),
        ("gap", [{"place": 2, "seconds": 0}], "same time"),
        ("gap", [{"place": 9, "seconds": 65}], "+1:05"),
        ("gap", [{"place": 40, "seconds": None}], ""),
        ("gap", [{"place": None, "seconds": None}], "not classified"),
        ("replay", ["Toulouse", 482913, 3], "Toulouse, game 482913, scenario 3"),
        ("watching", ["Pinot", 1], "Pinot, the last kilometre"),
        ("watching", ["Pinot", 5], "Pinot, the last 5 kilometres"),
        ("tv.remaining", [4.24], "4.2 km to go"),
        ("tv.remaining", [0.804], "810 m to go"),
        ("tv.remaining", [0], "Finish"),
        ("enlarge", ["Helicopter"], "Enlarge: Helicopter"),
        ("view", ["Map"], "Map of the simulated finale"),
        ("tv.mark", [2.0000000000000004], "2 km"),
        ("tv.mark", [0.6000000000000001], "600 m"),
        ("tv.offscreen", ["Pinot", 23, "+1:20"], "◀ Pinot 23rd, +1:20"),
        ("tv.offscreen", ["Pinot", 12, ""], "◀ Pinot 12th"),
    ],
)
def test_the_english_texts_say_a_figure_as_it_is(name, given, expected):
    assert english(name, *given) == expected


@pytest.mark.parametrize(
    ("place", "said"),
    [
        (2, "2nd"),
        (3, "3rd"),
        (4, "4th"),
        (11, "11th"),
        (12, "12th"),
        (13, "13th"),
        (21, "21st"),
        (22, "22nd"),
        (101, "101st"),
        (111, "111th"),
        (123, "123rd"),
    ],
)
def test_a_place_in_english(place, said):
    assert english("outcome", "Pinot", place) == f"In this scenario, Pinot finishes {said}"


def test_the_sentence_under_the_final_says_what_is_simulated_and_what_is_staged(listed):
    for finish_id in SHOWCASE:
        said = french("note", described("fr", *listed[finish_id]))

        assert said.startswith("Simulation, pas la vraie course.")
        assert "L'ordre est tiré au sort selon les chances du modèle." in said
        assert said.endswith("Tout le reste est mis en scène.")
    for finish_id in SHOWCASE:
        said = english("note", described("en", *listed[finish_id]))

        assert said.startswith("A simulation, not the real race.")
        assert "The order is drawn at random from the model's chances." in said
        assert said.endswith("Everything else is staged.")


def test_the_result_says_it_is_simulated(listed):
    said = french("provenance", described("fr", *listed["2019-tour-de-france-07"]))
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    result = screens[screens.index("function result(") : screens.index("const SCREENS")]

    assert said.startswith("Ton scénario est une simulation")
    assert "l'ordre est tiré au sort selon les chances du modèle" in said
    assert "texts.provenance(stage)" in result
    assert "texts.given(" in result


def test_the_home_screen_says_what_the_project_shows():
    assert french("claim") == (
        "Un modèle qui tient compte du terrain prévoit mieux les étapes que les points marqués "
        "sur 12 mois, sauf sur les étapes vallonnées, et je montre où ça casse."
    )
    assert english("claim") == (
        "A model that accounts for terrain forecasts stages better than points scored over the "
        "last 12 months, except on hilly stages, and I show where it breaks."
    )


def test_the_game_does_not_promise_that_no_scenario_comes_back():
    assert "différent" not in french("promise", "10 000")


def test_the_game_never_speaks_of_betting():
    said = " ".join(path.read_text(encoding="utf-8") for path in GAME.glob("*.mjs"))

    assert not re.search(r"\b(miser|misez|mises|parier|pariez|pari)\b", said, re.IGNORECASE)
    assert not re.search(r"\b(bet|bets|betting|wager|gamble)\b", said, re.IGNORECASE)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["2 km", "Pinot", 3, "+0:12"], "Il reste 2 km. Pinot 3e, +0:12."),
        (["800 m", "Pinot", 2, "même temps"], "Il reste 800 m. Pinot 2e, même temps."),
        (["2 km", "Pinot", 1, ""], "Il reste 2 km. Pinot 1er."),
    ],
)
def test_the_final_is_said_to_a_screen_reader_in_french(given, expected):
    assert french("heard", *given) == expected


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["2 km", "Pinot", 3, "+0:12"], "2 km to go. Pinot 3rd, +0:12."),
        (["800 m", "Pinot", 12, "same time"], "800 m to go. Pinot 12th, same time."),
        (["2 km", "Pinot", 1, ""], "2 km to go. Pinot 1st."),
    ],
)
def test_the_final_is_said_to_a_screen_reader_in_english(given, expected):
    assert english("heard", *given) == expected


def test_what_only_a_screen_reader_needs_is_written_in_both_languages():
    assert (french("yours"), french("hundred")) == ("ton coureur", "Sur 100 courses simulées")
    assert (english("yours"), english("hundred")) == ("your rider", "Out of 100 simulated races")


def test_the_final_is_announced_in_a_place_a_screen_reader_watches():
    page = (GAME / "game.html").read_text(encoding="utf-8")
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    style = (GAME / "game.css").read_text(encoding="utf-8")

    assert re.search(r'<p[^>]*class="unseen"[^>]*role="status"', page)
    assert page.index('role="status"') < page.index("data-screen")
    assert "announced(" in screens and "texts.heard(" in screens
    assert 'role: "img"' in screens and "aria-describedby" in screens
    # what is hidden from the eye is not removed from the page
    assert re.search(r"\.unseen\s*{[^}]*clip-path", style)
    assert not re.search(r"thead\s*{\s*display:\s*none", style)


def test_the_tables_and_the_dots_are_named_and_the_rider_chosen_is_not_only_yellow():
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    finish = screens[screens.index("function finish(") : screens.index("function result(")]
    hundred = screens[screens.index("function hundred(") : screens.index("function finish(")]

    assert '"aria-label": heading' in finish
    assert "texts.yours" in finish and "unseen" in finish
    assert "texts.hundred" in hundred


@pytest.mark.parametrize("language", ["fr", "en"])
def test_the_page_that_explains_the_model_leads_to_the_three_pages_of_the_app(language):
    pages = answer("texts.mjs", [[f"TEXTS.{language}.pages"]])[0]

    assert [name for name, _ in pages] == ["Race", "Stage race", "Reliability"]
    for _, address in pages:
        stem = address.removeprefix("https://cycling-terrain-ratings.streamlit.app/")
        assert (ROOT / f"app/app_pages/{stem}.py").exists()


@pytest.mark.parametrize(
    ("language", "speed", "foot"),
    [("fr", "vitesse supposée", "pied de la route"), ("en", "assumed speed", "foot of the road")],
)
def test_the_last_answer_says_what_the_sentence_under_the_final_no_longer_says(
    language, speed, foot
):
    about = answer("texts.mjs", [[f"TEXTS.{language}.about"]])[0]

    assert len(about) == 5
    assert speed in about[-1][1] and foot in about[-1][1]


@pytest.mark.parametrize("language", ["fr", "en"])
def test_no_answer_about_the_model_is_longer_than_seventy_words(language):
    for _, said in answer("texts.mjs", [[f"TEXTS.{language}.about"]])[0]:
        assert len(said.split()) <= 70


def test_the_page_that_explains_the_model_is_one_click_from_the_home_screen_and_the_result():
    screens = (GAME / "game.mjs").read_text(encoding="utf-8")
    home = screens[screens.index("function home(") : screens.index("function choice(")]
    result = screens[screens.index("function result(") : screens.index("function about(")]
    about = screens[screens.index("function about(") : screens.index("const SCREENS")]

    assert home.count("understand(play)") == 1 and "understand(play)" in result
    assert home.index("texts.claim") < home.index("understand(play)") < home.index('class: "cards"')
    assert "texts.back" in about and "play.from" in screens
    assert 'target: "_blank"' in about
