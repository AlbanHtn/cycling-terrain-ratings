"""The race page, run on the published tables."""

import json
from pathlib import Path

import polars as pl
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "app/streamlit_app.py"


def page():
    return AppTest.from_file(str(PAGE), default_timeout=60).run()


def test_the_page_opens_on_the_first_mountain_stage_announced_so_before_the_start():
    announced = pl.read_csv(ROOT / "terrain/stage_types_before_start_2019.csv")
    first = announced.filter(
        pl.col("finish_id").str.starts_with("2019-tour-de-france-"),
        pl.col("terrain") == "mountain",
        pl.col("confirmed"),
    )["finish_id"].sort()[0]

    app = page()

    assert not app.exception
    assert app.selectbox(key="finish").value == first
    assert app.selectbox(key="race").value == "Tour de France"


def test_no_chance_of_a_table_is_written_as_zero():
    for table in page().dataframe:
        columns = json.loads(table.proto.columns)
        for name in ("p_win", "p_top10"):
            shown = columns[name]["type_config"]["format"]
            chances = table.value[name].dropna()

            assert shown == "%.3g%%"
            assert chances.max() > 1
            assert all(shown % chance != "0%" for chance in chances)


def test_only_the_second_table_shows_the_result():
    before, after = page().dataframe

    assert not {"place", "gap", "note"} & set(before.value.columns)
    assert {"place", "gap", "note"} <= set(after.value.columns)


def test_changing_season_to_one_without_the_chosen_race_does_not_fail():
    app = page()

    app.selectbox(key="season").set_value(2012).run()
    app.selectbox(key="race").set_value("Tour of Qinghai Lake").run()
    app.selectbox(key="season").set_value(2020).run()

    assert not app.exception
    assert app.selectbox(key="finish").value.startswith("2020-")
    assert len(app.dataframe) == 2


def test_a_one_day_race_is_said_to_be_given_among_finishers():
    app = page()

    app.selectbox(key="season").set_value(2012).run()
    app.selectbox(key="race").set_value("Amstel Gold Race").run()

    assert not app.exception
    assert "Among the riders who finished" in " ".join(e.value for e in app.markdown)
    assert "the rider finishes" in app.info[0].value


def test_the_page_says_that_stage_types_may_have_changed_after_the_race():
    text = " ".join(element.value for element in page().markdown)

    assert "some were changed after the race" in text


def test_the_page_credits_both_sources_and_says_why_2021_is_absent():
    text = " ".join(element.value for element in page().markdown)

    for expected in ("CC BY 4.0", "CC BY-SA 4.0", "10.17632/mkzht8948x", "eval_2021.md"):
        assert expected in text
