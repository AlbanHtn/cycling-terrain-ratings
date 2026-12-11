"""`make staging`: builds the tables, checks them and writes them with their report."""

from pathlib import Path

from cycling_ratings.ingest.editions import (
    collect_pages,
    edition_titles,
    history_editions,
    read_titles,
    season_titles,
)
from cycling_ratings.ingest.scope import read_history
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import SEASONS
from cycling_ratings.riders import read_aliases
from cycling_ratings.staging.build import Staging, build
from cycling_ratings.staging.checks import validate
from cycling_ratings.staging.report import render
from cycling_ratings.terrain import read_catalogue

TABLES_PATH = Path("data/staging")
# Derived from Wikipedia: versioned, apart from the code and under its own licence.
STAGE_TYPES_PATH = Path("terrain/wikipedia_stage_types.csv")
REPORT_PATH = Path("reports/staging_qc.md")


def stage(seasons: range = SEASONS) -> Staging:
    """The tables of some past seasons, from the cached pages."""
    verify(RAW_PATH, SHA256)
    table = read_titles()
    by_edition = edition_titles(history_editions(RAW_PATH, seasons), table)
    titles = season_titles(seasons) + [title for names in by_edition.values() for title in names]
    history = read_history(RAW_PATH, seasons).collect(engine="streaming")
    staging = build(history, table, collect_pages(titles), read_aliases(), read_catalogue())
    validate(staging)
    return staging


def main() -> None:
    staging = stage()
    TABLES_PATH.mkdir(parents=True, exist_ok=True)
    for name in ("races", "finishes", "results", "riders"):
        getattr(staging, name).write_parquet(TABLES_PATH / f"{name}.parquet")
    STAGE_TYPES_PATH.parent.mkdir(exist_ok=True)
    staging.stage_types.write_csv(STAGE_TYPES_PATH, line_terminator="\n")
    REPORT_PATH.write_text(render(staging), encoding="utf-8", newline="\n")
    written = [f"{TABLES_PATH.as_posix()}/", STAGE_TYPES_PATH.as_posix(), REPORT_PATH.as_posix()]
    print(", ".join(written) + " written")


if __name__ == "__main__":
    main()
