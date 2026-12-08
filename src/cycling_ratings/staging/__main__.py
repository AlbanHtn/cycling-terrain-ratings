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
from cycling_ratings.staging.build import build
from cycling_ratings.staging.checks import validate
from cycling_ratings.staging.report import render

TABLES_PATH = Path("data/staging")
REPORT_PATH = Path("reports/staging_qc.md")


def main() -> None:
    verify(RAW_PATH, SHA256)
    table = read_titles()
    by_edition = edition_titles(history_editions(), table)
    titles = season_titles() + [title for names in by_edition.values() for title in names]
    history = read_history(RAW_PATH, SEASONS).collect(engine="streaming")
    staging = build(history, table, collect_pages(titles), read_aliases())
    validate(staging)
    TABLES_PATH.mkdir(parents=True, exist_ok=True)
    for name in ("races", "finishes", "results", "riders"):
        getattr(staging, name).write_parquet(TABLES_PATH / f"{name}.parquet")
    REPORT_PATH.write_text(render(staging), encoding="utf-8", newline="\n")
    print(f"{TABLES_PATH.as_posix()}/ and {REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
