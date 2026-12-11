import polars as pl

from cycling_ratings.ingest.pages_2021 import edition_titles_2021, season_titles_2021
from cycling_ratings.ingest.wikipedia import TEST_SEASON_PAGES, season_of


def test_the_season_pages_of_2021_are_those_of_its_circuits():
    titles = season_titles_2021()

    assert {"2021 UCI World Tour", "2021 UCI ProSeries", "2020–21 UCI Asia Tour"} <= set(titles)
    assert all(season_of(title) in TEST_SEASON_PAGES for title in titles)


def test_each_race_of_2021_is_asked_under_every_title_of_the_catalogue():
    names = pl.DataFrame({"competition": ["Known tour"], "class": ["2.UWT"]})

    found = edition_titles_2021(names, {"Known tour": ["Tour of Known", "Known Tour"]})

    assert found == {(2021, "Known tour"): ["2021 Tour of Known", "2021 Known Tour"]}
