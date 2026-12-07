import pytest

from cycling_ratings.ingest.audit import (
    blocks_per_edition,
    calendar_order,
    date_like_columns,
    finish_blocks,
    rank_anomalies,
    stage_columns,
    stage_name_share,
    status_results,
    top20_completeness,
)

ONE_DAY = "1.UWT - 1 day - UCI WorldTour"
STAGES = "2.UWT - Stages - UCI WorldTour"


def standings(make_results, ranks, **overrides):
    return [{"rank": str(rank), **overrides} for rank in ranks]


def test_a_column_of_dates_is_found_among_times_and_names(make_results):
    frame = make_results(
        {"result": "4:23:32", "location": "2018-07-07"},
        {"result": "+00", "location": "2018-07-08"},
        {"result": "NA", "location": "NA"},
    )

    assert date_like_columns(frame) == ["location"]


def test_no_date_like_column_is_reported_when_none_exists(make_results):
    assert date_like_columns(make_results({"result": "03h21'48''"}, {"result": "+01:34"})) == []


def test_stage_columns_are_found_by_name():
    names = ["competition", "year", "stage_no", "Étape"]

    assert stage_columns(names) == ["stage_no", "Étape"]


def test_stage_names_are_counted_per_edition_of_a_stage_race(make_results):
    frame = make_results(
        {"competition": "Tour A - Stage 3"},
        {"competition": "Tour A - Stage 3"},
        {"competition": "Tour B"},
        {"competition": "Classic C", "classification": ONE_DAY},
        classification=STAGES,
    )

    share = stage_name_share(frame)

    assert share == pytest.approx(0.5)


CALENDAR = [("early", r"^Early"), ("middle", r"^Middle"), ("late", r"^Late")]


def test_races_found_are_in_order_when_listed_from_latest_to_earliest(make_results):
    frame = make_results(
        {"year": 2018, "competition": "Late race"},
        {"year": 2018, "competition": "Middle race"},
        {"year": 2018, "competition": "Early race"},
        {"year": 2019, "competition": "Middle race"},
        {"year": 2019, "competition": "Late race"},
        {"year": 2019, "competition": "Early race"},
        {"year": 2020, "competition": "Late race"},
        {"year": 2020, "competition": "Early race"},
    )

    order = calendar_order(frame, CALENDAR)

    assert order.to_dicts() == [
        {"year": 2018, "found": 3, "in_order": True},
        {"year": 2019, "found": 3, "in_order": False},
        {"year": 2020, "found": 2, "in_order": True},
    ]


def test_a_one_day_race_is_one_finish_with_its_top_20(make_results):
    frame = make_results(*standings(make_results, range(1, 26)), classification=ONE_DAY)

    finishes = finish_blocks(frame).collect()

    assert finishes.select("kind", "n", "top20", "starts_at_1").to_dicts() == [
        {"kind": "one_day", "n": 25, "top20": 20, "starts_at_1": True}
    ]


def test_a_missing_rank_leaves_the_top_20_incomplete(make_results):
    ranks = [rank for rank in range(1, 26) if rank != 7]
    frame = make_results(*standings(make_results, ranks), classification=ONE_DAY)

    assert finish_blocks(frame).collect()["top20"].to_list() == [19]


def test_standings_of_a_stage_race_are_cut_where_the_rank_starts_over(make_results):
    ranks = [*range(1, 4), *range(1, 3), *range(1, 5)]
    frame = make_results(
        *standings(make_results, ranks), classification=STAGES, competition="Tour A"
    )

    finishes = finish_blocks(frame).collect().sort("n")

    assert finishes["kind"].to_list() == ["stages"] * 3
    assert finishes["n"].to_list() == [2, 3, 4]


def test_team_time_trials_and_other_classes_are_not_finishes(make_results):
    frame = make_results(
        {"rank": "1", "discipline": "Team Time Trial"},
        {"rank": "1", "classification": "1.2 - 1 day - Class 2"},
    )

    assert finish_blocks(frame).collect().height == 0


def test_completeness_is_counted_per_kind_and_year(make_results):
    complete = standings(make_results, range(1, 21))
    short = standings(make_results, range(1, 11))
    frame = make_results(
        *[{**row, "competition": "Complete"} for row in complete],
        *[{**row, "competition": "Short"} for row in short],
        classification=ONE_DAY,
    )

    table = top20_completeness(finish_blocks(frame))

    assert table.to_dicts() == [{"kind": "one_day", "year": 2018, "finishes": 2, "complete": 1}]


def test_rank_codes_that_are_not_positions_are_listed_with_their_result(make_results):
    frame = make_results(
        {"rank": "1"},
        {"rank": "-2", "result": "DSQ"},
        {"rank": "-2", "result": "DSQ"},
        {"rank": "DNF", "result": "NA"},
        {"rank": "0", "result": "DNS"},
        {"rank": "225714", "result": "+0"},
    )

    anomalies = rank_anomalies(frame)

    assert anomalies.to_dicts() == [
        {"kind": "above_1000", "rank": "225714", "result": "+0", "rows": 1},
        {"kind": "negative", "rank": "-2", "result": "DSQ", "rows": 2},
        {"kind": "non_numeric", "rank": "DNF", "result": "NA", "rows": 1},
        {"kind": "zero", "rank": "0", "result": "DNS", "rows": 1},
    ]


def test_status_results_show_whether_abandons_keep_a_position(make_results):
    frame = make_results(
        {"rank": "1", "result": "5:00:00"},
        {"rank": "150", "result": "DNF"},
        {"rank": "151", "result": "DNF"},
        {"rank": "-3", "result": "DNF"},
        {"rank": "152", "result": "OTL"},
    )

    table = status_results(frame)

    assert table.to_dicts() == [
        {"result": "DNF", "rows": 3, "positive_rank_share": pytest.approx(2 / 3)},
        {"result": "OTL", "rows": 1, "positive_rank_share": 1.0},
    ]


def test_editions_are_summarised_by_how_many_finishes_the_file_shows(make_results):
    one_day = standings(make_results, range(1, 4))
    tour = standings(make_results, [*range(1, 4), *range(1, 4), *range(1, 4)])
    frame = make_results(
        *[{**row, "competition": "Classic"} for row in one_day],
        *[{**row, "competition": "Tour", "classification": STAGES} for row in tour],
    )

    table = blocks_per_edition(finish_blocks(frame))

    assert table.to_dicts() == [
        {
            "kind": "one_day",
            "editions": 1,
            "median_blocks": 1.0,
            "max_blocks": 1,
            "share_single_block": 1.0,
        },
        {
            "kind": "stages",
            "editions": 1,
            "median_blocks": 3.0,
            "max_blocks": 3,
            "share_single_block": 0.0,
        },
    ]


def test_a_file_without_stage_races_names_no_stage(make_results):
    assert stage_name_share(make_results({})) == 0.0


def test_riders_sharing_a_rank_stay_in_the_same_finish(make_results):
    frame = make_results(*standings(make_results, [1, 2, 2, 3]), classification=ONE_DAY)

    assert finish_blocks(frame).collect()["n"].to_list() == [4]


def test_a_second_rank_1_starts_a_new_finish(make_results):
    frame = make_results(*standings(make_results, [1, 1, 2, 3]), classification=STAGES)

    assert finish_blocks(frame).collect()["n"].to_list() == [1, 3]


def test_each_finish_counts_its_rows_with_a_status(make_results):
    lapped = standings(make_results, [1, 2, 3], competition="All lapped", result="LAP")
    mixed = standings(make_results, [1, 2], competition="Mixed")
    mixed += standings(make_results, [3], competition="Mixed", result="DNF")
    frame = make_results(*lapped, *mixed, classification=ONE_DAY)

    finishes = finish_blocks(frame).collect()

    assert finishes.select("competition", "n", "statuses").to_dicts() == [
        {"competition": "All lapped", "n": 3, "statuses": 3},
        {"competition": "Mixed", "n": 3, "statuses": 1},
    ]
