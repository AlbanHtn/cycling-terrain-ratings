"""The stage race page, run on the published tables."""

import json
from pathlib import Path

import polars as pl
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "app/streamlit_app.py"
PAGE = "app_pages/stage_race.py"
TOUR = "2019-tour-de-france"


def page(edition=None, season=None):
    app = AppTest.from_file(str(ENTRY), default_timeout=120)
    app.switch_page(PAGE)
    if season:
        app.session_state["stage_season"] = season
    if edition:
        app.session_state["stage_race"] = edition
    return app.run()


@pytest.fixture(scope="module")
def tour():
    return page()


def tables(app):
    return {table.proto.column_order[0]: table for table in app.dataframe}


def text(app):
    return " ".join(element.value for element in app.markdown)


def test_the_page_opens_on_the_2019_tour_after_its_last_stage(tour):
    stages = len(
        pl.read_parquet(ROOT / "app/data/finishes.parquet").filter(pl.col("edition_id") == TOUR)
    )

    assert not tour.exception
    assert tour.selectbox(key="stage_race").value == TOUR
    assert tour.selectbox(key="stage_season").value == 2019
    assert len(tour.select_slider[0].options) == stages
    assert tour.select_slider[0].value == tour.select_slider[0].options[-1]


def test_the_wins_expected_of_the_riders_and_of_the_teams_add_up_to_the_stages_so_far(tour):
    by = tables(tour)
    stages = len(tour.select_slider[0].options)

    assert by["rider"].value["expected"].sum() == pytest.approx(stages)
    assert by["team"].value["expected"].sum() == pytest.approx(stages)
    assert by["rider"].value["real"].sum() == by["team"].value["real"].sum()
    assert len(by["stage"].value) == stages


def test_moving_the_cursor_cuts_the_race_after_that_stage(tour):
    tour.select_slider[0].set_value(tour.select_slider[0].options[4]).run()
    by = tables(tour)

    assert not tour.exception
    assert by["rider"].value["expected"].sum() == pytest.approx(5)
    assert len(by["stage"].value) == 5
    assert by["rider"].value["real"].sum() <= 5


def test_the_tables_show_what_is_expected_beside_what_happened():
    by = tables(page())

    assert list(by["rider"].proto.column_order) == [
        "rider",
        "expected",
        "real",
        "at_least_one",
        "team",
        "best_stage",
        "best_stage_chance",
    ]
    for table in by.values():
        columns = json.loads(table.proto.columns)
        for name in ("at_least_one", "winner_chance", "favourite_chance", "best_stage_chance"):
            if name in columns:
                assert columns[name]["type_config"]["type"] == "number"
                assert columns[name]["type_config"]["format"] == "%.3g%%"


def test_changing_season_to_one_without_the_chosen_race_does_not_fail():
    app = page()

    app.selectbox(key="stage_season").set_value(2012).run()
    app.selectbox(key="stage_season").set_value(2020).run()

    assert not app.exception
    assert app.selectbox(key="stage_race").value.startswith("2020-")


def test_the_page_says_what_the_figures_are_and_what_they_are_not(tour):
    said = text(tour) + " ".join(element.value for element in tour.caption)

    assert "One race proves little" in said
    assert "2019 was scored once" in said
    assert "Nothing is learnt during the race" in said
    assert "From the second stage on" in said
    assert "known only after that stage" in said
    assert "scored were those of the Race page, not these" in said
    assert "top 10" not in said


def test_the_page_credits_both_sources_and_says_why_2021_is_absent(tour):
    said = text(tour)

    for expected in ("CC BY 4.0", "CC BY-SA 4.0", "10.17632/mkzht8948x", "eval_2021.md"):
        assert expected in said


def test_the_race_page_still_opens_first():
    app = AppTest.from_file(str(ENTRY), default_timeout=120).run()

    assert not app.exception
    assert app.selectbox(key="race").value == "Tour de France"
