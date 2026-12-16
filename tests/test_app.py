"""The race page, run on the published tables."""

import json
import subprocess
import sys
from pathlib import Path

import polars as pl
from streamlit.testing.v1 import AppTest

from cycling_ratings.course import load
from cycling_ratings.finish_line import road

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


def chosen(season, race, finish_id):
    # chosen before the first run: after a season change the harness keeps the old finish
    app = AppTest.from_file(str(PAGE), default_timeout=60)
    app.session_state["season"] = season
    app.session_state["race"] = race
    app.session_state["finish"] = finish_id
    app.run()
    assert app.selectbox(key="finish").value == finish_id
    return app


def markdown(app):
    return " ".join(element.value for element in app.markdown)


def test_the_road_is_given_the_finish_line_of_the_chosen_finish():
    app = chosen(2019, "Tour de France", "2019-tour-de-france-12")

    (component,) = app.get("bidi_component")
    _, riders = load(ROOT / "app/data")

    assert not app.exception
    assert json.loads(component.proto.json) == road(riders, "2019-tour-de-france-12")


def test_the_riders_apart_are_listed_under_the_road():
    app = chosen(2019, "Tour de France", "2019-tour-de-france-01")

    assert "6 riders of this finish are listed apart" in markdown(app)
    (table,) = app.table
    assert table.value.columns.tolist() == ["place", "rider", "team", "why"]
    assert len(table.value) == 6


def test_a_finish_with_too_few_gaps_draws_no_road_and_says_so():
    app = chosen(2017, "Santos Tour Down Under", "2017-santos-tour-down-under-04")

    assert not app.exception
    assert not app.get("bidi_component")
    assert "No road is drawn" in markdown(app)


def test_the_page_gives_the_share_of_times_that_contradict_the_ranking():
    assert "0.5% of the times contradict the ranking" in markdown(page())


def caption_under_the_road(app):
    (said,) = [c.value for c in app.caption if c.value.startswith("Distance on this road")]
    return said


def test_the_break_of_the_axis_is_spoken_of_only_under_a_broken_road():
    broken = caption_under_the_road(chosen(2019, "Tour de France", "2019-tour-de-france-12"))
    whole = caption_under_the_road(chosen(2019, "Tour de France", "2019-tour-de-france-01"))

    assert "axis is broken" in broken
    assert "axis is broken" not in whole


def test_the_page_says_that_a_large_group_extends_behind_its_mark():
    assert "A large group extends behind its mark" in caption_under_the_road(page())


def test_the_page_runs_in_a_process_that_does_not_have_its_folder_on_the_path(tmp_path):
    # a process started by a pool after a page test runs the page again, without the server
    run = subprocess.run(
        [sys.executable, "-c", f"import runpy; runpy.run_path({str(PAGE)!r})"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert run.returncode == 0, run.stderr[-2000:]
