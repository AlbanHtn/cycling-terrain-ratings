from datetime import date

import polars as pl

from cycling_ratings.ingest.pages_2021 import (
    confirm_types,
    dates_and_types,
    edition_titles_2021,
    pages_before_start,
    season_titles_2021,
)
from cycling_ratings.ingest.wikipedia import TEST_SEASON_PAGES, Page, season_of


def test_the_season_pages_of_2021_are_those_of_its_circuits():
    titles = season_titles_2021()

    assert {"2021 UCI World Tour", "2021 UCI ProSeries", "2020–21 UCI Asia Tour"} <= set(titles)
    assert all(season_of(title) in TEST_SEASON_PAGES for title in titles)


def test_each_race_of_2021_is_asked_under_every_title_of_the_catalogue():
    names = pl.DataFrame({"competition": ["Known tour"], "class": ["2.UWT"]})

    found = edition_titles_2021(names, {"Known tour": ["Tour of Known", "Known Tour"]})

    assert found == {(2021, "Known tour"): ["2021 Tour of Known", "2021 Known Tour"]}


def page(title, text, revid=1):
    return Page(title, revid, text)


STAGE_RACE = """{{Infobox cycling race report
| date = 5–7 April
}}
{| class="wikitable"
! Stage !! Date !! Course !! colspan=2 | Type !! Winner
|-
| 1 || 5 April || Here || [[File:Plainstage.svg]] || Flat stage || [[Secret Rider]]
|-
| 2 || 6 April || There || [[File:Mountainstage.svg]] || Mountain stage || [[Secret Rider]]
|-
| 3 || 7 April || Back || || || [[Secret Rider]]
|}"""
SEASON = """{| class="wikitable"
! Date !! Race !! Winner
|-
| 12 May || [[2021 Known Classic|Known Classic]] || [[Secret Rider]]
|}"""
NAMES = pl.DataFrame({"competition": ["Known tour", "Known classic"], "class": ["2.UWT", "1.UWT"]})
TABLE = {"Known tour": ["Known Tour"], "Known classic": ["Known Classic"]}


def dated_and_typed():
    by_edition = edition_titles_2021(NAMES, TABLE)
    pages = {
        "2021 Known Tour": page("2021 Known Tour", STAGE_RACE, revid=7),
        "2021 Known Classic": None,
        "2021 UCI Europe Tour": page("2021 UCI Europe Tour", SEASON),
    }
    return dates_and_types(NAMES, by_edition, pages, TABLE, ["2021 UCI Europe Tour"])


def test_an_edition_is_dated_by_its_page_or_else_by_a_season_page():
    editions, _ = dated_and_typed()

    assert editions.to_dicts() == [
        {
            "competition": "Known classic",
            "start_date": date(2021, 5, 12),
            "end_date": date(2021, 5, 12),
            "date_source": "season page",
        },
        {
            "competition": "Known tour",
            "start_date": date(2021, 4, 5),
            "end_date": date(2021, 4, 7),
            "date_source": "edition page",
        },
    ]


def test_the_types_announced_by_a_stage_race_are_kept_and_no_winner():
    editions, types = dated_and_typed()

    assert types.to_dicts() == [
        {
            "competition": "Known tour",
            "stage": "1",
            "terrain": "flat",
            "page": "2021 Known Tour",
            "revision": 7,
        },
        {
            "competition": "Known tour",
            "stage": "2",
            "terrain": "mountain",
            "page": "2021 Known Tour",
            "revision": 7,
        },
    ]
    assert "Secret" not in str(editions.to_dicts()) + str(types.to_dicts())


def test_the_revision_before_the_start_is_asked_for_each_page_that_gives_types():
    editions, types = dated_and_typed()

    assert pages_before_start(editions, types) == [("2021 Known Tour", date(2021, 4, 5))]


OLD = """{| class="wikitable"
! Stage !! Date !! Course !! Type
|-
| 1 || 5 April || Here || Flat stage
|-
| 2 || 6 April || There || Hilly stage
|}"""


def test_a_type_is_confirmed_when_the_revision_before_the_start_announces_it():
    editions, types = dated_and_typed()
    before = {("2021 Known Tour", date(2021, 4, 5)): page("2021 Known Tour", OLD, revid=3)}

    found = confirm_types(editions, types, before)

    assert found.select("stage", "terrain", "before", "old_revision", "outcome").rows() == [
        ("1", "flat", "flat", 3, "same"),
        ("2", "mountain", "hilly", 3, "changed"),
    ]


def test_a_type_without_a_revision_before_the_start_is_not_confirmed():
    editions, types = dated_and_typed()

    found = confirm_types(editions, types, {("2021 Known Tour", date(2021, 4, 5)): None})

    assert found["outcome"].to_list() == ["no revision", "no revision"]
