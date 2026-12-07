import polars as pl
import pytest

from cycling_ratings.ingest import audit
from cycling_ratings.ingest.audit import RiderMatching, rows_per_year, year_changes
from cycling_ratings.ingest.report import (
    GO,
    NO_GO,
    WATCH,
    SourceFile,
    build_report,
    main,
    overall,
    verdict_a1,
    verdict_a2,
    verdict_a3,
    verdict_a4,
    verdict_a5,
    verdict_a6,
    verdict_a7,
    verdict_a9,
)
from cycling_ratings.ingest.scope import Season2021Coverage
from cycling_ratings.ingest.uci import ChecksumError


def test_rows_are_counted_per_year_including_unreadable_years():
    frame = pl.LazyFrame({"year": [2019, 2018, 2019, None]}, schema={"year": pl.Int64})

    assert rows_per_year(frame).to_dicts() == [
        {"year": None, "rows": 1},
        {"year": 2018, "rows": 1},
        {"year": 2019, "rows": 2},
    ]


def test_years_that_are_not_contiguous_in_the_file_are_counted_as_changes():
    frame = pl.LazyFrame({"year": [2021, 2021, 2020, 2020, 2019, 2020]})

    assert year_changes(frame) == 3


@pytest.mark.parametrize(("columns", "verdict"), [([], NO_GO), (["when"], GO)])
def test_a1_needs_a_date_column(columns, verdict):
    assert verdict_a1(columns) == verdict


@pytest.mark.parametrize(
    ("stage_columns", "name_share", "verdict"),
    [([], 0.0, NO_GO), ([], 0.949, NO_GO), ([], 0.95, GO), (["stage"], 0.0, GO)],
)
def test_a2_needs_an_identifiable_stage(stage_columns, name_share, verdict):
    assert verdict_a2(stage_columns, name_share) == verdict


def tiers(years, missing=()):
    rows = [
        {"year": year, "tier": tier, "rows": 10}
        for year in years
        for tier in ("first", "second")
        if (year, tier) not in missing
    ]
    return pl.DataFrame(rows, schema={"year": pl.Int64, "tier": pl.String, "rows": pl.Int64})


def test_a3_needs_both_tiers_in_every_season_up_to_2020():
    assert verdict_a3(tiers(range(2010, 2021))) == GO
    assert verdict_a3(tiers(range(2010, 2021), missing={(2015, "second")})) == NO_GO
    assert verdict_a3(tiers(range(2010, 2020))) == NO_GO


@pytest.mark.parametrize(
    ("share", "assessable", "verdict"),
    [(0.94, True, NO_GO), (0.95, True, GO), (0.97, False, WATCH), (0.9, False, NO_GO)],
)
def test_a4_needs_95_percent_of_complete_top_20(share, assessable, verdict):
    assert verdict_a4(share, assessable) == verdict


@pytest.mark.parametrize(
    ("anomalies", "rows", "verdict"), [(0, 1000, GO), (2, 100_000, WATCH), (50, 1000, NO_GO)]
)
def test_a5_tolerates_a_handful_of_unexplained_codes(anomalies, rows, verdict):
    assert verdict_a5(anomalies, rows) == verdict


def coverage(scope_rows):
    return Season2021Coverage(10, scope_rows, 1, "Race", pl.DataFrame())


def test_a6_is_watched_while_the_file_stops_in_october():
    assert verdict_a6(coverage(0)) == NO_GO
    assert verdict_a6(coverage(5)) == WATCH


@pytest.mark.parametrize(
    ("rate", "verdict"), [(0.0099, GO), (0.01, WATCH), (0.05, WATCH), (0.051, NO_GO)]
)
def test_a7_limits_the_share_of_ambiguous_rows(rate, verdict):
    assert verdict_a7(rate) == verdict


def test_a9_needs_the_published_file_and_the_2021_rows():
    assert verdict_a9(True, 100) == GO
    assert verdict_a9(False, 100) == NO_GO
    assert verdict_a9(True, 0) == NO_GO


def test_the_audit_is_blocked_by_a1_a2_or_a4_only():
    verdicts = {"A1": GO, "A2": GO, "A3": NO_GO, "A4": WATCH, "A5": GO}
    assert overall(verdicts) == GO
    assert overall({**verdicts, "A4": NO_GO}) == NO_GO
    assert overall({**verdicts, "A1": NO_GO}) == NO_GO


def test_a_rider_matching_with_no_usable_row_has_no_ambiguity():
    assert RiderMatching(0, 0, 0, 0, 0, 0, 0, 0).ambiguity_rate == 0.0


SOURCE = SourceFile(name="results.csv", size=100, sha256="abc")


def race(year, competition, ranks=range(1, 26), **extra):
    return [
        {"year": year, "competition": competition, "rank": str(rank), **extra} for rank in ranks
    ]


def small_file(make_results, *season_2021_rows):
    """2021 outnumbers the other rows, so that anything computed over it shows."""
    return make_results(
        *race(2018, "Race A"),
        *race(2018, "Race B", classification="2.HC - Stages - Hors Class"),
        *race(2019, "Race A"),
        *(season_2021_rows or race(2021, "Race Z", ranks=range(1, 101))),
    )


def test_the_report_answers_every_point_and_ends_with_a_verdict(make_results):
    report = build_report(small_file(make_results), SOURCE, published=SOURCE)

    for point in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A9"):
        assert f"## {point}" in report
    assert report.count("**Verdict:") == 8
    assert "## Conclusion" in report


def test_the_report_depends_on_nothing_but_the_metadata_of_2021(make_results, beyond_metadata):
    ranks = ["-1", "0", "DNF", "225714", "7", "7"]
    results = ["DNF", "DNS", "DSQ", "OTL", "LAP", "2021-07-14"]
    marked_rows = [
        {
            **beyond_metadata,
            "year": 2021,
            "competition": "Race Z",
            "rank": ranks[index % len(ranks)],
            "result": results[index % len(results)],
        }
        for index in range(100)
    ]

    plain = build_report(small_file(make_results), SOURCE, published=SOURCE)
    marked = build_report(small_file(make_results, *marked_rows), SOURCE, published=SOURCE)

    assert plain == marked
    assert "SECRET" not in marked


def test_checks_that_see_the_whole_file_get_2021_without_its_standings(make_results, monkeypatch):
    seen = []
    count_rows = audit.rows_per_year

    def spy(frame):
        seen.append(frame.collect())
        return count_rows(frame)

    monkeypatch.setattr(audit, "rows_per_year", spy)
    build_report(small_file(make_results), SOURCE, published=SOURCE)

    season = seen[0].filter(pl.col("year") == 2021)
    assert season.height == 100
    assert season["rank"].null_count() == season["fullname"].null_count() == 100


def test_the_reason_given_for_a4_follows_its_verdict(make_results):
    short = make_results(*race(2018, "Short race", ranks=range(1, 11)))

    report = build_report(short, SOURCE, published=SOURCE)

    assert "below the 95% threshold" in report
    assert "meet the 95% threshold" not in report


def test_the_report_says_how_often_the_file_lists_a_withdrawal(make_results):
    frame = make_results(
        *race(2018, "Race A"),
        *race(2019, "Race A", ranks=range(1, 25)),
        *race(2019, "Race A", ranks=[25], result="DNF"),
    )

    report = build_report(frame, SOURCE, published=SOURCE)

    assert "1 of 2 one-day finishes" in report
    assert (
        "Seasons without any: 2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2020" in report
    )


def test_a_file_with_another_checksum_is_not_audited(tmp_path):
    raw = tmp_path / "results.csv"
    raw.write_text("year\n2018\n", encoding="utf-8")
    report = tmp_path / "audit.md"

    with pytest.raises(ChecksumError):
        main(raw_path=raw, report_path=report, expected="0" * 64)

    assert not report.exists()
