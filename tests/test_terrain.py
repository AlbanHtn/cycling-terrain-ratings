from itertools import combinations

import pytest

from cycling_ratings.ingest.editions import read_titles
from cycling_ratings.terrain import (
    CatalogueError,
    one_day_terrain,
    read_catalogue,
    stage_terrain,
)

ROAD = "Individual Road Race"
TIME_TRIAL = "Individual Time Trial"


def test_a_stage_takes_the_type_of_the_list():
    assert stage_terrain("hilly", ROAD) == ("hilly", "stage list")


def test_the_type_of_the_list_wins_over_the_discipline_of_the_file():
    assert stage_terrain("itt", ROAD) == ("itt", "stage list")
    assert stage_terrain("flat", TIME_TRIAL) == ("flat", "stage list")


def test_without_a_listed_type_the_discipline_only_tells_a_time_trial():
    assert stage_terrain(None, TIME_TRIAL) == ("itt", "discipline")
    assert stage_terrain(None, ROAD) == (None, "none")


def test_a_one_day_race_takes_the_class_of_the_catalogue():
    assert one_day_terrain(["Classic B"], {"Classic B": "cobbles"}) == {"Classic B": "cobbles"}


def test_every_one_day_race_missing_from_the_catalogue_is_named():
    with pytest.raises(CatalogueError, match="Classic C, Classic D"):
        one_day_terrain(["Classic D", "Classic B", "Classic C"], {"Classic B": "flat"})


@pytest.mark.parametrize(
    ("rows", "message"),
    [("Classic B,itt\n", "itt"), ("Classic B,flat\nClassic B,hilly\n", "twice")],
)
def test_a_catalogue_that_cannot_be_right_is_refused(tmp_path, rows, message):
    path = tmp_path / "catalogue.csv"
    path.write_text("competition,terrain\n" + rows, encoding="utf-8")

    with pytest.raises(CatalogueError, match=message):
        read_catalogue(path)


def test_the_spellings_of_one_race_have_one_class():
    catalogue = read_catalogue()
    titles = read_titles()

    assert set(catalogue) <= set(titles)
    differing = [
        (first, second)
        for first, second in combinations(sorted(catalogue), 2)
        if set(titles[first]) & set(titles[second]) and catalogue[first] != catalogue[second]
    ]
    assert differing == []
