"""Counts of what the staging tables hold and leave out, for reports/staging_qc.md."""

from dataclasses import replace
from difflib import SequenceMatcher

import polars as pl

from cycling_ratings.riders import folded_words, names_match
from cycling_ratings.stages import ALIKE
from cycling_ratings.staging.build import Staging

TOP = 20
A4_THRESHOLD = 0.95
# Stages from this position in their race on are counted together.
LATE_STAGE = 8
# Share of the places both list that must agree for a result table to be that of the stage.
SAME_STAGE = 0.7
TERRAIN_COLUMNS = {
    "flat": "Flat",
    "hilly": "Hilly",
    "mountain": "Mountain",
    "itt": "Time trial",
    "cobbles": "Cobbles",
}


def _table(header: list[str], rows: list) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines]


def _by_season(staging: Staging) -> list:
    finishes = staging.finishes.join(staging.races, on="edition_id")
    check = pl.col("stage_check")
    counted = finishes.group_by("year").agg(
        (pl.col("kind") == "one_day").sum().alias("one_day"),
        (check == "name").sum().alias("name"),
        (check == "position").sum().alias("position"),
        (check == "unlisted").sum().alias("unlisted"),
        pl.col("riders").sum().alias("results"),
    )
    return (
        staging.races.group_by("year")
        .agg(pl.len().alias("editions"), pl.col("start_date").is_null().sum().alias("undated"))
        .join(counted, on="year", how="left")
        .fill_null(0)
        .sort("year")
        .rows()
    )


def _places(staging: Staging) -> pl.DataFrame:
    """The finishes, and whether each lists every place from 1 to 20."""
    listed = staging.results.group_by("finish_id").agg(
        (pl.col("rank").filter(pl.col("rank") <= TOP).n_unique() == TOP).alias("complete")
    )
    return staging.finishes.join(listed, on="finish_id").join(staging.races, on="edition_id")


def _shares(places: pl.DataFrame, by: list) -> list:
    return [
        [*keys, count, f"{share:.1%}"]
        for *keys, count, share in places.group_by(by)
        .agg(pl.len().alias("finishes"), pl.col("complete").mean())
        .sort(by)
        .rows()
    ]


def _a4(places: pl.DataFrame) -> str:
    complete, finishes = places["complete"].sum(), places.height
    passed = complete / finishes >= A4_THRESHOLD
    return (
        f"{complete / finishes:.1%} ({complete} of {finishes}), "
        f"{'at least' if passed else 'under'} the {A4_THRESHOLD:.0%} of A4: "
        f"{'GO' if passed else 'NO-GO'}."
    )


def _complete_share(staging: Staging) -> float:
    return _places(staging)["complete"].mean()


def _terrain(staging: Staging) -> list[str]:
    finishes = staging.finishes.join(staging.races, on="edition_id")
    terrain = pl.col("terrain")
    by_season = (
        finishes.group_by("year")
        .agg(
            *((terrain == name).sum().alias(name) for name in TERRAIN_COLUMNS),
            terrain.is_null().sum().alias("none"),
        )
        .sort("year")
        .rows()
    )
    dated = finishes.filter(pl.col("start_date").is_not_null())
    sources = finishes.group_by("terrain_source").len().sort("terrain_source").rows()
    return [
        "## Terrain",
        "",
        "Finishes by class. A finish without a class updates the global rating only.",
        "",
        *_table(["Season", *TERRAIN_COLUMNS.values(), "No class"], by_season),
        "",
        *_table(["Source of the class", "Finishes"], sources),
        "",
        f"Of {dated.height} dated finishes, {dated['terrain'].is_null().sum()} have no class.",
    ]


def _same_rider(listed: str, written: str) -> bool:
    words, others = folded_words(listed), folded_words(written)
    surname = others[-1] in "".join(words) and any(word[0] == others[0][0] for word in words)
    spelled = SequenceMatcher(None, " ".join(sorted(words)), " ".join(sorted(others)))
    return names_match(listed, written) or surname or spelled.ratio() >= ALIKE


def _against_pages(staging: Staging) -> list:
    """How the rows of the file and the restored ones compare with the result tables."""
    named = staging.results.join(staging.riders, on="rider_id")
    listed: dict[str, dict[int, str]] = {}
    restored: dict[str, dict[int, str]] = {}
    for finish_id, rank, name, added in named.select(
        "finish_id", "rank", "name", "restored"
    ).iter_rows():
        (restored if added else listed).setdefault(finish_id, {})[rank] = name
    written: dict[str, dict[int, str]] = {}
    for finish_id, place, name in staging.page_places.iter_rows():
        written.setdefault(finish_id, {})[place] = name

    stages = both = agree = lacking = same = other = 0
    for finish_id, places in written.items():
        own = listed.get(finish_id, {})
        common = [place for place in places if place in own]
        agreeing = sum(_same_rider(own[place], places[place]) for place in common)
        if not common or agreeing / len(common) < SAME_STAGE:
            continue
        stages, both, agree = stages + 1, both + len(common), agree + agreeing
        for place, name in places.items():
            if place in own:
                continue
            lacking += 1
            if put := restored.get(finish_id, {}).get(place):
                same += _same_rider(put, name)
                other += not _same_rider(put, name)
    return [
        ["Stages with a result table", stages],
        ["Places both list that agree", f"{agree} of {both}"],
        ["Places the file lacks", lacking],
        ["Restored with the same rider", same],
        ["Restored with another rider", other],
        ["Left empty", lacking - same - other],
    ]


def render(staging: Staging) -> str:
    left_out = staging.excluded.group_by("reason").agg(pl.col("count").sum()).sort("reason").rows()
    homonyms = staging.riders.filter(pl.col("rider_id").str.contains(r"-\d{4}$")).height
    stages = staging.finishes.filter(pl.col("stage_check").is_not_null())
    untied = stages.filter(pl.col("listed_index").is_null()).height
    places = _places(staging)
    added = staging.results.filter(pl.col("restored"))
    file_only = replace(staging, results=staging.results.filter(~pl.col("restored")))
    stage_places = places.filter(pl.col("stage_order").is_not_null()).with_columns(
        pl.col("stage_order").clip(upper_bound=LATE_STAGE).alias("position")
    )
    lines = [
        "# Staging quality control",
        "",
        "Seasons 2010 to 2020. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English "
        "Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "
        '"What the staging tables keep", and are checked before the tables are written. '
        "Written by `make staging`.",
        "",
        "## Tables",
        "",
        *_table(
            ["Table", "Rows"],
            [
                [name, getattr(staging, name).height]
                for name in ("races", "finishes", "results", "riders")
            ],
        ),
        "",
        "## By season",
        "",
        "Stages are counted by how the list of their edition confirms them.",
        "",
        *_table(
            [
                "Season",
                "Editions",
                "Undated",
                "One-day races",
                "Stages by name",
                "Stages by place",
                "Stages unlisted",
                "Results",
            ],
            _by_season(staging),
        ),
        "",
        "## Left out",
        "",
        "Whole standings for the stage list and the running totals, single rows otherwise.",
        "",
        *_table(["Reason", "Count"], left_out),
        "",
        f"Stages not tied to a listed stage: {untied} of {stages.height}.",
        "",
        *_terrain(staging),
        "",
        "## Places 1 to 20",
        "",
        "Finishes in which every place from 1 to 20 is listed. A tie leaves a place empty and "
        f"counts as a gap. {_a4(places)}",
        "",
        *_table(["Tier", "Kind", "Finishes", "Complete"], _shares(places, ["tier", "kind"])),
        "",
        "By the position of the stage among the kept stages of its race:",
        "",
        *_table(["Stage", "Finishes", "Complete"], _shares(stage_places, ["position"])),
        "",
        "## Restored rows",
        "",
        f"{added.height} rows restored, {added.filter(pl.col('rank') <= TOP).height} of them in "
        f"places 1 to {TOP}. Without the restored rows: {_complete_share(file_only):.1%}.",
        "",
        "Against the first riders of each stage as Wikipedia gives them, which the rule does not "
        "read:",
        "",
        *_table(["Count", ""], _against_pages(staging)),
        "",
        "## Riders",
        "",
        f"{staging.riders.height} riders, {homonyms} of them told apart by birth year from another "
        "rider of the same name and country.",
    ]
    return "\n".join(lines) + "\n"
