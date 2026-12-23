"""Where each stage of the grand tours starts and ends, read on the cached page of its edition.

The rules are in docs/decisions.md, "Every stage of the grand tours".
"""

import csv
import re
import sys
from datetime import date
from functools import cache
from pathlib import Path

import polars as pl

from cycling_ratings.ingest import wikitext

NAMES = Path(__file__).with_name("place_names.csv")
STAGE_TYPES = Path("terrain/wikipedia_stage_types.csv")
RAW_PATH = Path("data/raw")
PLACES_PATH = Path("app/data/places.csv")
EDITIONS = r"^(201[3-9]|2020)-(tour-de-france|giro-d-italia|(la-)?vuelta(-ciclista)?-a-espana)$"


def _without_links_abroad(page: str) -> str:
    """A link to a page in another language, as the text it shows."""

    def shown(template: re.Match) -> str:
        parts = template[1].split("|")
        said = [part.split("=", 1)[1] for part in parts if part.strip().startswith("lt=")]
        return (said or parts)[0]

    return re.sub(r"(?i)\{\{\s*(?:ill|interlanguage link[^|{}]*)\|([^{}]*)\}\}", shown, page)


def _ends(course: str) -> tuple[str, str]:
    parts = course.split(" to ", 1)
    if len(parts) == 1:
        # a dash inside a name has no space around it
        parts = re.split(r" - |[–—] ", course, maxsplit=1)
    return parts[0].strip(), parts[-1].strip()


def _listed(grid: list[list[str]], year: int) -> dict[str, tuple[date, str, str]]:
    for number, row in enumerate(grid):
        header = [wikitext._plain(cell).lower() for cell in row]
        columns = [
            next((i for i, name in enumerate(header) if name.startswith(wanted)), None)
            for wanted in ("stage", "date", ("course", "route"))
        ]
        if None in columns:
            continue
        found = {}
        for line in grid[number + 1 :]:
            if len(line) <= max(columns):
                continue
            label, day, course = (wikitext._plain(line[column]) for column in columns)
            # rest days and totals have no number
            stage = wikitext.stage_number(label)
            if stage is None:
                continue
            raced = wikitext.date_range(day, year)
            if raced is None or not course:
                raise ValueError(f"stage {stage} of {year} has no day or no course")
            found[stage] = (raced[0], *_ends(course))
        return found
    return {}


def stage_places(page: str, year: int) -> dict[str, tuple[date, str, str]]:
    """The day, the start and the finish of each stage, by its number, as the page writes them."""
    listed = (_listed(grid, year) for grid in wikitext.tables(_without_links_abroad(page)))
    found = max(listed, key=len, default={})
    if not found:
        raise ValueError("no stage table with a day and a course")
    return found


@cache
def _corrected() -> dict[str, tuple[str, str]]:
    with NAMES.open(encoding="utf-8", newline="") as file:
        return {row["read"]: (row["en"], row["fr"]) for row in csv.DictReader(file)}


def shown_names(read: str) -> tuple[str, str]:
    """The English and the French name shown for a place."""
    corrected = _corrected()
    if read in corrected:
        return corrected[read]
    short = re.split(r"[(,/]", read)[0].strip()
    return corrected.get(short, (short, short))


def places(raw: Path, types: pl.DataFrame) -> pl.DataFrame:
    """One row per stage of each grand tour, with the page and revision it was read on."""
    pages = (
        types.filter(pl.col("edition_id").str.contains(EDITIONS))
        .select("edition_id", "page", "revision")
        .unique()
        .sort("edition_id")
    )
    rows = []
    for edition_id, page, revision in pages.iter_rows():
        text = (raw / "wikipedia/pages" / f"{revision}.wiki").read_text(encoding="utf-8")
        for stage, (day, start, finish) in stage_places(text, int(edition_id[:4])).items():
            (start_en, start_fr), (finish_en, finish_fr) = shown_names(start), shown_names(finish)
            rows.append(
                {
                    "edition_id": edition_id,
                    "stage": stage,
                    "day": day,
                    "start": start_en,
                    "start_fr": start_fr,
                    "finish": finish_en,
                    "finish_fr": finish_fr,
                    "page": page,
                    "revision": revision,
                }
            )
    return pl.DataFrame(rows).sort("edition_id", "day", "stage")


def read_places(path: Path) -> pl.DataFrame:
    # "stage" is a label, as in the tables: read alone it would pass for a number
    return pl.read_csv(path, try_parse_dates=True, schema_overrides={"stage": pl.String})


def main() -> None:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW_PATH
    table = places(raw, pl.read_csv(STAGE_TYPES))
    table.write_csv(PLACES_PATH)
    print(f"{PLACES_PATH.as_posix()}: {table.height} stages")


if __name__ == "__main__":
    main()
