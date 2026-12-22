"""The race page, run on the published tables."""

import json
import subprocess
import sys
from pathlib import Path

import polars as pl
import pytest
from streamlit.testing.v1 import AppTest

from cycling_ratings.course import load, notices
from cycling_ratings.finish_line import road
from cycling_ratings.forecast_views import draw_view, field, field_view, figures

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "app/streamlit_app.py"
RACE = "app_pages/course.py"


def page():
    return AppTest.from_file(str(PAGE), default_timeout=60).switch_page(RACE).run()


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


def test_the_tables_show_the_chances_as_bars_near_the_rider_and_no_team_at_first():
    before, after = page().dataframe

    assert list(before.proto.column_order) == ["rider", "p_win", "p_top10", "median_place"]
    assert list(after.proto.column_order) == [
        "place",
        "rider",
        "p_win",
        "gap",
        "p_top10",
        "forecast_rank",
        "median_place",
        "note",
    ]
    assert "team" in after.value.columns
    for table in (before, after):
        columns = json.loads(table.proto.columns)
        assert [columns[name]["type_config"]["type"] for name in ("p_win", "p_top10")] == [
            "progress",
            "progress",
        ]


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


def test_the_page_says_that_stage_types_may_have_changed_after_the_race():
    text = " ".join(element.value for element in page().markdown)

    assert "some were changed after the race" in text


def test_the_page_credits_both_sources_and_says_why_2021_is_absent():
    text = " ".join(element.value for element in page().markdown)

    for expected in ("CC BY 4.0", "CC BY-SA 4.0", "10.17632/mkzht8948x", "eval_2021.md"):
        assert expected in text


def chosen(season, race, finish_id, view=None):
    # chosen before the first run: after a season change the harness keeps the old finish
    app = AppTest.from_file(str(PAGE), default_timeout=60).switch_page(RACE)
    if view:
        app.session_state["view"] = view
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


STAGE = (2019, "Tour de France", "2019-tour-de-france-12")


def drawing(app):
    (component,) = app.get("bidi_component")
    return json.loads(component.proto.json)


def published():
    return load(ROOT / "app/data")[1]


def test_the_page_opens_on_the_observed_finish():
    assert drawing(page())["view"] == "observed"


def test_the_model_view_is_given_the_forecast_only():
    app = chosen(*STAGE, view="Model")

    assert not app.exception
    assert drawing(app) == field_view(published(), STAGE[2])


def test_the_draw_starts_at_seed_1_and_a_new_draw_adds_1():
    app = chosen(*STAGE, view="Simulated")
    first = drawing(app)

    app.button(key="new_draw").click().run()

    assert first == draw_view(published(), STAGE[2], 1)
    assert app.number_input(key="seed").value == 2
    assert drawing(app) == draw_view(published(), STAGE[2], 2)


def test_the_seed_is_kept_when_the_view_changes():
    app = chosen(*STAGE, view="Simulated")
    app.number_input(key="seed").set_value(7).run()

    app.session_state["view"] = "Model"
    app.run()
    app.session_state["view"] = "Simulated"
    app.run()

    assert app.number_input(key="seed").value == 7


def test_another_finish_starts_at_seed_1_again():
    app = chosen(*STAGE, view="Simulated")
    app.button(key="new_draw").click().run()

    app.selectbox(key="finish").set_value("2019-tour-de-france-11").run()

    assert app.number_input(key="seed").value == 1
    assert drawing(app) == draw_view(published(), "2019-tour-de-france-11", 1)


def test_the_captions_say_no_more_than_what_is_drawn():
    model = chosen(*STAGE, view="Model")
    draws = chosen(*STAGE, view="Simulated")
    draws.toggle(key="places").set_value(True).run()

    assert "The axis is the order of the forecast, not a time" in " ".join(captions(model))
    assert "the favourite comes first in fewer draws" in " ".join(captions(draws))
    assert "come from other draws" in " ".join(captions(draws))


def test_the_places_of_the_draws_are_first_those_of_the_favourite():
    app = chosen(*STAGE, view="Simulated")

    app.toggle(key="places").set_value(True).run()

    assert not app.exception
    favourite = field(published(), STAGE[2])["rider_id"][0]
    assert app.selectbox(key=f"rider-{STAGE[2]}").value == favourite
    (table,) = app.table
    assert table.value["Figure"].tolist()[0] == "Chance to win"


def test_a_finish_with_too_few_gaps_still_draws_the_forecast():
    app = chosen(2017, "Santos Tour Down Under", "2017-santos-tour-down-under-04", view="Model")

    assert not app.exception
    assert drawing(app)["view"] == "model"


def captions(app):
    return [element.value for element in app.caption]


@pytest.mark.parametrize("view", ["Model", "Simulated", "Observed"])
def test_every_view_says_once_when_chances_are_given_that_the_rider_finishes(view):
    one_day = chosen(2012, "Amstel Gold Race", "2012-amstel-gold-race", view=view)
    later = chosen(*STAGE, view=view)

    def times(app):
        said = "among the riders who finished, a field known only after the start"
        return " ".join(captions(app)).count(said)

    assert times(one_day) == 1
    assert times(later) == 0


def assert_figures_shown(app, view, seed=1):
    # the name is written as a text, which a phone wraps, and the figures beside it as metrics
    (label, name), *numbers = figures(published(), STAGE[2], view, seed)

    written = [element.value for element in app.markdown]
    assert written[written.index(f"#### {name}") - 1] == f":small[{label}]"
    assert [(element.label, element.value) for element in app.metric] == numbers


@pytest.mark.parametrize("view", ["Model", "Simulated", "Observed"])
def test_the_key_figures_are_those_of_the_view(view):
    assert_figures_shown(chosen(*STAGE, view=view), view)


def test_the_key_figures_follow_a_new_draw():
    app = chosen(*STAGE, view="Simulated")

    app.button(key="new_draw").click().run()

    assert_figures_shown(app, "Simulated", seed=2)


def written_above_the_drawing(app):
    elements = list(app.main)
    drawing_at = [element.type for element in elements].index("bidi_component")
    return " ".join(e.value for e in elements[:drawing_at] if e.type == "caption")


@pytest.mark.parametrize(
    ("finish", "line"),
    [
        (STAGE, "2019 was scored once, and it also chose the model."),
        (
            (2012, "Amstel Gold Race", "2012-amstel-gold-race"),
            "In sample: these forecasts are not a test of the model.",
        ),
    ],
)
def test_what_a_season_is_worth_is_written_above_the_drawing(finish, line):
    assert line in written_above_the_drawing(chosen(*finish))


def test_the_road_says_which_riders_it_names():
    said = caption_under_the_road(page())

    assert "Names are the winner and, where they are on the road," in said


def test_the_whole_of_the_notices_of_a_finish_is_folded():
    app = chosen(*STAGE)
    finish = load(ROOT / "app/data")[0].row(
        by_predicate=pl.col("finish_id") == STAGE[2], named=True
    )
    (about,) = app.expander
    folded = " ".join(element.value for element in about.markdown)

    assert about.label == "About these figures"
    assert f"{finish['field_size']} riders in the field of the forecast" in folded
    assert all(said in folded for said in notices(finish))
