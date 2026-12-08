"""Telling the stages of a stage race from its other standings.

The file labels neither stages nor classifications. A standing worth the stage points of its
edition, with a time, is taken to be a stage. Those stages are then matched to the stages a page
lists, by their winners.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import polars as pl

from cycling_ratings.ingest.audit import race_kind
from cycling_ratings.riders import name_words, names_match

EDITION = ["year", "competition"]
MIN_RIDERS = 10
# "4:00:00", "04h48'31''", "48:46", "00.03.05", with a stray quote at times, or a day fraction.
TIME = r"^'?\d{1,2}[:h.']\d{2}|^0\.\d{5,}$"
# Two names are spelled alike from this similarity of their words, from 0 to 1.
ALIKE = 0.8
# No stage lasts this long; the longest listed ones take seven and a half hours.
MAX_STAGE_HOURS = 8


def standings(history: pl.LazyFrame) -> pl.LazyFrame:
    """Runs of rows of one race: a new one starts where the rank goes down or a second rank 1
    appears, where the discipline changes or where rows of the file are skipped."""
    rank = pl.col("rank").cast(pl.Int64, strict=False)
    keys = [*EDITION, "discipline"]
    starts = (
        pl.any_horizontal(pl.col(key) != pl.col(key).shift(1) for key in keys)
        | (pl.col("row") != pl.col("row").shift(1) + 1)
        | (rank < rank.shift(1))
        | ((rank == 1) & (rank.shift(1) == 1))
    )
    return (
        history.sort("row")
        .with_columns(starts.fill_null(True).cast(pl.Int64).cum_sum().alias("standing"))
        .group_by("standing", maintain_order=True)
        .agg(
            *[pl.col(name).first() for name in (*keys, "tier", "classification", "row")],
            pl.len().alias("riders"),
            rank.first().alias("top_rank"),
            pl.col("fullname").first().alias("winner"),
            pl.col("result").first().alias("time"),
            pl.col("points")
            .first()
            .str.replace(",", ".")
            .cast(pl.Float64, strict=False)
            .alias("points"),
        )
        .rename({"row": "first_row"})
    )


def identify_stages(history: pl.LazyFrame) -> pl.LazyFrame:
    """The stages of the stage races, in order. The stage points are the largest positive value
    that two or more timed standings of the edition give their winner."""
    timed = (
        standings(history)
        .filter(race_kind() == "stages")
        .filter(
            (pl.col("riders") >= MIN_RIDERS)
            & (pl.col("top_rank") == 1)
            & pl.col("time").str.contains(TIME)
            & (pl.col("points") > 0)
        )
    )
    stage_points = (
        timed.group_by(*EDITION, "points")
        .len()
        .filter(pl.col("len") >= 2)
        .group_by(EDITION)
        .agg(pl.col("points").max())
    )
    return timed.join(stage_points, on=[*EDITION, "points"]).sort("first_row")


def is_running_total(time: str) -> bool:
    """Whether a winner's time is too long for a stage: a general classification after several."""
    if re.match(r"^0\.\d{5,}$", time):
        return float(time) * 24 >= MAX_STAGE_HOURS
    hours = re.match(r"^'?(\d{1,2})([:h.'])\d{2}([:h.'])\d{2}", time)
    # "7:25.02" is minutes, seconds and hundredths.
    if not hours or (hours[2], hours[3]) == (":", "."):
        return False
    return int(hours[1]) >= MAX_STAGE_HOURS


@dataclass(frozen=True)
class Match:
    """An identified stage the list agrees with. `listed` is None when the same winner could make
    it either of two listed stages."""

    listed: int | None
    found: int
    by: str


def align(listed: list[str], found: list[str]) -> list[tuple[int, int]]:
    """The most winners of the same name that can be paired one to one without crossing, as
    positions in `listed` and `found`."""
    best = [[0] * (len(found) + 1)]
    for wanted in listed:
        previous, current = best[-1], [0]
        for column, candidate in enumerate(found, start=1):
            paired = previous[column - 1] + 1 if names_match(candidate, wanted) else 0
            current.append(max(previous[column], current[column - 1], paired))
        best.append(current)
    pairs, row, column = [], len(listed), len(found)
    while row and column:
        same = names_match(found[column - 1], listed[row - 1])
        if same and best[row][column] == best[row - 1][column - 1] + 1:
            row, column = row - 1, column - 1
            pairs.append((row, column))
        elif best[row][column] == best[row - 1][column]:
            row -= 1
        else:
            column -= 1
    return pairs[::-1]


def _alike(one: str, other: str) -> bool:
    words, others = name_words(one), name_words(other)
    spelled = SequenceMatcher(None, " ".join(sorted(words)), " ".join(sorted(others)))
    return bool(words & others) or spelled.ratio() >= ALIKE


def match_stages(listed: list[str], found: list[str]) -> list[Match]:
    """Winners are matched by name first. Between two such matches, when as many stages remain on
    both sides, they are matched in order if the winners share a word or are spelled alike."""
    # Of two standings that fit one stage, the first is the stage: classifications follow it.
    pairs = [
        (len(listed) - 1 - row, len(found) - 1 - column)
        for row, column in align(listed[::-1], found[::-1])
    ][::-1]
    matches = [
        Match(row if row == latest else None, column, "name")
        for (row, column), (latest, _) in zip(pairs, align(listed, found), strict=True)
    ]
    bounds = [(-1, -1), *pairs, (len(listed), len(found))]
    for (row, column), (next_row, next_column) in zip(bounds, bounds[1:], strict=False):
        if next_row - row != next_column - column:
            continue
        for offset in range(1, next_row - row):
            if _alike(listed[row + offset], found[column + offset]):
                matches.append(Match(row + offset, column + offset, "position"))
    return sorted(matches, key=lambda match: match.found)
