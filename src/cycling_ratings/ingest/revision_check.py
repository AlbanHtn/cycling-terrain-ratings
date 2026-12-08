"""Whether the stage types read today are those announced before the races.

The rules are in docs/decisions.md, "How the revisions are compared", "What is fixed before 2019
is computed" and "How the types announced before the races are measured on 2012 to 2018".
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.ingest.wikipedia import CACHE, Client, Page, collect_before, http_send
from cycling_ratings.ingest.wikitext import announced_types, stage_number
from cycling_ratings.splits import load_seasons
from cycling_ratings.staging.__main__ import STAGE_TYPES_PATH, TABLES_PATH

REPORT_PATH = Path("reports/stage_type_revisions.md")
REPORT_2019_PATH = Path("reports/stage_type_revisions_2019.md")
# derived from Wikipedia, hence next to the stage types and under the same licence
CONFIRMED_PATH = Path("terrain/stage_types_before_start_2019.csv")
REPORT_EARLIER_PATH = Path("reports/stage_type_revisions_2010_2018.md")
EARLIER_PATH = Path("terrain/stage_types_before_start_2010_2018.csv")
EARLIER_SEASONS = range(2010, 2019)
SEASONS = range(2015, 2020)
SIZE = 50
MIN_COMPARED = 30
MAX_CHANGED = 0.05


def sampled_from(types: pl.DataFrame, races: pl.DataFrame) -> pl.DataFrame:
    """The typed first-tier stages, with the first day of their edition."""
    first_tier = races.filter((pl.col("tier") == "first") & pl.col("year").is_in(list(SEASONS)))
    return types.join(
        first_tier.select("edition_id", "start_date"), on="edition_id", how="inner"
    ).sort("edition_id", "listed_index")


def sample_stages(types: pl.DataFrame, races: pl.DataFrame) -> pl.DataFrame:
    """Stages drawn with seed 0 among the typed first-tier ones."""
    frame = sampled_from(types, races)
    drawn = np.random.default_rng(0).choice(frame.height, min(SIZE, frame.height), replace=False)
    return frame[np.sort(drawn).tolist()]


def compare(sample: pl.DataFrame, before: dict) -> pl.DataFrame:
    """Each stage of the sample next to the type its old revision announces."""
    rows = []
    for row in sample.iter_rows(named=True):
        page: Page | None = before[row["page"], row["start_date"]]
        announced = (
            announced_types(page.text).get(stage_number(row["stage_label"])) if page else None
        )
        if page is None:
            outcome = "no revision"
        elif announced is None:
            outcome = "no type"
        else:
            outcome = "same" if announced == row["terrain"] else "changed"
        rows.append(
            {
                **row,
                "before": announced,
                "old_revision": page.revid if page else None,
                "outcome": outcome,
            }
        )
    return pl.DataFrame(rows, schema_overrides={"before": pl.String, "old_revision": pl.Int64})


def judging_stages(
    finishes: pl.DataFrame, races: pl.DataFrame, types: pl.DataFrame
) -> pl.DataFrame:
    """The classed stages of 2019 that have an earlier stage: those C2 is read on."""
    later = finishes.filter((pl.col("stage_order") >= 2) & pl.col("terrain").is_not_null())
    return _with_pages(later, races.filter(pl.col("year") == 2019), types)


def earlier_stages(
    finishes: pl.DataFrame, races: pl.DataFrame, types: pl.DataFrame
) -> pl.DataFrame:
    """The stages of 2010 to 2018 whose class comes from a stage list."""
    listed = finishes.filter(pl.col("terrain_source") == "stage list")
    return _with_pages(listed, races.filter(pl.col("year").is_in(list(EARLIER_SEASONS))), types)


def _with_pages(finishes: pl.DataFrame, races: pl.DataFrame, types: pl.DataFrame) -> pl.DataFrame:
    """The finishes of the dated editions, with the page their stage was read on."""
    editions = races.filter(pl.col("start_date").is_not_null())
    return (
        finishes.select("finish_id", "edition_id", "listed_index", "terrain", "terrain_source")
        .join(editions.select("edition_id", "year", "tier", "start_date"), on="edition_id")
        .join(
            types.select("edition_id", "listed_index", "stage_label", "page", "revision"),
            on=["edition_id", "listed_index"],
            how="left",
        )
        .sort("finish_id")
    )


def confirm(stages: pl.DataFrame, before: dict) -> pl.DataFrame:
    """Each stage with what its old revision announces, and whether its type is confirmed."""
    listed = pl.col("terrain_source") == "stage list"
    compared = compare(stages.filter(listed), before)
    from_file = stages.filter(~listed).with_columns(outcome=pl.lit("from the file"))
    return (
        pl.concat([compared, from_file], how="diagonal_relaxed")
        .with_columns(confirmed=pl.col("outcome").is_in(["same", "from the file"]))
        .sort("finish_id")
    )


def verdict(outcomes: Sequence[str]) -> str:
    changed = outcomes.count("changed")
    compared = changed + outcomes.count("same")
    if compared < MIN_COMPARED:
        return "too few compared"
    return "back to scoping" if changed / compared > MAX_CHANGED else "kept"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render(compared: pl.DataFrame, agreeing: int, drawn_from: tuple[int, int]) -> str:
    outcomes = compared["outcome"].to_list()
    changed = outcomes.count("changed")
    both = changed + outcomes.count("same")
    share = f"{changed / both:.1%}" if both else "-"
    header = ["Edition", "Stage", "Type today", "Type before", "Old revision", "Revision today"]
    columns = ("edition_id", "stage_label", "terrain", "before", "old_revision", "revision")
    rows = {
        outcome: [
            ["-" if row[column] is None else str(row[column]) for column in columns]
            for row in compared.filter(pl.col("outcome") == outcome).iter_rows(named=True)
        ]
        for outcome in ("changed", "no type", "no revision", "same")
    }
    parts = [
        "# Stage types before and after the races",
        "Source: English Wikipedia, revisions of race pages (CC BY-SA 4.0). The rules are in "
        '`docs/decisions.md`, "How the revisions are compared". Written by '
        "`uv run python -m cycling_ratings.ingest.revision_check`.",
        f"{compared.height} typed first-tier stages of {SEASONS.start} to {SEASONS.stop - 1}: "
        f"{both} stages compared, {changed} changed ({share}), "
        f"{outcomes.count('no type')} without a type in the old revision, "
        f"{outcomes.count('no revision')} without an old revision. "
        f"Verdict: {verdict(outcomes)} (at most {MAX_CHANGED:.0%} of changes, at least "
        f"{MIN_COMPARED} stages compared).",
        "Check of the reader used on old revisions: on the revisions read today, it gives the "
        f"type of the table for {agreeing} of the {compared.height} stages, and for "
        f"{drawn_from[0]} of the {drawn_from[1]} stages the sample is drawn from.",
    ]
    for outcome, title in (
        ("changed", "Changed"),
        ("no type", "Without a type before the race"),
        ("no revision", "Without a revision before the race"),
        ("same", "Same"),
    ):
        if rows[outcome]:
            parts += [f"## {title}", _table(header, rows[outcome])]
    return "\n\n".join(parts) + "\n"


def render_2019(found: pl.DataFrame) -> str:
    counts = []
    for tier in ("first", "second"):
        outcomes = found.filter(pl.col("tier") == tier)["outcome"].to_list()
        counted = [
            len(outcomes),
            outcomes.count("same") + outcomes.count("from the file"),
            outcomes.count("from the file"),
            outcomes.count("changed"),
            outcomes.count("no type"),
            outcomes.count("no revision"),
        ]
        counts.append([tier, *map(str, counted)])
    changed = [
        [row["finish_id"], row["terrain"], row["before"], str(row["old_revision"])]
        for row in found.filter(pl.col("outcome") == "changed").iter_rows(named=True)
    ]
    parts = [
        "# Stage types of 2019 before and after the races",
        "Source: English Wikipedia, revisions of race pages (CC BY-SA 4.0). The rules are in "
        '`docs/decisions.md`, "What is fixed before 2019 is computed". Written by '
        "`uv run python -m cycling_ratings.ingest.revision_check`.",
        "The classed stages of 2019 that have an earlier stage, on which C2 is read. Only types "
        f"are read. Stage by stage in `{CONFIRMED_PATH.as_posix()}`.",
        _table(
            [
                "Tier",
                "Stages",
                "Confirmed",
                "of which from the file",
                "Changed",
                "No type before",
                "No revision before",
            ],
            counts,
        ),
    ]
    if changed:
        header = ["Finish", "Type today", "Type before", "Old revision"]
        parts += ["## Changed", _table(header, changed)]
    return "\n\n".join(parts) + "\n"


def render_earlier(found: pl.DataFrame, agreeing: int) -> str:
    rows = []
    for (year, tier), group in found.group_by("year", "tier"):
        outcomes = group["outcome"].to_list()
        counted = [len(outcomes)] + [
            outcomes.count(outcome) for outcome in ("same", "changed", "no type", "no revision")
        ]
        rows.append([str(year), tier, *map(str, counted)])
    outcomes = found["outcome"].to_list()
    changed = outcomes.count("changed")
    both = changed + outcomes.count("same")
    share = f"{changed / both:.1%}" if both else "-"
    parts = [
        "# Stage types of 2010 to 2018 before and after the races",
        "Source: English Wikipedia, revisions of race pages (CC BY-SA 4.0). The rules are in "
        '`docs/decisions.md`, "How the types announced before the races are measured on 2012 to '
        '2018". Written by `uv run python -m cycling_ratings.ingest.revision_check`.',
        f"The stages that take their class from a stage list. {changed} of the {both} stages "
        f"compared changed ({share}). Stage by stage in `{EARLIER_PATH.as_posix()}`.",
        "Check of the reader used on old revisions: on the revisions read today, it gives the "
        f"type of the table for {agreeing} of the {found.height} stages.",
        _table(
            ["Season", "Tier", "Stages", "Same", "Changed", "No type before", "No revision before"],
            sorted(rows),
        ),
    ]
    return "\n\n".join(parts) + "\n"


def agreement_today(sample: pl.DataFrame, cache: Path = CACHE) -> int:
    """The stages for which the reader of old revisions finds the type of the table in the
    revision the table was read from."""
    agreeing = 0
    for row in sample.iter_rows(named=True):
        text = (cache / "pages" / f"{row['revision']}.wiki").read_text(encoding="utf-8")
        agreeing += announced_types(text).get(stage_number(row["stage_label"])) == row["terrain"]
    return agreeing


def read_types_and_races(seasons: range = SEASONS) -> tuple[pl.DataFrame, pl.DataFrame]:
    types = pl.read_csv(STAGE_TYPES_PATH, schema_overrides={"stage_label": pl.String})
    races = load_seasons(pl.scan_parquet(TABLES_PATH / "races.parquet"), seasons).collect()
    return types, races


def _before(stages: pl.DataFrame) -> dict:
    wanted = list(dict.fromkeys(stages.select("page", "start_date").iter_rows()))
    return collect_before(wanted, Client(http_send))


def main() -> None:
    types, races = read_types_and_races()
    sample = sample_stages(types, races)
    frame = sampled_from(types, races)
    compared = compare(sample, _before(sample))
    drawn_from = (agreement_today(frame), frame.height)
    report = render(compared, agreement_today(sample), drawn_from)
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written: {verdict(compared['outcome'].to_list())}")

    finishes = pl.read_parquet(TABLES_PATH / "finishes.parquet")
    stages = judging_stages(finishes, races, types)
    found = confirm(stages, _before(stages.filter(pl.col("terrain_source") == "stage list")))
    found.select(
        "finish_id", "terrain", "before", "old_revision", "outcome", "confirmed"
    ).write_csv(CONFIRMED_PATH, line_terminator="\n")
    REPORT_2019_PATH.write_text(render_2019(found), encoding="utf-8", newline="\n")
    print(f"{REPORT_2019_PATH.as_posix()} and {CONFIRMED_PATH.as_posix()} written")

    _, races = read_types_and_races(EARLIER_SEASONS)
    stages = earlier_stages(finishes, races, types)
    found = confirm(stages, _before(stages))
    found.select("finish_id", "terrain", "before", "old_revision", "outcome").write_csv(
        EARLIER_PATH, line_terminator="\n"
    )
    report = render_earlier(found, agreement_today(stages))
    REPORT_EARLIER_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_EARLIER_PATH.as_posix()} and {EARLIER_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
