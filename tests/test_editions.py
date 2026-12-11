import polars as pl
import pytest

from cycling_ratings.ingest.editions import (
    UnknownRaceError,
    dates_by_season_pages,
    edition_titles,
    season_dates,
    season_titles,
)
from cycling_ratings.ingest.wikipedia import SEASONS, Page, season_of

TABLE = {"Milano - Sanremo": ["Milan–San Remo", "Milano–Sanremo"]}


def editions(*rows):
    return pl.DataFrame(rows, schema=["year", "competition"], orient="row")


def test_an_edition_is_looked_up_under_its_season_and_each_name_of_the_race():
    titles = edition_titles(editions((2013, "Milano - Sanremo")), TABLE)

    assert titles == {(2013, "Milano - Sanremo"): ["2013 Milan–San Remo", "2013 Milano–Sanremo"]}


def test_a_race_without_a_name_in_the_table_is_reported():
    with pytest.raises(UnknownRaceError, match="Paris - Nice"):
        edition_titles(editions((2013, "Paris - Nice")), TABLE)


def test_the_calendar_of_the_second_tier_of_2020_is_looked_up():
    assert "2020 UCI ProSeries" in season_titles()


def test_season_pages_stay_within_the_past_seasons():
    assert {season_of(title) for title in season_titles()} <= set(SEASONS)


def test_the_calendars_of_fewer_seasons_are_those_of_the_seasons_asked():
    titles = season_titles(range(2010, 2020))

    assert {season_of(title) for title in titles} <= set(range(2010, 2020))
    assert "2010 UCI ProTour" in titles
    assert "2019 UCI World Tour" in titles
    assert "2020 UCI ProSeries" not in titles
    assert set(titles) < set(season_titles())


def season_page(title, rows):
    lines = ['{| class="wikitable"', "! Date !! Race !! Winner"]
    for day, race in rows:
        lines += ["|-", f"| {day} || [[{race}]] || [[Secret Rider]]"]
    return Page(title, 1, "\n".join([*lines, "|}"]))


def test_the_calendars_of_the_test_season_date_its_races_and_none_before():
    pages = {
        "2020 UCI Europe Tour": season_page("2020 UCI Europe Tour", [("12 May", "Old Classic")]),
        "2021 UCI Europe Tour": season_page("2021 UCI Europe Tour", [("12 May", "New Classic")]),
        "2020–21 UCI Asia Tour": season_page(
            "2020–21 UCI Asia Tour", [("12 November", "Late Race"), ("12 January", "Early Race")]
        ),
    }

    found = dates_by_season_pages(pages)

    assert sorted(year for year, _ in found) == [2020, 2021, 2021]
    assert not [names for _, names in found if "late" in names]
    assert found.keys() > season_dates(pages).keys()
