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
        ("+1'02''", ("gap", 62)),
        ("'+02:49", ("gap", 169)),
    ],
)
def test_reads_times_and_gaps(text, expected):
    assert parse_result(text) == expected


@pytest.mark.parametrize(
    "text", [None, "", "NA", "LAP", "9", "999", "s.t.", "+", "+s.t.", "1:2", "4:00:00 LAP"]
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
    results = finish("4:00:00", "3:59:00")
    assert gaps(results) == [0, None]
    assert statuses(results) == ["ok", "contradicts_rank"]


def test_keeps_gaps_without_a_winner_time():
    results = finish("NA", "+05")
    assert gaps(results) == [None, 5]
    assert statuses(results) == ["unreadable", "ok"]


def test_needs_the_winner_time_for_full_times():
    results = finish("NA", "4:00:05")
    assert gaps(results) == [None, None]
    assert statuses(results) == ["unreadable", "unreadable"]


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
