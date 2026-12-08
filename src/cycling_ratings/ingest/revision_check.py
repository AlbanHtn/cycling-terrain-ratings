"""Whether the stage types read today are those announced before the races.

The rules are in docs/decisions.md, "How the revisions are compared".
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
SEASONS = range(2015, 2020)
SIZE = 50
MIN_COMPARED = 30
MAX_CHANGED = 0.05


def sample_stages(types: pl.DataFrame, races: pl.DataFrame) -> pl.DataFrame:
    """Typed first-tier stages drawn with seed 0, with the first day of their edition."""
    first_tier = races.filter((pl.col("tier") == "first") & pl.col("year").is_in(list(SEASONS)))
    frame = types.join(
        first_tier.select("edition_id", "start_date"), on="edition_id", how="inner"
    ).sort("edition_id", "listed_index")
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


def verdict(outcomes: Sequence[str]) -> str:
    changed = outcomes.count("changed")
    compared = changed + outcomes.count("same")
    if compared < MIN_COMPARED:
        return "too few compared"
    return "back to scoping" if changed / compared > MAX_CHANGED else "kept"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render(compared: pl.DataFrame, agreeing: int) -> str:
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
        f"type of the table for {agreeing} of the {compared.height} stages.",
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


def agreement_today(sample: pl.DataFrame, cache: Path = CACHE) -> int:
    """The stages for which the reader of old revisions finds the type of the table in the
    revision the table was read from."""
    agreeing = 0
    for row in sample.iter_rows(named=True):
        text = (cache / "pages" / f"{row['revision']}.wiki").read_text(encoding="utf-8")
        agreeing += announced_types(text).get(stage_number(row["stage_label"])) == row["terrain"]
    return agreeing


def read_sample() -> pl.DataFrame:
    types = pl.read_csv(STAGE_TYPES_PATH, schema_overrides={"stage_label": pl.String})
    races = load_seasons(pl.scan_parquet(TABLES_PATH / "races.parquet"), SEASONS).collect()
    return sample_stages(types, races)


def main() -> None:
    sample = read_sample()
    wanted = list(dict.fromkeys(sample.select("page", "start_date").iter_rows()))
    compared = compare(sample, collect_before(wanted, Client(http_send)))
    report = render(compared, agreement_today(sample))
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written: {verdict(compared['outcome'].to_list())}")


if __name__ == "__main__":
    main()
