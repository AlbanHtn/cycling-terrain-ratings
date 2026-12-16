"""The race page, run on the published tables."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

PAGE = Path(__file__).resolve().parents[1] / "app/streamlit_app.py"


def page():
    return AppTest.from_file(str(PAGE), default_timeout=60).run()


def test_the_page_opens_on_the_first_mountain_stage_of_the_2019_tour():
    app = page()

    assert not app.exception
    assert app.selectbox(key="finish").value == "2019-tour-de-france-05"
    assert app.selectbox(key="race").value == "Tour de France"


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


def test_the_page_credits_both_sources_and_says_why_2021_is_absent():
    text = " ".join(element.value for element in page().markdown)

    for expected in ("CC BY 4.0", "CC BY-SA 4.0", "10.17632/mkzht8948x", "eval_2021.md"):
        assert expected in text
