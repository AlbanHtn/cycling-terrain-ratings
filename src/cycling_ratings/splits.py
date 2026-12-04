"""Season splits and the guard around the frozen test season."""

from collections.abc import Iterable

import polars as pl

SEASON_COLUMN = "year"
TEST_SEASON = 2021

SPLIT_SEASONS = {
    "warmup": range(2010, 2012),
    "dev": range(2012, 2019),
    "tune": range(2019, 2020),
    "buffer": range(2020, 2021),
    "test": range(TEST_SEASON, TEST_SEASON + 1),
}


class FrozenTestSeasonError(Exception):
    """The generic loader was asked for the test season."""


def split_of(season: int) -> str:
    for split, seasons in SPLIT_SEASONS.items():
        if season in seasons:
            return split
    raise ValueError(f"season {season} is outside 2010-{TEST_SEASON}")


def load_seasons(frame: pl.LazyFrame, seasons: Iterable[int]) -> pl.LazyFrame:
    requested = list(seasons)
    if "test" in [split_of(season) for season in requested]:
        raise FrozenTestSeasonError(f"season {TEST_SEASON} is frozen until the final evaluation")
    return _filter_seasons(frame, requested)


def load_test_season(frame: pl.LazyFrame) -> pl.LazyFrame:
    """Only scripts/evaluate_test.py may call this."""
    return _filter_seasons(frame, [TEST_SEASON])


def _filter_seasons(frame: pl.LazyFrame, seasons: list[int]) -> pl.LazyFrame:
    return frame.filter(pl.col(SEASON_COLUMN).is_in(seasons))
