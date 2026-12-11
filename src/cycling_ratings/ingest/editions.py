"""The race editions of the results file and the Wikipedia pages that describe them."""

import csv
import re
from datetime import date
from pathlib import Path

import polars as pl

from cycling_ratings.ingest.scope import read_history
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import (
    SEASONS,
    TEST_SEASON_PAGES,
    Client,
    Page,
    collect,
    http_send,
)
from cycling_ratings.ingest.wikitext import infobox_dates, season_rows
from cycling_ratings.riders import name_words

TITLES_PATH = Path(__file__).with_name("race_titles.csv")
PINS_PATH = Path(__file__).with_name("wikipedia_revisions.csv")


class UnknownRaceError(Exception):
    """A race of the results file that has no page name."""


def read_titles(path: Path = TITLES_PATH) -> dict[str, list[str]]:
    table = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            table.setdefault(row["competition"], []).append(row["page"])
    return table


def edition_titles(
    editions: pl.DataFrame, table: dict[str, list[str]]
) -> dict[tuple[int, str], list[str]]:
    unknown = sorted(set(editions["competition"]) - set(table))
    if unknown:
        raise UnknownRaceError(", ".join(unknown))
    return {
        (year, competition): [f"{year} {name}" for name in table[competition]]
        for year, competition in editions.select("year", "competition")
        .unique()
        .sort("year", "competition")
        .iter_rows()
    }


def season_titles(seasons: range = SEASONS) -> list[str]:
    """The calendars of the circuits the races of the scope belong to. The Asia and America
    circuits ran over two calendar years for a while, hence both forms."""
    titles = ["2010 UCI ProTour", "2010 UCI World Ranking"] if 2010 in seasons else []
    titles += [f"{year} UCI World Tour" for year in seasons if year > 2010]
    if 2020 in seasons:
        titles.append("2020 UCI ProSeries")
    for year in seasons:
        titles += [f"{year} UCI Europe Tour", f"{year} UCI Oceania Tour"]
        for circuit in ("Asia", "America"):
            titles += [
                f"{year} UCI {circuit} Tour",
                f"{year - 1}–{year % 100:02d} UCI {circuit} Tour",
            ]
    return titles


def race_key(name: str) -> frozenset[str]:
    return name_words(re.sub(r"^\d{4}\s+", "", name))


def season_titles_2021() -> list[str]:
    year = TEST_SEASON_PAGES.start
    titles = [f"{year} UCI World Tour", f"{year} UCI ProSeries"]
    titles += [f"{year} UCI Europe Tour", f"{year} UCI Oceania Tour"]
    for circuit in ("Asia", "America"):
        titles += [f"{year} UCI {circuit} Tour", f"{year - 1}–{year % 100:02d} UCI {circuit} Tour"]
    return titles


def season_dates(
    pages: dict[str, Page | None], titles: list[str] | None = None
) -> dict[tuple[int, frozenset], tuple]:
    """Start and end of each race linked by a season page, by year and name."""
    found = {}
    for title in titles or season_titles():
        page = pages.get(title)
        for row in season_rows(page.text, title) if page else []:
            for name in row.names:
                found.setdefault((row.start.year, race_key(name)), (row.start, row.end))
    return found


def edition_dates(
    candidates: list[Page], names: list[str], year: int, seasons: dict
) -> tuple[date | None, date | None, str | None]:
    for page in candidates:
        span = infobox_dates(page.text, year)
        if span and span[0].year == year:
            return (*span, "edition page")
    for name in names:
        if span := seasons.get((year, race_key(name))):
            return (*span, "season page")
    return None, None, None


def read_pins(path: Path = PINS_PATH) -> dict[str, int | None]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as stream:
        return {
            row["title"]: int(row["revid"]) if row["revid"] else None
            for row in csv.DictReader(stream)
        }


def write_pins(pages: dict[str, Page | None], path: Path = PINS_PATH) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["title", "revid"])
        writer.writerows(
            [title, page.revid if page else ""] for title, page in sorted(pages.items())
        )


def history_editions(raw_path: Path = RAW_PATH, seasons: range = SEASONS) -> pl.DataFrame:
    return (
        read_history(raw_path, seasons)
        .select("year", "competition")
        .unique()
        .sort("year", "competition")
        .collect(engine="streaming")
    )


def collect_pages(titles: list[str]) -> dict[str, Page | None]:
    return collect(titles, Client(http_send), pins=read_pins())


def main() -> None:
    verify(RAW_PATH, SHA256)
    by_edition = edition_titles(history_editions(), read_titles())
    titles = season_titles() + [title for names in by_edition.values() for title in names]
    pages = collect_pages(titles)
    write_pins(pages)
    found = sum(any(pages[title] for title in names) for names in by_edition.values())
    print(f"Wikipedia: {found} of {len(by_edition)} editions have a page")


if __name__ == "__main__":
    main()


def dates_by_season_pages(pages: dict[str, Page | None]) -> dict[tuple[int, frozenset], tuple]:
    """The dates of the season pages of the past seasons, then those the pages of the test season
    give its own races. A race of an earlier year is never dated by a page of the test season, so
    the tables of the past seasons do not change when the test season is added."""
    found = season_dates(pages)
    test_season = TEST_SEASON_PAGES.start
    for key, span in season_dates(pages, season_titles_2021()).items():
        if key[0] == test_season:
            found.setdefault(key, span)
    return found
