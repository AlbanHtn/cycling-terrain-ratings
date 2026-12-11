from dataclasses import replace

import polars as pl
import pytest

from cycling_ratings.ingest.scope import (
    METADATA_COLUMNS,
    classes_by_year,
    elite_men_road,
    in_scope,
    mask_test_season,
    read_history,
    read_results,
    read_with_test_season,
    season_2021_coverage,
    season_2021_names,
)
from cycling_ratings.splits import FrozenTestSeasonError


def test_reader_keeps_every_column_as_text_except_the_year(tmp_path):
    path = tmp_path / "results.csv"
    path.write_text(
        'sport;year;rank;fullname;points\nroad;2018;1;"A; B";NA\nroad;n/a;-2;C D;12,50\n',
        encoding="utf-8",
    )

    frame = read_results(path).collect()

    assert frame.schema == {
        "sport": pl.String,
        "year": pl.Int64,
        "rank": pl.String,
        "fullname": pl.String,
        "points": pl.String,
    }
    assert frame["year"].to_list() == [2018, None]
    assert frame["fullname"].to_list() == ["A; B", "C D"]
    assert frame["points"].to_list() == ["NA", "12,50"]


def test_only_elite_men_road_races_and_individual_time_trials_are_kept(make_results):
    frame = make_results(
        {"competition": "kept road race"},
        {"competition": "kept time trial", "discipline": "Individual Time Trial"},
        {"competition": "team time trial", "discipline": "Team Time Trial"},
        {"competition": "women", "gender": "F"},
        {"competition": "juniors", "jr_u23_elite_masters": "Junior"},
        {"competition": "mountain bike", "sport": "mountain-bike"},
    )

    kept = elite_men_road(frame).collect()["competition"].to_list()

    assert kept == ["kept road race", "kept time trial"]


@pytest.mark.parametrize(
    ("classification", "tier"),
    [
        ("1.UWT - 1 day - UCI WorldTour", "first"),
        ("2.UWT - Stages - UCI WorldTour", "first"),
        ("CPE - Autres épreuves par étapes Protour", "first"),
        ("AU1 - Autres épreuves d'une journée Protour", "first"),
        ("2.CH - Historic Class", "first"),
        ("1.HC - 1 day - Hors Class", "second"),
        ("2.HC - Stages - Hors Class", "second"),
        ("1.Pro - 1 day - ProSeries", "second"),
        ("2.Pro - Stages - ProSeries", "second"),
    ],
)
def test_each_class_of_the_scope_belongs_to_a_tier(make_results, classification, tier):
    frame = make_results({"classification": classification})

    assert in_scope(frame).collect()["tier"].to_list() == [tier]


@pytest.mark.parametrize(
    "classification",
    [
        "1.1 - 1 day - Class 1",
        "2.2 - Stages - Class 2",
        "CN - National Championships",
        "CM - UCI World Championships",
        "JO - Olympic Games",
    ],
)
def test_lower_classes_and_championships_are_outside_the_scope(make_results, classification):
    assert in_scope(make_results({"classification": classification})).collect().height == 0


def test_class_table_counts_rows_per_year_and_marks_the_excluded_classes(make_results):
    frame = make_results(
        {"year": 2018},
        {"year": 2018},
        {"year": 2018, "classification": "1.1 - 1 day - Class 1", "class_code": "11"},
        {"year": 2019, "classification": "2.Pro - Stages - ProSeries", "class_code": "2"},
        {"year": 2019, "gender": "F"},
    )

    table = classes_by_year(frame)

    assert table.to_dicts() == [
        {
            "year": 2018,
            "tier": "excluded",
            "classification": "1.1 - 1 day - Class 1",
            "class_code": "11",
            "rows": 1,
        },
        {
            "year": 2018,
            "tier": "first",
            "classification": "1.UWT - 1 day - UCI WorldTour",
            "class_code": "1",
            "rows": 2,
        },
        {
            "year": 2019,
            "tier": "second",
            "classification": "2.Pro - Stages - ProSeries",
            "class_code": "2",
            "rows": 1,
        },
    ]


CALENDAR = [("latest", r"^Latest"), ("early", r"^Early"), ("absent", r"^Absent")]


def season_2021(make_results, **overrides):
    return make_results(
        {"year": 2020, "competition": "Last race of 2020"},
        {"year": 2021, "competition": "Latest race", **overrides},
        {"year": 2021, "competition": "Latest race", **overrides},
        {"year": 2021, "competition": "Early race", **overrides},
        {"year": 2021, "competition": "Women's race", "gender": "F"},
        {"year": 2021, "competition": "Lower class", "classification": "1.2 - 1 day - Class 2"},
    )


def test_coverage_of_2021_counts_rows_and_names_the_latest_race_in_the_file(make_results):
    coverage = season_2021_coverage(season_2021(make_results), CALENDAR)

    assert coverage.rows == 5
    assert coverage.scope_rows == 3
    assert coverage.scope_competitions == 2
    assert coverage.last_competition == "Latest race"
    assert coverage.classes.to_dicts() == [
        {
            "tier": "excluded",
            "classification": "1.2 - 1 day - Class 2",
            "class_code": "1",
            "rows": 1,
        },
        {
            "tier": "first",
            "classification": "1.UWT - 1 day - UCI WorldTour",
            "class_code": "1",
            "rows": 3,
        },
    ]


def test_coverage_of_2021_may_read_these_columns_and_no_other():
    assert METADATA_COLUMNS == (
        "sport",
        "discipline",
        "classification",
        "competition",
        "jr_u23_elite_masters",
        "year",
        "class_code",
        "gender",
    )


def test_coverage_of_2021_depends_on_nothing_but_the_metadata(make_results, beyond_metadata):
    plain = season_2021_coverage(season_2021(make_results), CALENDAR)
    marked = season_2021_coverage(season_2021(make_results, **beyond_metadata), CALENDAR)

    assert plain.classes.equals(marked.classes)
    assert replace(plain, classes=None) == replace(marked, classes=None)


def test_masking_empties_everything_but_the_metadata_of_2021(make_results, beyond_metadata):
    frame = make_results(
        {"year": 2020, **beyond_metadata},
        {"year": 2021, **beyond_metadata},
    )

    masked = mask_test_season(frame).collect()
    before = frame.collect()

    assert masked.columns == before.columns
    assert masked.row(0) == before.row(0)
    for name in before.columns:
        expected = before[name][1] if name in METADATA_COLUMNS else None
        assert masked[name][1] == expected, name


def test_coverage_of_2021_runs_on_a_file_without_the_standings_columns(make_results):
    frame = season_2021(make_results).drop("rank", "fullname", "last_name", "first_name", "result")

    assert season_2021_coverage(frame, CALENDAR).scope_rows == 3


def test_coverage_of_2021_says_which_calendar_races_are_present(make_results):
    coverage = season_2021_coverage(season_2021(make_results), CALENDAR)

    assert coverage.races == {"latest": True, "early": True, "absent": False}


HEADER = "sport;discipline;classification;jr_u23_elite_masters;gender;year;rank"
ROAD = "road;Individual Road Race;{race_class};Elite;M;{year};{rank}"


def history_file(tmp_path, *rows):
    path = tmp_path / "results.csv"
    lines = [ROAD.format(race_class=c, year=y, rank=r) for c, y, r in rows]
    path.write_text("\n".join([HEADER, *lines]), encoding="utf-8")
    return path


def test_history_keeps_the_scope_of_the_requested_seasons_with_the_row_of_the_file(tmp_path):
    path = history_file(
        tmp_path, ("1.UWT", 2021, 1), ("1.UWT", 2019, 2), ("1.2", 2019, 3), ("2.HC", 2018, 4)
    )

    frame = read_history(path, [2018, 2019]).collect()

    assert frame.select("row", "rank", "tier").rows() == [(1, "2", "first"), (3, "4", "second")]


def test_history_refuses_the_test_season(tmp_path):
    path = history_file(tmp_path, ("1.UWT", 2021, 1))

    with pytest.raises(FrozenTestSeasonError):
        read_history(path, range(2019, 2022))


def test_the_test_season_is_read_only_through_the_gate_that_is_passed(tmp_path):
    path = history_file(
        tmp_path, ("1.UWT", 2021, 1), ("1.UWT", 2019, 2), ("1.2", 2021, 3), ("2.HC", 2018, 4)
    )
    asked = []

    def gate(frame):
        asked.append(True)
        return frame.filter(pl.col("year") == 2021)

    frame = read_with_test_season(path, [2018, 2019], gate).collect()

    assert asked == [True]
    assert sorted(frame.select("row", "rank", "tier").rows()) == [
        (0, "1", "first"),
        (1, "2", "first"),
        (3, "4", "second"),
    ]


def test_the_past_seasons_read_with_the_test_season_never_include_it(tmp_path):
    path = history_file(tmp_path, ("1.UWT", 2021, 1))

    with pytest.raises(FrozenTestSeasonError):
        read_with_test_season(path, range(2019, 2022), lambda frame: frame)


def test_the_names_of_2021_are_the_races_of_the_scope_with_their_class(make_results):
    found = season_2021_names(season_2021(make_results))

    assert found.to_dicts() == [
        {"competition": "Early race", "class": "1.UWT"},
        {"competition": "Latest race", "class": "1.UWT"},
    ]


def test_the_names_of_2021_depend_on_nothing_but_the_metadata(make_results, beyond_metadata):
    plain = season_2021_names(season_2021(make_results))
    marked = season_2021_names(season_2021(make_results, **beyond_metadata))
    bare = season_2021_names(
        season_2021(make_results).drop("rank", "fullname", "last_name", "first_name", "result")
    )

    assert plain.equals(marked)
    assert plain.equals(bare)
