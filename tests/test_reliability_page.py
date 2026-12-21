"""The reliability page, run on the published tables and read against the reports."""

import re
from pathlib import Path

import polars as pl
import pytest
from report_cells import rows, section, text
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "app/streamlit_app.py"
PAGE = "app_pages/reliability.py"
REPORT = "reports/eval_2021.md"
GROUP = "Stages with an earlier stage"
ONE_DAY = "One-day races and first stages"
NUMBER = r"[+-]?\d+(?:\.\d+)?"


@pytest.fixture(scope="module")
def page():
    app = AppTest.from_file(str(ENTRY), default_timeout=120)
    app.switch_page(PAGE)
    return app.run()


def said(app):
    parts = [element.value for element in app.markdown] + [element.value for element in app.caption]
    return " ".join(" ".join(parts).split())


def table_of(report, heading):
    table = rows(section(report, heading))
    return [dict(zip(table[0], row, strict=True)) for row in table[2:]]


def by_model(heading):
    return {row["Model"]: row for row in table_of(REPORT, heading)}


def gap(heading, model):
    """Log loss and Brier, each as the report writes the difference and its interval."""
    pattern = (
        rf"- {model} minus reference: log loss ({NUMBER}) \(95% interval ({NUMBER}) to "
        rf"({NUMBER})\), Brier ({NUMBER}) \(95% interval ({NUMBER}) to ({NUMBER})\)"
    )
    found = re.search(pattern, section(REPORT, heading)).groups()
    return found[:3], found[3:]


def band(report, model, group, probability):
    for row in table_of(report, f"### Calibration of the top 10, {model}"):
        if row["Group"] == group and row["Probability"] == probability:
            return row
    raise AssertionError((report, model, group, probability))


def test_the_page_opens_without_error_and_the_race_page_still_opens_first(page):
    first = AppTest.from_file(str(ENTRY), default_timeout=120).run()

    assert not page.exception
    assert not first.exception
    assert first.selectbox(key="race").value == "Tour de France"


def test_the_four_limits_come_first_and_the_fifth_is_folded(page):
    main = list(page.main)
    first = next(
        i
        for i, element in enumerate(main)
        if element.type == "markdown" and "One season" in element.value
    )

    assert not {"dataframe", "echarts_chart"} & {element.type for element in main[:first]}
    limits = main[first].value
    for title in (
        "One season, and a partial one",
        "On hilly stages",
        "Favourites are over-estimated",
        "One-day races are not judged",
    ):
        assert title in limits
    assert "Nothing is claimed" not in limits
    folded = next(expander for expander in page.expander if expander.label == "More limits")
    assert "Nothing is claimed" in " ".join(markdown.value for markdown in folded.markdown)


def test_the_first_limit_gives_the_scored_finishes_and_the_last_date_of_the_file(page):
    scored = {row["Group"]: row["Scored"] for row in table_of(REPORT, "## Finishes")}
    limit = said(page)

    assert f"{scored[GROUP]} stages with an earlier stage" in limit
    assert f"{scored[ONE_DAY]} one-day races and first stages" in limit
    assert "2021-09-21" in text(REPORT)
    assert "ends on 21 September 2021" in limit
    assert "for a reason not established" in limit
    assert "public before the choices were fixed" in limit


def test_the_hilly_limit_gives_the_log_loss_of_the_report(page):
    row = next(
        row
        for row in table_of(REPORT, "## By terrain class")
        if (row["Group"], row["Class"]) == (GROUP, "hilly")
    )

    assert (
        f"the {row['Finishes']} hilly stages: {row['Log loss, plackett_luce']} for "
        f"Plackett-Luce, {row['Log loss, reference']} for the points ranking"
    ) in said(page)


def test_the_favourites_limit_gives_the_top_band_of_three_tables(page):
    top = "0.70 to 1.00"
    stages = band(REPORT, "plackett_luce", GROUP, top)
    one_day = band(REPORT, "plackett_luce", ONE_DAY, top)
    tuned = band("reports/eval_2019.md", "plackett_luce", GROUP, top)
    shown = said(page)

    assert (
        f"there {float(stages['Share observed']):.1%} of the time for a mean of "
        f"{stages['Mean probability']} ({stages['Riders']} riders, 2021)"
    ) in shown
    assert (
        f"{float(one_day['Share observed']):.1%} for {one_day['Mean probability']} among" in shown
    )
    assert f"{float(tuned['Share observed']):.1%} for {tuned['Mean probability']} in 2019" in shown
    assert "no interval" in shown


def test_the_one_day_limit_gives_the_differences_of_the_report(page):
    loss, brier = gap(f"## {ONE_DAY}", "plackett_luce")
    scored = {row["Group"]: row["Scored"] for row in table_of(REPORT, "## Finishes")}
    shown = said(page)

    assert f"these {scored[ONE_DAY]} finishes give" in shown
    assert f"{loss[0]} ({loss[1]} to {loss[2]})" in shown
    assert f"{brier[0]} ({brier[1]} to {brier[2]})" in shown
    assert "neither show nor refute" in shown


def test_the_table_of_the_models_is_the_one_of_the_report(page):
    shown = next(table for table in page.dataframe if "model" in table.value.columns)
    wanted = by_model(f"## {GROUP}")
    names = {
        "floor": "Uniform floor",
        "reference": "Points ranking",
        "elo": "Elo",
        "elo_terrain": "Elo by terrain",
        "plackett_luce": "Plackett-Luce",
    }

    assert shown.value["model"].tolist() == list(names.values())
    for key, label in names.items():
        line = shown.value[shown.value["model"] == label].iloc[0]
        assert f"{line['log_loss']:.4f}" == wanted[key]["Log loss of the winner"]
        assert f"{line['brier']:.4f}" == wanted[key]["Brier, top 10"]
        assert f"{line['slope']:.2f}" == wanted[key]["Calibration slope"].split(" ")[0]


def test_the_criteria_are_read_from_the_report_with_their_bounds(page):
    criteria = {row["Criterion"]: row for row in table_of(REPORT, "## Criteria")}
    loss, brier = gap(f"## {GROUP}", "plackett_luce")
    slope = criteria["C4"]["Figure (95% interval)"]
    shown = said(page)

    assert "C3 is met" in text(REPORT)
    assert "C4 is met" in text(REPORT)
    assert criteria["C3"]["Stages"] == criteria["C4"]["Stages"]
    assert f"{loss[0]} ({loss[1]} to {loss[2]})" in shown
    assert f"{brier[0]} ({brier[1]} to {brier[2]})" in shown
    assert slope in shown
    assert criteria["C4"]["Rule"] in shown
    assert "C3 met" in shown
    assert "C4 met" in shown


def test_the_page_says_2021_was_scored_once_above_the_table(page):
    first_table = next(i for i, element in enumerate(page.main) if element.type == "dataframe")
    before = " ".join(
        element.value for element in list(page.main)[:first_table] if hasattr(element, "value")
    )

    assert "scored once" in before


def test_the_reference_is_said_to_be_a_points_ranking_and_not_an_expert(page):
    assert "not an expert" in said(page)


def test_the_calibration_chart_draws_two_models_and_the_diagonal_from_the_report(page):
    chart = page.echarts_chart[0]
    source = next(iter(chart.datasets.values()))

    assert chart.alt
    assert set(source["model"]) == {"Plackett-Luce", "Points ranking"}
    for model, key in (("Plackett-Luce", "plackett_luce"), ("Points ranking", "reference")):
        drawn = source[source["model"] == model]
        wanted = [
            row
            for row in table_of(REPORT, f"### Calibration of the top 10, {key}")
            if row["Group"] == GROUP
        ]
        assert drawn["band"].tolist() == [row["Probability"] for row in wanted]
        assert [f"{x:.3f}" for x in drawn["mean"]] == [row["Mean probability"] for row in wanted]
        assert [f"{x:.3f}" for x in drawn["observed"]] == [row["Share observed"] for row in wanted]
        assert drawn["riders"].tolist() == [int(row["Riders"]) for row in wanted]
    assert any(series.get("name") == "Given = observed" for series in chart.spec["series"])


def test_the_calibration_table_is_in_a_second_tab(page):
    assert [tab.label for tab in page.tabs][:2] == ["Chart", "Table"]
    shown = next(
        table
        for table in page.dataframe
        if "model" in table.value.columns and "band" in table.value
    )
    assert len(shown.value) == len(page.echarts_chart[0].datasets.popitem()[1])


def test_more_limits_gives_the_gain_held_by_the_elo_by_terrain_and_the_second_tier(page):
    folded = " ".join(
        markdown.value
        for expander in page.expander
        if expander.label == "More limits"
        for markdown in expander.markdown
    )
    elo = gap(f"## {GROUP}", "elo_terrain")[0][0]
    full = gap(f"## {GROUP}", "plackett_luce")[0][0]
    second = next(row for row in table_of(REPORT, "## Tiers") if row["Tier"] == "second")

    assert f"{elo} of the {full}" in " ".join(folded.split())
    assert second["Against elo_terrain"] in folded


def test_the_legend_gives_the_slopes_and_their_intervals_of_the_report(page):
    wanted = by_model(f"## {GROUP}")
    shown = said(page)

    for key, label in (
        ("reference", "Points ranking"),
        ("elo", "Elo"),
        ("elo_terrain", "Elo by terrain"),
        ("plackett_luce", "Plackett-Luce"),
    ):
        assert f"{label} {wanted[key]['Calibration slope']}" in shown


def test_the_gain_over_the_elo_by_terrain_is_given_whole_and_in_the_second_tier(page):
    table = rows(section(REPORT, "## Ablation and lines beside"))
    whole = next(
        row
        for row in table[2:]
        if row[:3] == ["all finishes", "184", "plackett_luce minus elo_terrain"]
    )
    second = next(row for row in table_of(REPORT, "## Tiers") if row["Tier"] == "second")
    folded = " ".join(
        markdown.value
        for expander in page.expander
        if expander.label == "More limits"
        for markdown in expander.markdown
    )
    folded = " ".join(folded.split())

    assert f"the gain of Plackett-Luce is {whole[3]} on all the stages" in folded
    assert (
        f"{second['Against elo_terrain']} on the {second['Stages']} stages of the second tier"
        in folded
    )


def test_the_page_says_how_plackett_luce_was_kept_in_2019(page):
    groups = {row["Group"]: row for row in table_of("reports/eval_2019.md", "### Groups")}
    wanted = groups[GROUP]["Log loss against elo_terrain"]

    assert wanted in " ".join(
        element.value for expander in page.expander for element in expander.markdown
    ) or wanted in said(page)


def test_the_page_says_why_2021_is_not_on_the_race_pages_and_links_the_report(page):
    shown = (
        said(page)
        + " "
        + " ".join(element.value for expander in page.expander for element in expander.markdown)
    )

    assert any(expander.label.startswith("Why 2021") for expander in page.expander)
    assert "scripts/evaluate_test.py" in shown
    assert "eval_2021.md" in shown
    for expected in ("CC BY 4.0", "CC BY-SA 4.0", "10.17632/mkzht8948x"):
        assert expected in shown


def test_every_number_of_the_page_comes_from_the_table_or_is_a_year(page):
    table = pl.read_parquet(ROOT / "app/data/reliability.parquet")
    allowed = {"2012", "2018", "2019", "2020", "2021", "10", "12", "09", "21", "4.0", "10.17632"}
    for line in table.iter_rows(named=True):
        for value in (line["value"], line["low"], line["high"]):
            if value is not None:
                for decimals in range(5):
                    allowed.add(f"{abs(value):.{decimals}f}")
                allowed.add(f"{abs(value) * 100:.1f}")
        for found in re.findall(r"\d+(?:\.\d+)?", f"{line['text']} {line['row']}"):
            allowed.add(found)
    shown = " ".join(
        element.value
        for element in [*page.markdown, *page.caption]
        if "mkzht8948x" not in element.value and "creativecommons" not in element.value
    )
    shown = re.sub(r"`[^`]*`|\(https?://[^)]*\)", " ", shown)

    strange = [token for token in re.findall(r"\d+(?:\.\d+)?", shown) if token not in allowed]
    assert not strange, strange


def test_the_page_reads_the_tables_of_the_app_and_no_report_or_result():
    source = (ROOT / "app/app_pages/reliability.py").read_text(encoding="utf-8")

    for forbidden in (
        "read_text",
        "open(",
        "load_test_season",
        "staging",
        "data/raw",
        "read_history",
    ):
        assert forbidden not in source
