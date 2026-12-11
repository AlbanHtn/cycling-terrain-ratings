import polars as pl
import pytest

from cycling_ratings.ingest.editions import (
    UnknownRaceError,
    edition_titles,
    season_titles,
)
from cycling_ratings.ingest.wikipedia import SEASONS, season_of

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
