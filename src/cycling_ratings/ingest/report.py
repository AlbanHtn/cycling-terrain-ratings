"""Runs the audit and writes reports/data_audit.md."""

from dataclasses import dataclass
from pathlib import Path

import polars as pl

from cycling_ratings.ingest import audit
from cycling_ratings.ingest.scope import (
    Season2021Coverage,
    classes_by_year,
    mask_test_season,
    read_results,
    season_2021_coverage,
)
from cycling_ratings.ingest.uci import FILENAME, RAW_PATH, SHA256, verify
from cycling_ratings.splits import load_seasons

GO, NO_GO, WATCH = "GO", "NO-GO", "WATCH"
BLOCKING = ("A1", "A2", "A4")
SEASONS = range(2010, 2021)
REPORT_PATH = Path("reports/data_audit.md")

# Races in the order of a normal season, used to read the order of the file.
CALENDAR = [
    ("Tour Down Under", r"Tour Down Under"),
    ("Paris-Nice", r"^Paris ?- ?Nice"),
    ("Milano-Sanremo", r"Milano ?- ?Sanremo"),
    ("Tour of Flanders", r"^Ronde van Vlaanderen"),
    ("Paris-Roubaix", r"^Paris ?- ?Roubaix"),
    ("Giro d'Italia", r"^Giro d'Italia"),
    ("Tour de France", r"^Tour de France$"),
    ("Vuelta a Espana", r"^(La )?Vuelta (ciclista )?a Espa"),
    ("Il Lombardia", r"^Il Lombardia|^Giro di Lombardia"),
]
# Stages of the 2018 Tour de France, to compare with the finishes the file shows.
REFERENCE_EDITION = (2018, "Tour de France", 21)


@dataclass(frozen=True)
class SourceFile:
    name: str
    size: int
    sha256: str


MENDELEY_V2 = SourceFile(FILENAME, 727_417_652, SHA256)


def verdict_a1(date_columns: list[str]) -> str:
    return GO if date_columns else NO_GO


def verdict_a2(stage_columns: list[str], name_share: float) -> str:
    return GO if stage_columns or name_share >= 0.95 else NO_GO


def verdict_a3(tiers: pl.DataFrame) -> str:
    present = {(row["year"], row["tier"]) for row in tiers.filter(pl.col("rows") > 0).to_dicts()}
    needed = [(year, tier) for year in SEASONS for tier in ("first", "second")]
    return GO if all(key in present for key in needed) else NO_GO


def verdict_a4(one_day_share: float, stages_assessable: bool) -> str:
    if one_day_share < 0.95:
        return NO_GO
    return GO if stages_assessable else WATCH


def verdict_a5(anomalies: int, scope_rows: int) -> str:
    if anomalies == 0:
        return GO
    return WATCH if anomalies / scope_rows <= 0.0001 else NO_GO


def verdict_a6(coverage: Season2021Coverage) -> str:
    return WATCH if coverage.scope_rows > 0 else NO_GO


def verdict_a7(ambiguity_rate: float) -> str:
    if ambiguity_rate < 0.01:
        return GO
    return WATCH if ambiguity_rate <= 0.05 else NO_GO


def verdict_a9(matches_published: bool, rows_2021: int) -> str:
    return GO if matches_published and rows_2021 > 0 else NO_GO


def overall(verdicts: dict[str, str]) -> str:
    return NO_GO if any(verdicts[point] == NO_GO for point in BLOCKING) else GO


def pct(share: float) -> str:
    return f"{100 * share:.1f}%"


def count(value: int | None) -> str:
    return "n/a" if value is None else f"{value:,}"


def table(headers: list[str], rows: list[list]) -> str:
    def cell(value) -> str:
        return str(value).replace("|", "/")

    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def class_table(history_classes: pl.DataFrame, coverage: Season2021Coverage) -> str:
    in_2021 = coverage.classes.with_columns(pl.lit(2021, dtype=pl.Int64).alias("year"))
    combined = pl.concat([history_classes, in_2021.select(history_classes.columns)])
    wide = combined.pivot(
        on="year", index=["tier", "classification", "class_code"], values="rows"
    ).sort("tier", "classification", "class_code")
    years = sorted((name for name in wide.columns if name.isdigit()), key=int)
    rows = [
        [row["tier"], row["classification"], row["class_code"]]
        + [count(row[year]) if row[year] is not None else "" for year in years]
        for row in wide.to_dicts()
    ]
    return table(["tier", "classification", "class_code", *years], rows)


def verdict_line(verdict: str, reason: str) -> str:
    return f"**Verdict: {verdict}.** {reason}"


@dataclass(frozen=True)
class Checks:
    columns: list[str]
    rows_by_year: pl.DataFrame
    year_changes: int
    date_columns: list[str]
    calendar: pl.DataFrame
    stage_columns: list[str]
    stage_name_share: float
    classes: pl.DataFrame
    coverage: Season2021Coverage
    finishes: pl.DataFrame
    anomalies: pl.DataFrame
    file_anomalies: pl.DataFrame
    status: pl.DataFrame
    riders: audit.RiderMatching
    ages: audit.AgeReading
    source: SourceFile
    published: SourceFile


def run_checks(frame: pl.LazyFrame, source: SourceFile, published: SourceFile) -> Checks:
    frame = mask_test_season(frame)
    history = load_seasons(frame, SEASONS)
    scope = audit.in_scope(history)
    return Checks(
        columns=frame.collect_schema().names(),
        rows_by_year=audit.rows_per_year(frame),
        year_changes=audit.year_changes(frame),
        date_columns=audit.date_like_columns(history),
        calendar=audit.calendar_order(history, CALENDAR),
        stage_columns=audit.stage_columns(frame.collect_schema().names()),
        stage_name_share=audit.stage_name_share(history),
        classes=classes_by_year(history),
        coverage=season_2021_coverage(frame, CALENDAR),
        finishes=audit.finish_blocks(history).collect(engine="streaming"),
        anomalies=audit.rank_anomalies(scope),
        file_anomalies=audit.rank_anomalies(history),
        status=audit.status_results(scope),
        riders=audit.rider_matching(history),
        ages=audit.age_reading(history),
        source=source,
        published=published,
    )


def one_day_share(finishes: pl.DataFrame) -> tuple[int, int]:
    one_day = finishes.filter(pl.col("kind") == "one_day")
    return one_day.height, one_day.filter(pl.col("top20") == 20).height


def scope_rows_by_year(classes: pl.DataFrame) -> pl.DataFrame:
    return (
        classes.filter(pl.col("tier") != "excluded")
        .group_by("year", "tier")
        .agg(pl.col("rows").sum())
        .sort("year", "tier")
    )


def verdicts_of(checks: Checks) -> dict[str, str]:
    finishes, complete = one_day_share(checks.finishes)
    anomalies = checks.anomalies["rows"].sum() if checks.anomalies.height else 0
    scope_rows = scope_rows_by_year(checks.classes)["rows"].sum()
    return {
        "A1": verdict_a1(checks.date_columns),
        "A2": verdict_a2(checks.stage_columns, checks.stage_name_share),
        "A3": verdict_a3(scope_rows_by_year(checks.classes)),
        "A4": verdict_a4(complete / finishes if finishes else 0.0, stages_assessable=False),
        "A5": verdict_a5(anomalies, scope_rows),
        "A6": verdict_a6(checks.coverage),
        "A7": verdict_a7(checks.riders.ambiguity_rate),
        "A9": verdict_a9(checks.source == checks.published, checks.coverage.rows),
    }


def section_a1(checks: Checks, verdict: str) -> str:
    in_order = checks.calendar.filter(pl.col("year") < 2020)
    ordered = in_order.filter(pl.col("in_order")).height
    known_years = checks.rows_by_year.filter(pl.col("year").is_not_null())
    unreadable = checks.rows_by_year.filter(pl.col("year").is_null())["rows"].sum()
    rows_2009 = checks.rows_by_year.filter(pl.col("year") == 2009)["rows"].sum()
    return "\n\n".join(
        [
            "## A1. Date of each race and stage",
            "The file has 18 columns: " + ", ".join(f"`{name}`" for name in checks.columns) + ".",
            f"Columns whose values look like calendar dates, seasons 2010-2020: "
            f"{', '.join(checks.date_columns) or 'none'}.",
            "The year column is the only time information. Sanity checks on it: "
            f"{count(unreadable)} rows have no readable year; the file holds "
            f"{known_years.height} seasons and the year changes {checks.year_changes} times "
            f"along it ({known_years.height - 1} if each season is one block); "
            f"{count(rows_2009)} rows belong to 2009, outside the scope.",
            "The file seems to list the races of a season from the latest to the earliest. "
            "Nine races with a fixed place in the calendar were looked up in each season "
            "(Tour Down Under, Paris-Nice, Milano-Sanremo, Tour of Flanders, Paris-Roubaix, "
            "Giro d'Italia, Tour de France, Vuelta, Il Lombardia). The order holds when each "
            "race found appears further up the file than the ones before it in the calendar. "
            "Some are not found in some seasons, because the name of the race changes:",
            table(
                ["year", "races found (of 9)", "file order matches the calendar"],
                [
                    [row["year"], row["found"], row["in_order"]]
                    for row in checks.calendar.to_dicts()
                ],
            ),
            f"The order holds in {ordered} of {in_order.height} seasons from 2010 to 2019 "
            "(2020 is not expected to follow it: its calendar was rearranged). The order tells "
            "which race came first, not when it took place, and says nothing about the order "
            "of the stages inside a race.",
            verdict_line(
                verdict,
                "A column holds dates."
                if verdict == GO
                else "On this file alone: no column holds a date, so 0% of finishes carry one, "
                f"and the file order follows the calendar in {ordered} of {in_order.height} "
                "seasons, too irregular to date races by itself. Whether dates can be rebuilt "
                "for 95% of finishes with another source was not assessed (point A8, postponed "
                "to the start of phase 3).",
            ),
        ]
    )


def section_a2(checks: Checks, verdict: str) -> str:
    editions = audit.blocks_per_edition(checks.finishes.lazy())
    year, name, stages = REFERENCE_EDITION
    reference = checks.finishes.filter(
        (pl.col("year") == year) & (pl.col("competition") == name)
    ).height
    disciplines = (
        checks.finishes.filter(pl.col("kind") == "stages")
        .group_by("year", "competition")
        .agg(pl.col("discipline").n_unique().alias("disciplines"))
    )
    with_both = disciplines.filter(pl.col("disciplines") > 1).height
    return "\n\n".join(
        [
            "## A2. Stages inside a race",
            f"Columns whose name refers to a stage: {', '.join(checks.stage_columns) or 'none'}. "
            f"Share of stage-race editions whose competition name says which stage it is: "
            f"{pct(checks.stage_name_share)}.",
            "`discipline` sets individual time trials apart from road stages: "
            f"{count(with_both)} of {count(disciplines.height)} stage-race editions have both. "
            "Nothing else separates the standings of a race: no column numbers the stages or "
            "tells a stage from the general, points or mountain classification. A new finish "
            "is counted where the rank goes down or a second rank 1 appears, so that riders "
            "sharing another rank stay together. Finishes per edition:",
            table(
                ["kind", "editions", "median finishes", "max finishes", "editions with one finish"],
                [
                    [
                        row["kind"],
                        count(row["editions"]),
                        row["median_blocks"],
                        count(row["max_blocks"]),
                        pct(row["share_single_block"]),
                    ]
                    for row in editions.to_dicts()
                ],
            ),
            f"For example, the {year} {name} has {stages} stages and the file shows {reference} "
            "separate standings under that name.",
            verdict_line(
                verdict,
                "Stages can be identified."
                if verdict == GO
                else "For stage races neither a stage number nor a stage name exists, so stages "
                "cannot be identified from this file alone.",
            ),
        ]
    )


def section_a3(checks: Checks, verdict: str) -> str:
    per_year = scope_rows_by_year(checks.classes).pivot(on="tier", index="year", values="rows")
    return "\n\n".join(
        [
            "## A3. Race classes per season",
            "Elite men, road races and individual time trials, rows per `classification` and "
            "`class_code` (the code is the class repeated without its label; it does not separate "
            "the tiers). The tier is read from the classification: first tier is ProTour or "
            "WorldTour (`UWT`; `CPE`, `AU1` and the historic classes in 2010); second tier is "
            ".HC up to 2019 and ProSeries from 2020. Other classes are marked `excluded`. "
            "The 2021 column only counts rows.",
            class_table(checks.classes, checks.coverage),
            "Rows in the scope per season:",
            table(
                ["year", "first tier", "second tier"],
                [
                    [row["year"], count(row.get("first")), count(row.get("second"))]
                    for row in per_year.sort("year").to_dicts()
                ],
            ),
            verdict_line(
                verdict,
                "Both tiers are present every season from 2010 to 2020."
                if verdict == GO
                else "A tier is missing in at least one season.",
            ),
        ]
    )


def section_a4(checks: Checks, verdict: str) -> str:
    one_day = checks.finishes.filter(pl.col("kind") == "one_day")
    stages = checks.finishes.filter(pl.col("kind") == "stages")
    by_year = (
        one_day.group_by("year")
        .agg(pl.len().alias("finishes"), (pl.col("top20") == 20).sum().alias("complete"))
        .sort("year")
    )
    finishes, complete = one_day_share(checks.finishes)
    stage_complete = stages.filter(pl.col("top20") == 20).height
    return "\n\n".join(
        [
            "## A4. Completeness of the standings",
            "A finish has a complete top 20 when ranks 1 to 20 are all present. One-day races "
            "in the scope, per season:",
            table(
                ["year", "finishes", "top 20 complete", "share"],
                [
                    [
                        row["year"],
                        row["finishes"],
                        row["complete"],
                        pct(row["complete"] / row["finishes"]),
                    ]
                    for row in by_year.to_dicts()
                ],
            ),
            f"Over the period: {count(complete)} of {count(finishes)} one-day finishes "
            f"({pct(complete / finishes) if finishes else 'n/a'}). Finishes with fewer than 20 "
            f"rows: {count(one_day.filter(pl.col('n') < 20).height)}.",
            f"Stage races: the file shows {count(stages.height)} standings, of which "
            f"{count(stage_complete)} have a complete top 20. This figure mixes stages, general "
            "and secondary classifications, so it says nothing about stages themselves (see A2).",
            verdict_line(
                verdict,
                (
                    "One-day races are below the 95% threshold."
                    if verdict == NO_GO
                    else "One-day races meet the 95% threshold."
                )
                + " The stage races cannot be assessed until their stages can be identified.",
            ),
        ]
    )


def anomaly_rows(anomalies: pl.DataFrame, kind: str) -> int:
    return anomalies.filter(pl.col("kind") == kind)["rows"].sum()


def withdrawals_in_one_day(finishes: pl.DataFrame) -> tuple[int, int]:
    one_day = finishes.filter(pl.col("kind") == "one_day")
    return one_day.filter(pl.col("statuses") > 0).height, one_day.height


def section_a5(checks: Checks, verdict: str) -> str:
    finishes = checks.finishes
    with_status, one_day_finishes = withdrawals_in_one_day(finishes)
    median_rows = finishes.filter(pl.col("kind") == "one_day")["n"].median()
    seasons_with = set(finishes.filter(pl.col("statuses") > 0)["year"].to_list())
    seasons_without = [str(year) for year in SEASONS if year not in seasons_with]
    all_status = [
        f"{row['year']} {row['competition']} ({count(row['n'])} rows)"
        for row in finishes.filter(pl.col("statuses") == pl.col("n"))
        .sort("year", "competition")
        .to_dicts()
    ]
    file = checks.file_anomalies
    negative_results = sorted(
        file.filter(pl.col("kind") == "negative")["result"].unique().to_list()
    )
    in_scope_table = (
        table(
            ["kind", "rank", "result", "rows"],
            [
                [row["kind"], row["rank"], row["result"], count(row["rows"])]
                for row in checks.anomalies.head(10).to_dicts()
            ],
        )
        if checks.anomalies.height
        else "None."
    )
    return "\n\n".join(
        [
            "## A5. Withdrawals and rank codes",
            "The file has no code book. Over the whole file, seasons 2010-2020 and all "
            f"disciplines: {count(anomaly_rows(file, 'negative'))} rows have a negative rank "
            f"(`result`: {', '.join(negative_results) or 'none'}), "
            f"{count(anomaly_rows(file, 'non_numeric'))} a rank that is not a number, "
            f"{count(anomaly_rows(file, 'zero'))} a rank of zero and "
            f"{count(anomaly_rows(file, 'above_1000'))} a rank above 1,000. In the scope "
            "(`above_1000` marks ranks that are positions only in form):",
            in_scope_table,
            "Status codes written in `result`, in the scope, and the share of those rows that "
            "still have a positive rank:",
            table(
                ["result", "rows", "positive rank"],
                [
                    [row["result"], count(row["rows"]), pct(row["positive_rank_share"])]
                    for row in checks.status.to_dicts()
                ],
            ),
            "Withdrawals are not coded in `rank`: rows with a status in `result` keep a "
            "position. The meaning of the codes is inferred, not documented, and a status "
            "cannot be removed blindly. Finishes in which every row carries one, winner "
            f"included: {', '.join(all_status) or 'none'}.",
            "The standings list almost only the riders who were classified. In the scope, "
            f"{count(finishes['statuses'].sum())} of {count(finishes['n'].sum())} rows carry a "
            f"status, and {count(with_status)} of {count(one_day_finishes)} one-day finishes "
            f"list at least one (median finish: {count(int(median_rows or 0))} rows). Seasons "
            f"without any: {', '.join(seasons_without) or 'none'}. The file therefore gives no "
            "start list. The riders of a race are known only once it is over, so taking them "
            "as the field of a forecast would use information from after the start.",
            verdict_line(
                verdict,
                {
                    GO: "Every rank is a position.",
                    WATCH: "At most 0.01% of rows have a rank that is not a position.",
                    NO_GO: "More than 0.01% of rows have a rank that is not a position.",
                }[verdict]
                + " The verdict covers the rank codes only, not the missing withdrawals.",
            ),
        ]
    )


def section_a6(checks: Checks, verdict: str) -> str:
    coverage = checks.coverage
    present = [label for label, _ in CALENDAR if coverage.races.get(label)]
    missing = [label for label, _ in CALENDAR if not coverage.races.get(label)]
    return "\n\n".join(
        [
            "## A6. Coverage of 2021",
            "Counts and race names only: no standing and no rider name was read for 2021.",
            table(
                [
                    "rows in 2021",
                    "rows in the scope",
                    "competitions in the scope",
                    "first in the file",
                ],
                [
                    [
                        count(coverage.rows),
                        count(coverage.scope_rows),
                        count(coverage.scope_competitions),
                        coverage.last_competition or "none",
                    ]
                ],
            ),
            "If the file keeps listing the races from the latest to the earliest, the first "
            "in-scope competition of 2021 is the latest one present; that order is not "
            "reliable (see A1). The file was extracted on 2021-10-08, so its 2021 season ends "
            "on that date at the latest; the date of the latest race present cannot be read "
            "from it. The nine reference races of A1 in the scope of 2021: "
            f"present: {', '.join(present) or 'none'}; absent: {', '.join(missing) or 'none'}. "
            "Why a race is absent was not established. The 2021 classes are in the table of A3.",
            verdict_line(
                verdict,
                "2021 is present and in scope, but may be incomplete: it ends by the extraction "
                f"date, and {len(missing)} of the {len(CALENDAR)} reference races have no row. "
                "The test season covers what exists."
                if verdict == WATCH
                else "No 2021 row is in the scope.",
            ),
        ]
    )


def section_a7(checks: Checks, verdict: str) -> str:
    riders = checks.riders
    return "\n\n".join(
        [
            "## A7. Matching riders",
            "The file has no rider identifier. Available columns for a key: `fullname`, "
            "`last_name`, `first_name`, `country`, `team`, `age`.",
            f"`age` is not the age at the race. Among the {count(checks.ages.pairs)} riders (name "
            "and country) seen in at least three seasons, "
            f"{pct(checks.ages.age_constant_share)} keep the same `age` within one year, while "
            f"{pct(checks.ages.year_minus_age_constant_share)} keep the same season minus `age`. "
            "It is the age on one fixed date, probably the extraction, so it stands for a birth "
            "year. A rider is keyed by the normalised name (no accents, case or punctuation, "
            "words sorted), the country and the age; a spread of more than one year, to allow "
            "for rounding, counts as two people. Scope, seasons 2010-2020.",
            table(
                ["measure", "value"],
                [
                    ["rows with a name", count(riders.rows)],
                    ["rows with a usable key (country and age known)", count(riders.usable_rows)],
                    ["distinct normalised names", count(riders.names)],
                    [
                        "names with several spellings merged by the normalisation",
                        count(riders.names_with_variants),
                    ],
                    ["names found in several countries", count(riders.names_in_several_countries)],
                    ["name and country pairs", count(riders.riders)],
                    [
                        "pairs whose ages cannot be one person",
                        count(riders.riders_with_age_spread),
                    ],
                    ["rows that cannot be attributed with certainty", count(riders.ambiguous_rows)],
                    ["share of usable rows", pct(riders.ambiguity_rate)],
                ],
            ),
            "Not measured: two riders of the same name, country and age, who share a key, and "
            "one rider whose spellings the normalisation does not merge, or whose country "
            "changes, who gets several keys.",
            verdict_line(
                verdict,
                f"{pct(riders.ambiguity_rate)} of usable rows are ambiguous "
                "(GO below 1%, WATCH up to 5%).",
            ),
        ]
    )


def section_a9(checks: Checks, verdict: str) -> str:
    source, published = checks.source, checks.published
    return "\n\n".join(
        [
            "## A9. Which version of the file",
            table(
                ["", "Mendeley Data, version 2", "file used here"],
                [
                    [
                        "page",
                        "https://doi.org/10.17632/mkzht8948x.2",
                        "downloaded through the Kaggle mirror `mexwell/uci-race-results`",
                    ],
                    ["published", "2023-09-18, CC BY 4.0", "CC BY 4.0"],
                    ["title", "UCI race results 2010-2020", ""],
                    ["file", published.name, source.name],
                    ["size in bytes", count(published.size), count(source.size)],
                    ["SHA-256", f"`{published.sha256}`", f"`{source.sha256}`"],
                ],
            ),
            f"The title announces 2010-2020 but the file holds {count(checks.coverage.rows)} rows "
            "for 2021 (A6). Version 1 on Mendeley (2023-07-06) was not examined: nothing else "
            "was downloaded.",
            verdict_line(
                verdict,
                "Use version 2 of the Mendeley dataset (DOI 10.17632/mkzht8948x.2), obtained "
                "through the Kaggle mirror and pinned by its SHA-256: the mirror gives the same "
                "bytes."
                if verdict == GO
                else "The file differs from version 2 of the Mendeley dataset, or holds no row "
                "for 2021.",
            ),
        ]
    )


def render(checks: Checks) -> str:
    verdicts = verdicts_of(checks)
    conclusion = overall(verdicts)
    finishes, complete = one_day_share(checks.finishes)
    anomalies = checks.anomalies["rows"].sum() if checks.anomalies.height else 0
    with_status, one_day_finishes = withdrawals_in_one_day(checks.finishes)
    notes = {
        "A1": f"{len(checks.date_columns)} date column(s); rebuilt dates not assessed",
        "A2": f"{pct(checks.stage_name_share)} of stage-race editions name the stage",
        "A3": f"tiers present in {scope_rows_by_year(checks.classes)['year'].n_unique()} "
        f"of {len(SEASONS)} seasons",
        "A4": f"one-day top 20 complete for {pct(complete / finishes) if finishes else 'n/a'}; "
        "stages not assessable",
        "A5": f"{anomalies} rank(s) that are not a position; withdrawals listed in "
        f"{with_status} of {one_day_finishes} one-day finishes",
        "A6": f"{count(checks.coverage.scope_rows)} rows in the scope; ends by 2021-10-08",
        "A7": f"{pct(checks.riders.ambiguity_rate)} ambiguous rows",
        "A9": "same size and SHA-256 as Mendeley version 2"
        if checks.source == checks.published
        else "differs from Mendeley version 2",
    }
    blocking = [point for point in BLOCKING if verdicts[point] == NO_GO]
    return (
        "\n\n".join(
            [
                "# Data audit",
                "Source: UCI race results, Jesse Korf, Mendeley Data, "
                "[DOI 10.17632/mkzht8948x.2](https://doi.org/10.17632/mkzht8948x.2), CC BY 4.0. "
                "Scope: elite men, road races and individual time trials, ProTour or WorldTour and "
                ".HC or ProSeries races, seasons 2010-2020; the 2021 season is only counted. "
                "Point A8 (Wikipedia stage types) is postponed to the start of phase 3. "
                "Generated by `make audit`.",
                "## Summary",
                table(
                    ["point", "verdict", "reason"],
                    [
                        [
                            point,
                            verdicts[point] + (" (blocking)" if point in BLOCKING else ""),
                            notes[point],
                        ]
                        for point in verdicts
                    ],
                ),
                section_a1(checks, verdicts["A1"]),
                section_a2(checks, verdicts["A2"]),
                section_a3(checks, verdicts["A3"]),
                section_a4(checks, verdicts["A4"]),
                section_a5(checks, verdicts["A5"]),
                section_a6(checks, verdicts["A6"]),
                section_a7(checks, verdicts["A7"]),
                section_a9(checks, verdicts["A9"]),
                "## Conclusion",
                f"**{conclusion}.** "
                + (
                    f"Blocking points with a NO-GO: {', '.join(blocking)}."
                    if blocking
                    else "No blocking point is a NO-GO."
                ),
            ]
        )
        + "\n"
    )


def build_report(
    frame: pl.LazyFrame, source: SourceFile, published: SourceFile = MENDELEY_V2
) -> str:
    return render(run_checks(frame, source, published))


def main(
    raw_path: Path = RAW_PATH, report_path: Path = REPORT_PATH, expected: str = SHA256
) -> None:
    verify(raw_path, expected)
    source = SourceFile(raw_path.name, raw_path.stat().st_size, expected)
    report = build_report(read_results(raw_path), source)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8", newline="\n")
    print(f"{report_path.as_posix()} written")


if __name__ == "__main__":
    main()
