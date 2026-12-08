import polars as pl
import pytest

from cycling_ratings import signature as module
from cycling_ratings.signature import (
    LARGE_PAIRS,
    SyntheticCheckError,
    classed_finishes,
    compare,
    holm,
    main,
    main_riders,
    merge_to_try,
    passes,
    render,
    signature,
    synthetic_winners,
    verdict,
    winners,
)


def races(*rows):
    return pl.DataFrame(rows, schema=["edition_id", "year", "tier", "kind"], orient="row")


def finishes(*rows):
    return pl.DataFrame(rows, schema=["finish_id", "edition_id", "terrain"], orient="row")


def results(*rows):
    return pl.DataFrame(rows, schema=["finish_id", "rider_id", "rank"], orient="row")


def won(*rows):
    """Winners given as (terrain, rider, edition), all of one season and tier unless said."""
    return pl.DataFrame(
        [
            {
                "finish_id": f"finish-{number:03d}",
                "terrain": terrain,
                "rider_id": rider,
                "edition_id": edition,
                "year": more[0] if more else 2012,
                "tier": "first",
                "kind": more[1] if len(more) > 1 else "stages",
            }
            for number, (terrain, rider, edition, *more) in enumerate(rows)
        ]
    )


def test_only_classed_finishes_of_2010_to_2018_are_kept():
    kept = classed_finishes(
        races(
            ("a-2009", 2009, "first", "one_day"),
            ("a-2010", 2010, "first", "one_day"),
            ("a-2018", 2018, "second", "stages"),
            ("a-2019", 2019, "first", "one_day"),
        ),
        finishes(
            ("f09", "a-2009", "flat"),
            ("f10", "a-2010", "flat"),
            ("f18", "a-2018", "mountain"),
            ("f18-none", "a-2018", None),
            ("f19", "a-2019", "flat"),
        ),
    )

    assert sorted(kept["finish_id"]) == ["f10", "f18"]


def test_the_winner_is_the_one_rider_at_place_1():
    classed = pl.DataFrame({"finish_id": ["one", "two", "none"], "terrain": ["flat"] * 3})

    found, left_out = winners(
        classed,
        results(
            ("one", "ann", 1),
            ("one", "bea", 2),
            ("two", "ann", 1),
            ("two", "bea", 1),
            ("none", "cat", 2),
        ),
    )

    assert found.select("finish_id", "rider_id").rows() == [("one", "ann")]
    assert left_out == 2


def test_a_couple_is_one_finish_of_each_class_won_by_one_rider_in_two_editions():
    table = won(
        ("flat", "ann", "e1"),
        ("flat", "ann", "e2"),
        ("mountain", "ann", "e1"),
        ("mountain", "bea", "e3"),
    )

    found = compare(table, "flat", "mountain", shuffles=100)

    # ann: flat in e2 with mountain in e1. The couple inside e1 does not count.
    assert found["observed"] == 1


def test_labels_are_only_shuffled_within_a_season_and_tier():
    table = won(
        *[("flat", "ann", f"e{number}", 2012) for number in range(5)],
        *[("mountain", "bea", f"m{number}", 2013) for number in range(5)],
    )

    found = compare(table, "flat", "mountain", shuffles=100)

    assert found["expected"] == found["observed"] == 0
    assert found["ratio"] is None
    assert found["p"] == 1.0


def test_classes_with_winners_of_their_own_share_fewer_than_shuffled_ones():
    table = won(
        *[("flat", "ann", f"e{number}") for number in range(8)],
        *[("mountain", "bea", f"m{number}") for number in range(8)],
    )

    found = compare(table, "flat", "mountain", shuffles=1000)

    assert found["observed"] == 0
    assert found["ratio"] == 0.0
    assert found["expected"] > 0
    assert found["p"] < 0.01


def test_holm_correction_never_lowers_a_larger_p_value():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


@pytest.mark.parametrize(
    ("corrected", "expected"), [(0.049, "distinct"), (0.05, "not shown"), (1.0, "not shown")]
)
def test_the_corrected_p_value_alone_gives_the_verdict(corrected, expected):
    assert verdict(corrected) == expected


@pytest.mark.parametrize(
    ("ratio", "found", "expected"),
    [(0.81, "distinct", True), (0.8, "distinct", False), (0.95, "not shown", False)],
)
def test_a_merge_is_tried_for_distinct_classes_that_still_share_winners(ratio, found, expected):
    assert merge_to_try({"ratio": ratio, "verdict": found}) is expected


def test_cobbles_are_compared_with_flat_and_hilly_among_one_day_races_only():
    table = won(
        ("flat", "ann", "e1", 2012, "one_day"),
        ("flat", "ann", "e2", 2012, "stages"),
        ("hilly", "bea", "e3", 2012, "stages"),
        ("mountain", "cat", "e4", 2012, "stages"),
        ("cobbles", "dee", "e5", 2012, "one_day"),
    )

    rows = {(row["first"], row["second"]): row for row in signature(table, shuffles=10)}

    assert len(rows) == 10
    assert rows["flat", "cobbles"]["finishes"] == (1, 1)
    assert rows["hilly", "cobbles"]["finishes"] == (0, 1)
    assert rows["mountain", "cobbles"]["finishes"] == (1, 1)
    assert rows["flat", "hilly"]["finishes"] == (2, 1)


def test_the_main_riders_of_a_pair_are_the_two_with_most_of_its_finishes():
    table = won(
        ("flat", "ann", "e1"),
        ("mountain", "ann", "e2"),
        ("flat", "bea", "e3"),
        ("flat", "bea", "e4"),
        ("flat", "cat", "e5"),
        ("hilly", "cat", "e6"),
        ("hilly", "cat", "e7"),
    )

    assert main_riders(table, "flat", "mountain") == ["ann", "bea"]


def classed_counts(**counts):
    """Classed finishes with no winner: `flat_one_day=2` is two flat one-day races."""
    rows = []
    for name, count in counts.items():
        terrain, _, kind = name.partition("_")
        rows += [{"terrain": terrain, "kind": kind}] * count
    return pl.DataFrame(rows)


REAL_SIZED = classed_counts(
    flat_one_day=76,
    flat_stages=441,
    hilly_one_day=165,
    hilly_stages=483,
    mountain_one_day=9,
    mountain_stages=297,
    itt_stages=155,
    cobbles_one_day=50,
)


def test_the_synthetic_winners_have_as_many_finishes_of_each_class_and_kind():
    table = synthetic_winners(REAL_SIZED, seed=0, terrain_sd=0.75)

    counts = table.group_by("terrain", "kind").len().sort("terrain", "kind")
    assert (
        counts.rows() == REAL_SIZED.group_by("terrain", "kind").len().sort("terrain", "kind").rows()
    )
    assert table["edition_id"].n_unique() == table.height
    assert table.select("year", "tier").n_unique() == 1


def test_the_measure_tells_classes_apart_only_when_strengths_differ_by_class():
    without = signature(synthetic_winners(REAL_SIZED, seed=0, terrain_sd=0.0), shuffles=1000)
    with_terrain = signature(synthetic_winners(REAL_SIZED, seed=0, terrain_sd=0.75), shuffles=1000)

    assert [row for row in without if row["verdict"] == "distinct"] == []
    verdicts = {(row["first"], row["second"]): row["verdict"] for row in with_terrain}
    assert [verdicts[pair] for pair in LARGE_PAIRS] == ["distinct"] * 3


@pytest.mark.parametrize(
    ("distinct_without", "distinct_with", "expected"),
    [(0, 5, True), (1, 5, False), (0, 4, False)],
)
def test_the_synthetic_check_asks_silence_without_terrain_and_verdicts_with_it(
    distinct_without, distinct_with, expected
):
    check = {pair: (0, 0) for pair in LARGE_PAIRS}
    check[LARGE_PAIRS[0]] = (distinct_without, distinct_with)
    check[LARGE_PAIRS[1]] = check[LARGE_PAIRS[2]] = (0, 5)

    assert passes(check) is expected


def test_the_report_gives_each_class_its_winners_and_verdict():
    table = won(
        *[("flat", "ann", f"e{number}") for number in range(8)],
        *[("mountain", "bea", f"m{number}") for number in range(8)],
        ("hilly", "cat", "h1"),
        ("itt", "dee", "i1"),
        ("cobbles", "eve", "c1", 2012, "one_day"),
    )
    riders = pl.DataFrame(
        {
            "rider_id": ["ann", "bea", "cat", "dee", "eve"],
            "name": ["Ann A", "Bea B", "Cat C", "Dee D", "Eve E"],
        }
    )
    check = {pair: (0, 5) for pair in LARGE_PAIRS}

    report = render(check, signature(table, shuffles=500), table, 2, riders)

    assert "| flat | mountain | 8 / 8 | 0 |" in report
    assert "2 left out" in report
    assert "| Flat | 8 | 1 | Ann A (8) |" in report
    assert "## What this does not show" in report


def test_no_real_winner_is_read_when_the_synthetic_check_fails(tmp_path, monkeypatch):
    races(("e1", 2012, "first", "one_day")).write_parquet(tmp_path / "races.parquet")
    finishes(("f1", "e1", "flat")).write_parquet(tmp_path / "finishes.parquet")
    monkeypatch.setattr(module, "TABLES_PATH", tmp_path)

    # There is no results table: reading one would raise another error.
    with pytest.raises(SyntheticCheckError):
        main()
