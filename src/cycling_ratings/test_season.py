"""The run of the test season, read once. The rules are in docs/decisions.md, "What is fixed before
2021 is read" and "Who is who in the run of the test season"."""

import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from cycling_ratings.eval_2019 import MODELS_2019
from cycling_ratings.eval_report import EVALUATED, evaluate, read_tables
from cycling_ratings.forecasts import Tables
from cycling_ratings.frozen import TESTED, check_inputs, check_numbers
from cycling_ratings.ingest.audit import classification_class
from cycling_ratings.ingest.editions import (
    edition_titles,
    read_pins,
    read_titles,
    season_titles,
    season_titles_2021,
)
from cycling_ratings.ingest.pages_2021 import PINS_2021_PATH
from cycling_ratings.ingest.scope import read_2021_names, read_history, read_with_test_season
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import (
    CACHE,
    CACHE_2021,
    TEST_SEASON_PAGES,
    Client,
    Page,
    collect,
    season_of,
)
from cycling_ratings.riders import read_aliases, unescape
from cycling_ratings.splits import SPLIT_SEASONS, TEST_SEASON
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.staging.build import Staging, build
from cycling_ratings.staging.checks import validate
from cycling_ratings.terrain import one_day_terrain, read_catalogue

REPORT_PATH = Path("reports/eval_2021.md")
# the commit of "Plackett-Luce is retained", cited in the report
RETAINED_COMMIT = "babfcac"
ROW = ["finish_id", "rank", "restored", "team"]
Gate = Callable[[pl.LazyFrame], pl.LazyFrame]


class StoppedRunError(Exception):
    """The run of the test season found something it does not accept."""


def up_to(tables: Tables, last_season: int) -> Tables:
    races = tables.races.filter(pl.col("year") <= last_season)
    finishes = tables.finishes.join(races.select("edition_id"), on="edition_id", how="semi")
    results = tables.results.join(finishes.select("finish_id"), on="finish_id", how="semi")
    return Tables(races, finishes, results)


def _same(left: pl.DataFrame, right: pl.DataFrame) -> bool:
    columns = sorted(left.columns)
    return left.columns == right.columns and left.sort(columns).equals(right.sort(columns))


def _groups(results: pl.DataFrame) -> dict[tuple, list[str]]:
    groups: dict[tuple, list[str]] = {}
    for *key, rider in results.select(*ROW, "rider_id").iter_rows():
        groups.setdefault(tuple(key), []).append(rider)
    return groups


def renaming(written: Tables, built: Tables, last_season: int) -> dict[str, str]:
    """The riders renamed between the written tables and the built ones, cut at a season. Stops on
    any other difference, and when two riders would become one."""
    built = up_to(built, last_season)
    if not _same(written.races, built.races):
        raise StoppedRunError(f"the editions up to {last_season} changed")
    if not _same(written.finishes, built.finishes):
        raise StoppedRunError(f"the finishes up to {last_season} changed")
    old, new = _groups(written.results), _groups(built.results)
    if old.keys() != new.keys():
        raise StoppedRunError(f"the results up to {last_season} changed")

    mapping: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        for key, olds in old.items():
            free = Counter(new[key]) - Counter(mapping[o] for o in olds if o in mapping)
            unknown = [o for o in olds if o not in mapping]
            for rider in unknown:
                if free[rider]:
                    mapping[rider], free[rider] = rider, free[rider] - 1
                    changed = True
            unknown = [o for o in unknown if o not in mapping]
            rest = list(free.elements())
            if len(unknown) == 1 and len(rest) == 1:
                mapping[unknown[0]] = rest[0]
                changed = True

    riders = {rider for olds in old.values() for rider in olds}
    full = {rider: mapping.get(rider, rider) for rider in riders}
    if len(set(full.values())) != len(full):
        raise StoppedRunError(f"the results up to {last_season} changed: two riders became one")
    renamed = {key: sorted(full[o] for o in olds) for key, olds in old.items()}
    if any(renamed[key] != sorted(new[key]) for key in old):
        raise StoppedRunError(f"the results up to {last_season} changed")
    return {rider: name for rider, name in full.items() if rider != name}


@dataclass(frozen=True)
class Steps:
    """What the run does before it scores, in this order; the test season is read by `build`."""

    refuse_written: Callable[[], None]
    check_repository: Callable[[], None]
    check_inputs: Callable[[], None]
    check_pages: Callable[[], None]
    fit_numbers: Callable[[], dict[str, tuple[float, float]]]
    build: Callable[[Gate], Tables]
    written: Callable[[], Tables]


@dataclass(frozen=True)
class Prepared:
    tables: Tables
    numbers: dict[str, tuple[float, float]]
    renamed: dict[str, str]


def refuse_written(path: Path = REPORT_PATH) -> None:
    if path.exists():
        raise StoppedRunError(f"{path.as_posix()} is written: the test season is read once")


def check_repository(commit: str = RETAINED_COMMIT) -> None:
    changes = subprocess.run(
        ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
    ).stdout
    if changes.strip():
        raise StoppedRunError("the working tree has changes that are not committed")
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"])
    if ancestor.returncode != 0:
        raise StoppedRunError(f"the commit {commit} that retained the model is not in the history")


def fit_numbers() -> dict[str, tuple[float, float]]:
    """The numbers of every model, fitted on the development seasons as for 2019 and checked."""
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    numbers = evaluate(tables, EVALUATED, EVALUATED, models=MODELS_2019).numbers
    check_numbers(numbers, required=TESTED)
    return numbers


def _offline(params: dict) -> dict:
    raise StoppedRunError(f"the run asked Wikipedia for a page it does not have: {params}")


def head_commit() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()


def cached_pages(titles: list[str], season: int) -> dict[str, Page | None]:
    client = Client(_offline, pause=0)
    if season == TEST_SEASON:
        pins = read_pins(PINS_2021_PATH)
        return collect(titles, client, CACHE_2021, pins, seasons=TEST_SEASON_PAGES)
    return collect(titles, client, CACHE, read_pins())


def season_names(season: int) -> pl.DataFrame:
    """The races of the scope of a season and their class, nothing else."""
    if season == TEST_SEASON:
        return read_2021_names(RAW_PATH)
    return (
        read_history(RAW_PATH, [season])
        .select("competition", classification_class().alias("class"))
        .unique()
        .collect(engine="streaming")
    )


def check_pages(season: int) -> None:
    """What would otherwise stop the run once the season is read, checked on the names of its
    races alone: a race without page titles, a one-day race without a class in the catalogue, a
    page missing from the cache."""
    names = season_names(season)
    editions = names.select(pl.lit(season).alias("year"), "competition").unique()
    titles = [
        title for found in edition_titles(editions, read_titles()).values() for title in found
    ]
    stages = pl.col("class").str.starts_with("2.") | (pl.col("class") == "CPE")
    one_day = names.filter(~stages)["competition"]
    one_day_terrain([unescape(name) for name in one_day], read_catalogue())
    own = (
        season_titles_2021() if season == TEST_SEASON else season_titles(range(season, season + 1))
    )
    cached_pages(own + titles, season)


def build_with_season(load_test: Gate, season: int = TEST_SEASON) -> Tables:
    """The tables of the past seasons and of `season`, which only `load_test` gives, built in one
    pass from the cached pages."""
    verify(RAW_PATH, SHA256)
    past = range(SPLIT_SEASONS["warmup"].start, season)
    history = read_with_test_season(RAW_PATH, past, load_test).collect(engine="streaming")
    table = read_titles()
    editions = history.select("year", "competition").unique().sort("year", "competition")
    titles = [title for names in edition_titles(editions, table).values() for title in names]
    own = (
        season_titles_2021() if season == TEST_SEASON else season_titles(range(season, season + 1))
    )
    pages = cached_pages(
        season_titles(past) + [t for t in titles if season_of(t) in past], past.start
    )
    pages |= cached_pages(own + [t for t in titles if season_of(t) == season], season)
    staging: Staging = build(history, table, pages, read_aliases(), read_catalogue())
    validate(staging)
    return Tables(staging.races, staging.finishes, staging.results)


def default_steps(season: int = TEST_SEASON, report: Path = REPORT_PATH) -> Steps:
    return Steps(
        refuse_written=lambda: refuse_written(report),
        check_repository=check_repository,
        check_inputs=lambda: check_inputs(TABLES_PATH),
        check_pages=lambda: check_pages(season),
        fit_numbers=fit_numbers,
        build=lambda load_test: build_with_season(load_test, season),
        written=lambda: read_tables(TABLES_PATH, season - 1),
    )


def prepare(load_test: Gate, steps: Steps) -> Prepared:
    """Every check that needs no row of the test season, then the tables built with it, checked
    against the tables written for the seasons before."""
    steps.refuse_written()
    steps.check_repository()
    steps.check_inputs()
    steps.check_pages()
    numbers = steps.fit_numbers()
    tables = steps.build(load_test)
    written = steps.written()
    last_season = int(written.races["year"].max())
    return Prepared(tables, numbers, renaming(written, tables, last_season))
