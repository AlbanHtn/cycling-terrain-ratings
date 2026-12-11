"""`python -m cycling_ratings.ingest.pages_2021`: the Wikipedia pages of the 2021 editions and
calendars, collected apart from the past seasons. Only counts are printed; see docs/decisions.md,
"How the 2021 pages are taken"."""

from datetime import date
from pathlib import Path

import polars as pl

from cycling_ratings.ingest.editions import (
    edition_dates,
    edition_titles,
    read_pins,
    read_titles,
    season_dates,
    write_pins,
)
from cycling_ratings.ingest.scope import read_results, season_2021_names
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import (
    CACHE_2021,
    TEST_SEASON_PAGES,
    Client,
    Page,
    collect,
    collect_before,
    http_send,
)
from cycling_ratings.ingest.wikitext import announced_types

PINS_2021_PATH = Path(__file__).with_name("wikipedia_revisions_2021.csv")
BEFORE_2021_PATH = Path(__file__).with_name("wikipedia_revisions_before_start_2021.csv")
# derived from Wikipedia, hence next to the other stage types and under the same licence
EDITIONS_2021_PATH = Path("terrain/editions_2021.csv")
TYPES_2021_PATH = Path("terrain/stage_types_announced_2021.csv")
EDITIONS = {
    "competition": pl.String,
    "start_date": pl.Date,
    "end_date": pl.Date,
    "date_source": pl.String,
}
TYPES = {
    "competition": pl.String,
    "stage": pl.String,
    "terrain": pl.String,
    "page": pl.String,
    "revision": pl.Int64,
}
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


def dates_and_types(
    names: pl.DataFrame,
    by_edition: dict[tuple[int, str], list[str]],
    pages: dict[str, Page | None],
    table: dict[str, list[str]],
    seasons: list[str],
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The dates of each edition, and the type each stage race announces in a type column. The
    winner column is never read."""
    within = season_dates(pages, seasons)
    stage_races = set(names.filter(~pl.col("class").str.starts_with("1."))["competition"])
    editions, types = [], []
    for (year, competition), titles in sorted(by_edition.items()):
        candidates = [pages[title] for title in titles if pages.get(title)]
        start, end, source = edition_dates(
            candidates, [competition, *table[competition]], year, within
        )
        editions.append(
            {
                "competition": competition,
                "start_date": start,
                "end_date": end,
                "date_source": source,
            }
        )
        if competition not in stage_races:
            continue
        found = next(
            ((page, typed) for page in candidates if (typed := announced_types(page.text))), None
        )
        if found:
            page, typed = found
            types += [
                {
                    "competition": competition,
                    "stage": stage,
                    "terrain": terrain,
                    "page": page.title,
                    "revision": page.revid,
                }
                for stage, terrain in typed.items()
            ]
    return pl.DataFrame(editions, schema=EDITIONS), pl.DataFrame(types, schema=TYPES)


def pages_before_start(editions: pl.DataFrame, types: pl.DataFrame) -> list[tuple[str, date]]:
    """Each page that announces types, with the first day of its edition."""
    found = (
        types.select("competition", "page")
        .unique()
        .join(editions.select("competition", "start_date"), on="competition")
        .filter(pl.col("start_date").is_not_null())
        .sort("page")
    )
    return list(found.select("page", "start_date").iter_rows())


def collect_2021(titles: list[str]) -> dict[str, Page | None]:
    pins = read_pins(PINS_2021_PATH)
    return collect(titles, Client(http_send), CACHE_2021, pins, seasons=TEST_SEASON_PAGES)


def main() -> None:
    verify(RAW_PATH, SHA256)
    table = read_titles()
    names = season_2021_names(read_results(RAW_PATH))
    by_edition = edition_titles_2021(names, table)
    seasons = season_titles_2021()
    pages = collect_2021(seasons + [title for names in by_edition.values() for title in names])
    write_pins(pages, PINS_2021_PATH)
    found = sum(any(pages[title] for title in names) for names in by_edition.values())
    print(f"Wikipedia 2021: {found} of {len(by_edition)} editions have a page")
    print(f"Wikipedia 2021: {sum(pages[title] is not None for title in seasons)} season pages")
    editions, types = dates_and_types(names, by_edition, pages, table, seasons)
    EDITIONS_2021_PATH.parent.mkdir(exist_ok=True)
    editions.write_csv(EDITIONS_2021_PATH, line_terminator="\n")
    types.write_csv(TYPES_2021_PATH, line_terminator="\n")
    dated = editions.filter(pl.col("start_date").is_not_null()).height
    print(f"dates: {dated} of {editions.height} editions")
    print(f"announced types: {types.height} stages in {types['competition'].n_unique()} editions")
    wanted = pages_before_start(editions, types)
    before = collect_before(
        wanted, Client(http_send), CACHE_2021 / "before_start", seasons=TEST_SEASON_PAGES
    )
    pl.DataFrame(
        [
            {"title": title, "day": day, "revid": page.revid if page else None}
            for (title, day), page in before.items()
        ],
        schema={"title": pl.String, "day": pl.Date, "revid": pl.Int64},
    ).write_csv(BEFORE_2021_PATH, line_terminator="\n")
    print(f"before the start: {sum(page is not None for page in before.values())} of {len(wanted)}")


if __name__ == "__main__":
    main()
