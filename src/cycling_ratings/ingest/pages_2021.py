"""`python -m cycling_ratings.ingest.pages_2021`: the Wikipedia pages of the 2021 editions and
calendars, collected apart from the past seasons. Only counts are printed; see docs/decisions.md,
"How the 2021 pages are taken"."""

from pathlib import Path

import polars as pl

from cycling_ratings.ingest.editions import edition_titles, read_pins, read_titles, write_pins
from cycling_ratings.ingest.scope import read_results, season_2021_names
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import (
    CACHE_2021,
    TEST_SEASON_PAGES,
    Client,
    Page,
    collect,
    http_send,
)

PINS_2021_PATH = Path(__file__).with_name("wikipedia_revisions_2021.csv")
YEAR = TEST_SEASON_PAGES.start


def season_titles_2021() -> list[str]:
    titles = [f"{YEAR} UCI World Tour", f"{YEAR} UCI ProSeries"]
    titles += [f"{YEAR} UCI Europe Tour", f"{YEAR} UCI Oceania Tour"]
    for circuit in ("Asia", "America"):
        titles += [f"{YEAR} UCI {circuit} Tour", f"{YEAR - 1}–{YEAR % 100:02d} UCI {circuit} Tour"]
    return titles


def edition_titles_2021(
    names: pl.DataFrame, table: dict[str, list[str]]
) -> dict[tuple[int, str], list[str]]:
    editions = names.select(pl.lit(YEAR).alias("year"), "competition")
    return edition_titles(editions, table)


def collect_2021(titles: list[str]) -> dict[str, Page | None]:
    pins = read_pins(PINS_2021_PATH)
    return collect(titles, Client(http_send), CACHE_2021, pins, seasons=TEST_SEASON_PAGES)


def main() -> None:
    verify(RAW_PATH, SHA256)
    by_edition = edition_titles_2021(season_2021_names(read_results(RAW_PATH)), read_titles())
    seasons = season_titles_2021()
    pages = collect_2021(seasons + [title for names in by_edition.values() for title in names])
    write_pins(pages, PINS_2021_PATH)
    found = sum(any(pages[title] for title in names) for names in by_edition.values())
    print(f"Wikipedia 2021: {found} of {len(by_edition)} editions have a page")
    print(f"Wikipedia 2021: {sum(pages[title] is not None for title in seasons)} season pages")


if __name__ == "__main__":
    main()
