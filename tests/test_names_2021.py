import polars as pl

from cycling_ratings.ingest.names_2021 import unknown_names

NAMES = pl.DataFrame(
    {
        "competition": ["Known classic", "New spelling classic", "Known tour", "New tour"],
        "class": ["1.UWT", "1.Pro", "2.UWT", "2.Pro"],
    }
)
TITLES = {"Known classic": ["Known Classic"], "Known tour": ["Tour of Known"]}
CATALOGUE = {"Known classic": "hilly", "Known tour": "flat"}


def test_a_race_without_a_page_title_is_unknown():
    found = unknown_names(NAMES, TITLES, CATALOGUE)

    assert found["titles"] == ["New spelling classic", "New tour"]


def test_only_one_day_races_need_a_class_in_the_catalogue():
    found = unknown_names(NAMES, TITLES, CATALOGUE)

    assert found["catalogue"] == ["New spelling classic"]
