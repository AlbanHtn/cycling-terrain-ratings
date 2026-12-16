import polars as pl
import pytest

from cycling_ratings.gaps import add_gaps, finish_quality, parse_result


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2:53:42", ("time", 10422)),
        ("04h48'31''", ("time", 17311)),
        ("48:46", ("time", 2926)),
        ("00.03.05", ("time", 185)),
        ("48.46", ("time", 2926)),
        ("2:14.35", ("time", 134)),
        ("0.12500", ("time", 10800)),
        ("0.123456", ("time", 10667)),
        ("'2:53:42 ", ("time", 10422)),
        ("+00", ("gap", 0)),
        ("+99", ("gap", 99)),
        ("+02:49", ("gap", 169)),
        ("+1:02:03", ("gap", 3723)),
        ("+2:14.35", ("gap", 134)),
        ("+6.00", ("gap", 6)),
        ("+58.00", ("gap", 58)),
        ("+ 0.00", ("gap", 0)),
        ("+1'02''", ("gap", 62)),
        ("'+02:49", ("gap", 169)),
        ('5h55\'28""', ("time", 21328)),
        ('22\'25""', ("time", 1345)),
        ("3:31'54", ("time", 12714)),
        ("+ 00:00:50", ("gap", 50)),
        ("+ 00:00", ("gap", 0)),
        ("8.0185185185185193E-2", ("time", 6928)),
        ("5.347222222222222E-2", ("time", 4620)),
    ],
)
def test_reads_times_and_gaps(text, expected):
    assert parse_result(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "NA",
        "LAP",
        "9",
        "999",
        "s.t.",
        "+",
        "+s.t.",
        "1:2",
        "4:00:00 LAP",
        "0",
        "'00",
        "+ ",
        "1.5E-2",
        "2.0185185185185193E-2 s",
    ],
)
def test_leaves_other_texts_unread(text):
    assert parse_result(text) is None


SCHEMA = {"finish_id": pl.String, "rider_id": pl.String, "rank": pl.Int64, "result": pl.String}


def finish(*texts, finish_id="a", ranks=None, riders=None):
    ranks = ranks or range(1, len(texts) + 1)
    riders = riders or [f"r{place:03d}" for place in range(len(texts))]
    rows = zip([finish_id] * len(texts), riders, ranks, texts, strict=True)
    return pl.DataFrame(list(rows), schema=SCHEMA, orient="row")


def gaps(results):
    return add_gaps(results)["gap_seconds"].to_list()


def statuses(results):
    return add_gaps(results)["gap_status"].to_list()


def test_flags_a_zero_gap_placed_late():
    results = finish("4:00:00", "+00", "+1:30", "+00", "+2:00")
    assert gaps(results) == [0, 0, 90, None, 120]
    assert statuses(results) == ["ok", "ok", "ok", "contradicts_rank", "ok"]


def test_flags_one_high_gap_not_those_after_it():
    results = finish("4:00:00", "+9:00", "+05", "+06", "+07")
    assert gaps(results) == [0, None, 5, 6, 7]


def test_counts_full_times_from_the_winner():
    results = finish("3:42:57", "3:44:57", "3:45:03", "3:42:57", "3:45:03")
    assert gaps(results) == [0, 120, 126, None, 126]


def test_flags_a_time_under_the_winner():
    results = finish("4:00:00", "4:00:10", "3:59:00", "4:00:20")
    assert gaps(results) == [0, 10, None, 20]
    assert statuses(results) == ["ok", "ok", "contradicts_rank", "ok"]


def test_keeps_gaps_without_a_winner_time():
    results = finish("NA", "+05")
    assert gaps(results) == [None, 5]
    assert statuses(results) == ["unreadable", "ok"]


def test_needs_the_winner_time_for_full_times():
    results = finish("NA", "4:00:05")
    assert gaps(results) == [None, None]
    assert statuses(results) == ["unreadable", "unreadable"]


def test_reads_gaps_written_without_a_plus_as_gaps():
    results = finish("6:31:40", "0:00:00", "0:00:10", "0:01:11")
    assert gaps(results) == [0, 0, 10, 71]
    assert statuses(results) == ["ok"] * 4


def test_keeps_full_times_when_most_of_them_are_over_the_winner():
    results = finish("4:00:00", "4:00:10", "3:59:00", "4:01:00")
    assert gaps(results) == [0, 10, None, 60]
    assert statuses(results)[2] == "contradicts_rank"


def test_does_not_turn_times_into_gaps_on_exactly_half():
    results = finish("4:00:00", "0:00:10", "4:00:20")
    assert gaps(results) == [0, None, 20]


def test_turns_only_the_times_under_the_winner_into_gaps():
    results = finish("4:00:00", "0:00:05", "0:00:10", "4:00:30")
    assert gaps(results) == [0, 5, 10, 30]


def test_does_not_turn_times_into_gaps_without_a_winner_time():
    results = finish("NA", "0:00:10", "0:00:20")
    assert gaps(results) == [None, None, None]
    assert statuses(results) == ["unreadable", "unreadable", "unreadable"]


def test_leaves_bare_numbers_unread_behind_a_winner_time():
    results = finish("4:30:01", "0", "0", "0")
    assert gaps(results) == [0, None, None, None]
    assert statuses(results) == ["ok", "unreadable", "unreadable", "unreadable"]


def test_a_gap_without_a_plus_is_decided_finish_by_finish():
    results = pl.concat(
        [
            finish("6:31:40", "0:00:00", "0:00:10", finish_id="a"),
            finish("3:00:00", "3:00:10", "3:00:20", finish_id="b"),
        ]
    )
    assert gaps(results) == [0, 0, 10, 0, 10, 20]


def test_counts_the_majority_on_full_times_alone():
    results = finish("4:00:00", "+05", "+06", "+07", "0:00:10", "0:00:12")
    assert gaps(results) == [0, 5, 6, 7, 10, 12]


def test_a_time_equal_to_the_winner_is_not_under_it():
    results = finish("4:00:00", "4:00:00", "4:00:00", "4:00:10")
    assert gaps(results) == [0, 0, 0, 10]


def test_gives_no_gap_above_zero_in_a_finish_written_with_a_field_too_many():
    results = finish(
        "3:00:00", "+00", "56", "01:04:00", "+05", finish_id="2017-santos-tour-down-under-04"
    )
    assert gaps(results) == [0, 0, None, None, None]
    assert statuses(results) == ["ok", "ok", "unreadable", "unreadable", "unreadable"]


def test_ties_do_not_contradict_each_other():
    results = finish("4:00:00", "+10", "+05", ranks=[1, 2, 2], riders=["a", "b", "c"])
    assert statuses(results) == ["ok", "ok", "ok"]


def test_finishes_are_read_apart():
    results = pl.concat([finish("3:00:00", "3:00:10", finish_id="b"), finish("2:00:00", "2:00:20")])
    read = add_gaps(results)
    assert read["finish_id"].to_list() == ["a", "a", "b", "b"]
    assert read["gap_seconds"].to_list() == [0, 20, 0, 10]


def test_the_other_columns_are_kept():
    read = add_gaps(finish("4:00:00", "+05").with_columns(restored=pl.Series([False, True])))
    assert read["restored"].to_list() == [False, True]
    assert read["result"].to_list() == ["4:00:00", "+05"]


def classed(riders, unread=(), ranks=None):
    ranks = ranks or list(range(1, riders + 1))
    statuses = ["unreadable" if place in unread else "ok" for place in range(1, riders + 1)]
    return pl.DataFrame({"finish_id": ["a"] * riders, "rank": ranks, "gap_status": statuses})


@pytest.mark.parametrize(
    "results, quality",
    [
        (classed(20), "usable"),
        (classed(20, unread=[3]), "check"),
        (classed(20, unread=[15]), "usable"),
        (classed(40, unread=[30]), "usable"),
        (classed(40, unread=[30, 31, 32]), "check"),
        (classed(20, unread=range(10, 20)), "check"),
        (classed(20, unread=range(10, 21)), "insufficient"),
        (classed(40, unread=[11], ranks=[*range(1, 11), 10, *range(12, 41)]), "check"),
    ],
)
def test_quality_of_a_finish(results, quality):
    assert finish_quality(results).rows() == [("a", quality)]
