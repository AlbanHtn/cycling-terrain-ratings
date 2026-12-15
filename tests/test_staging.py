from dataclasses import replace
from datetime import date

import polars as pl
import pytest

from cycling_ratings.ingest.scope import in_scope
from cycling_ratings.ingest.wikipedia import Page
from cycling_ratings.staging.build import build
from cycling_ratings.staging.checks import StagingError, validate
from cycling_ratings.staging.report import render

STAGE_RACE = "2.UWT - Stages - UCI WorldTour"
ONE_DAY = "1.UWT - 1 day - UCI WorldTour"

TOUR_PAGE = """{{Infobox cycling race report
| date = 1–3 May 2015
}}
{| class="wikitable"
! Stage !! Date !! Type !! Winner
|-
| 1 || 1 May || Flat stage || [[Ann Alpha]]
|-
| 2 || 2 May || Hilly stage || [[Chris Beta]]
|-
| 3 || 3 May || Hilly stage || [[Carl Gamma]]
|}"""

CLASSIC_PAGE = """{{Infobox cycling race report
| date = 7 June 2015
}}"""

TABLE = {
    "Tour A": ["Tour A"],
    "Classic B": ["Classic B"],
    "Tour C": ["Tour C"],
}

CATALOGUE = {"Classic B": "cobbles"}

PAGES = {
    "2015 Tour A": Page("2015 Tour A", 1, TOUR_PAGE),
    "2015 Classic B": Page("2015 Classic B", 2, CLASSIC_PAGE),
    "2015 Tour C": None,
}


def standing(winner, competition, classification, points="NA", time="4:00:00", riders=12):
    """A standing of `riders` rows. The others have the same names in every standing."""
    names = [
        winner,
        *(f"Rider {letter} PELOTON" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[: riders - 1]),
    ]
    return [
        {
            "competition": competition,
            "classification": classification,
            "year": 2015,
            "rank": str(rank),
            "fullname": name,
            "result": time,
            "points": points if rank == 1 else "NA",
        }
        for rank, name in enumerate(names, start=1)
    ]


def stage(winner, competition="Tour A", **options):
    return standing(winner, competition, STAGE_RACE, points="60,00", **options)


@pytest.fixture
def built(make_results):
    def run(*standings):
        rows = [row for block in standings for row in block]
        history = in_scope(make_results(*rows).with_row_index("row")).collect()
        return build(history, TABLE, PAGES, aliases={}, catalogue=CATALOGUE)

    return run


def tour(*extra):
    return [
        stage("Ann ALPHA"),
        stage("Christopher BETA"),
        *extra,
        stage("Carl GAMMA"),
    ]


def excluded(staging, reason):
    return staging.excluded.filter(pl.col("reason") == reason)["count"].sum()


def test_a_one_day_race_is_one_finish_of_a_dated_edition(built):
    staging = built(standing("Ann ALPHA", "Classic B", ONE_DAY))

    assert staging.races.to_dicts() == [
        {
            "edition_id": "2015-classic-b",
            "year": 2015,
            "competition": "Classic B",
            "tier": "first",
            "kind": "one_day",
            "start_date": date(2015, 6, 7),
            "end_date": date(2015, 6, 7),
            "date_source": "edition page",
        }
    ]
    finish = staging.finishes.to_dicts()[0]
    assert (finish["finish_id"], finish["stage_order"], finish["stage_check"]) == (
        "2015-classic-b",
        None,
        None,
    )
    assert finish["riders"] == 12
    winner = staging.results.filter(pl.col("rank") == 1)["rider_id"].item()
    assert winner == "alpha-ann-fra"


def test_stages_are_numbered_in_order_and_tied_to_the_listed_stages(built):
    finishes = built(*tour()).finishes

    assert finishes.select("finish_id", "stage_order", "stage_label", "stage_check").rows() == [
        ("2015-tour-a-01", 1, "1", "name"),
        ("2015-tour-a-02", 2, "2", "position"),
        ("2015-tour-a-03", 3, "3", "name"),
    ]


def test_each_finish_has_a_class_or_is_marked_without_one(built):
    time_trial = stage("Zed OTHER", competition="Tour C")
    for row in time_trial:
        row["discipline"] = "Individual Time Trial"

    staging = built(
        *tour(),
        standing("Ann ALPHA", "Classic B", ONE_DAY),
        time_trial,
        stage("Carl GAMMA", competition="Tour C"),
    )

    assert staging.finishes.select("finish_id", "terrain", "terrain_source").rows() == [
        ("2015-classic-b", "cobbles", "catalogue"),
        ("2015-tour-a-01", "flat", "stage list"),
        ("2015-tour-a-02", "hilly", "stage list"),
        ("2015-tour-a-03", "hilly", "stage list"),
        ("2015-tour-c-01", "itt", "discipline"),
        ("2015-tour-c-02", None, "none"),
    ]
    validate(staging)


def test_the_listed_types_are_kept_apart_with_their_page_and_revision(built):
    staging = built(stage("Ann ALPHA"))

    assert staging.stage_types.rows() == [
        ("2015-tour-a", 0, "1", "flat", "2015 Tour A", 1),
        ("2015-tour-a", 1, "2", "hilly", "2015 Tour A", 1),
        ("2015-tour-a", 2, "3", "hilly", "2015 Tour A", 1),
    ]


def test_a_standing_the_list_does_not_match_is_left_out(built):
    staging = built(*tour(), stage("Zed OTHER"))

    assert staging.finishes["stage_order"].to_list() == [1, 2, 3]
    assert excluded(staging, "not in the stage list") == 1


def test_a_general_classification_is_not_taken_for_a_stage(built):
    staging = built(*tour(stage("Ann ALPHA", time="12:00:00")))

    assert staging.finishes.height == 3
    assert excluded(staging, "running total") == 1


def test_without_a_list_the_stages_are_kept_and_marked(built):
    staging = built(
        stage("Ann ALPHA", competition="Tour C"), stage("Carl GAMMA", competition="Tour C")
    )

    assert staging.finishes["stage_check"].to_list() == ["unlisted", "unlisted"]
    race = staging.races.to_dicts()[0]
    assert (race["start_date"], race["end_date"], race["date_source"]) == (None, None, None)


def test_riders_who_did_not_finish_are_left_out_and_lapped_ones_kept(built):
    block = standing("Ann ALPHA", "Classic B", ONE_DAY)
    block[10]["result"] = "DNF"
    block[11]["result"] = "LAP"

    staging = built(block)

    assert staging.results["rank"].to_list() == [*range(1, 11), 12]
    assert excluded(staging, "did not finish") == 1


def test_a_rider_listed_twice_in_a_finish_is_left_out_of_it(built):
    block = standing("Ann ALPHA", "Classic B", ONE_DAY)
    block[11]["fullname"] = block[10]["fullname"]

    staging = built(block)

    assert staging.results.height == 10
    assert excluded(staging, "listed twice") == 2
    assert staging.riders.height == 10


def test_results_keep_the_time_the_file_writes(built):
    staging = built(standing("Ann ALPHA", "Classic B", ONE_DAY, time="4:00:00"))

    assert staging.results["result"].unique().to_list() == ["4:00:00"]
    validate(staging)


def test_sound_tables_pass_the_checks(built):
    validate(built(*tour(), standing("Ann ALPHA", "Classic B", ONE_DAY)))


@pytest.mark.parametrize(
    ("table", "change", "message"),
    [
        ("results", lambda t: pl.concat([t, t.head(1)]), "results"),
        ("results", lambda t: t.with_columns(rider_id=pl.lit("nobody")), "without a rider"),
        ("results", lambda t: t.filter(pl.col("rank") != 1), "without a winner"),
        ("finishes", lambda t: t.with_columns(edition_id=pl.lit("2015-x")), "without an edition"),
        ("finishes", lambda t: t.filter(pl.col("stage_order") != 2), "numbered"),
        ("races", lambda t: t.with_columns(end_date=pl.lit(date(2015, 4, 1))), "races"),
        ("races", lambda t: t.with_columns(end_date=pl.lit(date(2015, 5, 1))), "days"),
        ("riders", lambda t: t.with_columns(country=pl.lit("France")), "riders"),
        ("finishes", lambda t: t.with_columns(terrain=pl.lit("gravel")), "finishes"),
        ("finishes", lambda t: t.with_columns(terrain=pl.lit(None, pl.String)), "class"),
        ("stage_types", lambda t: pl.concat([t, t.head(1)]), "stage_types"),
    ],
)
def test_a_broken_table_is_refused(built, table, change, message):
    staging = built(*tour())
    broken = replace(staging, **{table: change(getattr(staging, table))})

    with pytest.raises(StagingError, match=message):
        validate(broken)


def test_the_report_counts_what_is_kept_and_what_is_left_out(built):
    staging = built(*tour(), stage("Zed OTHER"), standing("Ann ALPHA", "Classic B", ONE_DAY))

    report = render(staging)

    assert "| 2015 | 2 | 0 | 1 | 2 | 1 | 0 | 48 |" in report
    assert "| not in the stage list | 1 |" in report
    assert "| first | one_day | 1 | 0.0% |" in report
    assert "| 2015 | 1 | 2 | 0 | 0 | 1 | 0 |" in report
    assert "Of 4 dated finishes, 0 have no class." in report
    assert render(staging) == report


def test_the_report_gives_the_verdict_on_places_one_to_twenty(built):
    short = built(*tour(), standing("Ann ALPHA", "Classic B", ONE_DAY))
    full = built(standing("Ann ALPHA", "Classic B", ONE_DAY, riders=20))

    assert "0.0% (0 of 4), under the 95% of A4: NO-GO" in render(short)
    assert "100.0% (1 of 1), at least the 95% of A4: GO" in render(full)
    assert "| 3 | 1 | 0.0% |" in render(short)


def test_the_report_counts_the_gaps_at_the_finish(built):
    classic = standing("Ann ALPHA", "Classic B", ONE_DAY, riders=20)
    classic[5]["result"] = "3:00:00"

    report = render(built(*tour(), classic))

    assert "## Gaps at the finish" in report
    assert "| Status | Results | Share | Share without the restored rows |" in report
    assert "| ok | 55 | 98.2% | 98.2% |" in report
    assert "| contradicts_rank | 1 | 1.8% | 1.8% |" in report
    assert "| unreadable | 0 | 0.0% | 0.0% |" in report
    assert "| Season | Finishes | Usable | Check | Insufficient |" in report
    assert "| 2015 | 4 | 3 | 1 | 0 |" in report
    assert "ranks 1 to 20 has a gap: 0.0% (0 of 1)." in report
    assert "Without the restored rows: 0.0% (0 of 1)." in report


def test_the_report_gives_no_share_of_gaps_without_a_long_finish(built):
    assert "ranks 1 to 20 has a gap: none (0 of 0)." in render(built(*tour()))


def holed_tour():
    """The third place of the last stage is a row the file already holds."""
    first, second, third = tour()
    for block in (first, third):
        for row in block[1:]:
            row["result"] = "+00"
    first[2]["fullname"] = "Dina DELTA"
    del third[2]
    return [first, second, third]


def test_a_missing_row_is_restored_and_marked(built):
    staging = built(*holed_tour())

    restored = staging.results.filter(pl.col("restored"))
    assert restored.select("finish_id", "rider_id", "rank", "result").rows() == [
        ("2015-tour-a-03", "delta-dina-fra", 3, "+00")
    ]
    assert staging.finishes.filter(pl.col("finish_id") == "2015-tour-a-03")["riders"].item() == 12
    validate(staging)


def test_the_report_checks_the_restored_rows_against_the_stage_results(built, make_results):
    names = ["Carl GAMMA", "Rider A PELOTON", "Dina DELTA", "Rider C PELOTON", "Rider D PELOTON"]
    results = "\n".join(
        f"{{{{cyclingresult|{place}|[[{name.title()}]]|FRA|team|s.t.}}}}"
        for place, name in enumerate(names, start=1)
    )
    page = (
        TOUR_PAGE
        + "\n{{cyclingresult start|title=Result of Stage 3}}\n"
        + results
        + "\n{{cyclingresult end}}"
    )
    rows = [row for block in holed_tour() for row in block]
    history = in_scope(make_results(*rows).with_row_index("row")).collect()
    pages = {**PAGES, "2015 Tour A": Page("", 1, page)}
    staging = build(history, TABLE, pages, aliases={}, catalogue=CATALOGUE)

    report = render(staging)

    assert "1 rows restored, 1 of them in places 1 to 20." in report
    assert "| Stages with a result table | 1 |" in report
    assert "| Places the file lacks | 1 |" in report
    assert "| Restored with the same rider | 1 |" in report
    assert "| Restored with another rider | 0 |" in report
    assert "Without the restored rows: 0.0%." in report


def in_season(staging, year):
    races = staging.races.with_columns(
        year=pl.lit(year, pl.Int64),
        start_date=pl.col("start_date").dt.replace(year=year),
        end_date=pl.col("end_date").dt.replace(year=year),
    )
    return replace(staging, races=races)


def test_the_tables_of_the_test_season_pass_the_checks(built):
    validate(in_season(built(*tour()), 2021))


def test_a_season_after_the_test_season_is_refused(built):
    with pytest.raises(StagingError, match="races"):
        validate(in_season(built(*tour()), 2022))
