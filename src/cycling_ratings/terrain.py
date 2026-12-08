"""The terrain class of a finish, from what is known before the start.

A stage takes the type its Wikipedia page announces, a one-day race the class of the catalogue
written by hand. See docs/decisions.md, "Terrain classes".
"""

import csv
from collections.abc import Iterable
from pathlib import Path

CATALOGUE_PATH = Path(__file__).with_name("one_day_races.csv")
# A time trial is never a one-day race here, and cobbles are not a type of the stage tables.
ONE_DAY_CLASSES = ("flat", "hilly", "mountain", "cobbles")
CLASSES = (*ONE_DAY_CLASSES, "itt")
SOURCES = ("stage list", "discipline", "catalogue", "none")


class CatalogueError(Exception):
    """The catalogue of one-day races is wrong or incomplete."""


def read_catalogue(path: Path = CATALOGUE_PATH) -> dict[str, str]:
    catalogue = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            competition, terrain = row["competition"], row["terrain"]
            if terrain not in ONE_DAY_CLASSES:
                raise CatalogueError(f"{competition}: {terrain} is not a class of a one-day race")
            if competition in catalogue:
                raise CatalogueError(f"{competition} is listed twice")
            catalogue[competition] = terrain
    return catalogue


def one_day_terrain(competitions: Iterable[str], catalogue: dict[str, str]) -> dict[str, str]:
    wanted = set(competitions)
    if missing := sorted(wanted - set(catalogue)):
        raise CatalogueError("not in the catalogue: " + ", ".join(missing))
    return {competition: catalogue[competition] for competition in wanted}


def stage_terrain(listed: str | None, discipline: str) -> tuple[str | None, str]:
    """The class of a stage and where it comes from. `listed` is the type of the stage list."""
    if listed:
        return listed, "stage list"
    if discipline == "Individual Time Trial":
        return "itt", "discipline"
    return None, "none"
