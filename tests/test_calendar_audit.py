from datetime import date

import polars as pl
import pytest

from cycling_ratings.ingest.calendar_audit import (
    match_count,
    measure,
    names_match,
    render,
    share,
    verdict,
)
from cycling_ratings.ingest.wikipedia import Page


@pytest.mark.parametrize(
    ("file_name", "page_name", "same"),
    [
        ("Alejandro VALVERDE BELMONTE", "Alejandro Valverde", True),
        ("Simon Philip YATES", "Simon Yates", True),
        ("Primoz ROGLIC", "Primož Roglič", True),
        ("Michael MORKOV", "Michael Mørkøv", True),
        ("Adam YATES", "Simon Yates", False),
        ("Luis SANCHEZ", "Sánchez", False),
    ],
)
def test_names_match_on_their_words(file_name, page_name, same):
    assert names_match(file_name, page_name) is same


def test_stages_are_matched_one_to_one_in_the_order_of_the_race():
    listed = ["Ann Alpha", "Ben Beta", "Ann Alpha", "Carl Gamma"]
    found = ["Ben Beta", "Ann Alpha", "Ann Alpha", "Dan Delta"]

    assert match_count(listed, found) == 2


def test_no_stage_is_matched_twice():
    assert match_count(["Ann Alpha", "Ann Alpha"], ["Ann Alpha"]) == 1


def page(text):
    return Page("title", 1, text)


STAGE_PAGE = """{{Infobox cycling race report
| date = 1–3 May 2015
}}
{| class="wikitable"
! Stage !! Date !! Type !! Winner
|-
| 1 || 1 May || Flat stage || [[Ann Alpha]]
|-
| 2 || 2 May || || [[Ben Beta]]
|-
| 3 || 3 May || Hilly stage || [[Carl Gamma]]
|}"""

SEASON_PAGE = """{| class="wikitable"
! Date !! Race
|-
| 7 June || [[One Day Race]]
|}"""

TABLE = {"Tour A": ["Tour A"], "Classic B": ["One Day Race"], "Classic C": ["Nowhere"]}

EDITIONS = pl.DataFrame(
    {
        "year": [2015, 2015, 2015],
        "competition": ["Tour A", "Classic B", "Classic C"],
        "tier": ["first", "second", "second"],
        "kind": ["stages", "one_day", "one_day"],
    }
)

STAGES = pl.DataFrame(
    {
        "year": [2015, 2015, 2015],
        "competition": ["Tour A"] * 3,
        "winner": ["Ann ALPHA", "Zed OTHER", "Carl GAMMA"],
        "first_row": [1, 20, 40],
    }
)


@pytest.fixture
def measured():
    pages = {
        "2015 Tour A": page(STAGE_PAGE),
        "2015 One Day Race": None,
        "2015 Nowhere": None,
        "2015 UCI Europe Tour": page(SEASON_PAGE),
    }
    return measure(EDITIONS, STAGES, TABLE, pages)


def test_each_edition_gets_its_dates_and_its_stage_counts(measured):
    rows = {row["competition"]: row for row in measured.to_dicts()}

    assert rows["Tour A"]["start"] == date(2015, 5, 1)
    assert rows["Tour A"]["dates_from"] == "edition page"
    assert (rows["Tour A"]["identified"], rows["Tour A"]["listed"]) == (3, 3)
    assert (rows["Tour A"]["matched"], rows["Tour A"]["typed"]) == (2, 2)
    assert rows["Classic B"]["start"] == date(2015, 6, 7)
    assert rows["Classic B"]["dates_from"] == "season page"
    assert rows["Classic C"]["start"] is None


def test_shares_count_races_and_stages_as_defined(measured):
    # A1: three identified stages and one dated race out of three stages and two races.
    assert share(measured, "A1") == (4, 5)
    assert share(measured.filter(pl.col("tier") == "first"), "A2") == (2, 3)
    assert share(measured.filter(pl.col("tier") == "first"), "A8") == (2, 3)


@pytest.mark.parametrize(
    ("point", "counts", "expected"),
    [
        ("A1", (95, 100), "GO"),
        ("A1", (949, 1000), "NO-GO"),
        ("A2", (90, 100), "GO"),
        ("A2", (89, 100), "NO-GO"),
        ("A8", (90, 100), "GO"),
        ("A8", (0, 0), "NO-GO"),
    ],
)
def test_a_point_passes_at_its_threshold(point, counts, expected):
    assert verdict(point, counts) == expected


def test_the_report_gives_the_three_figures_and_their_verdicts(measured):
    report = render(measured)

    assert "| A1 |" in report and "80.0% (4 of 5)" in report
    assert report.count("66.7% (2 of 3)") >= 2
    assert "Verdict: NO-GO" in report
    assert "Tour A 2015 (1 of 3)" in report
    assert render(measured) == report
