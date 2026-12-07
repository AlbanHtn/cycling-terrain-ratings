"""Telling the stages of a stage race from its other standings.

The file labels neither stages nor classifications. A standing worth the stage points of its
edition, with a time, is taken to be a stage.
"""

import polars as pl

from cycling_ratings.ingest.audit import race_kind

EDITION = ["year", "competition"]
MIN_RIDERS = 10
# "4:00:00", "04h48'31''", "48:46", "00.03.05", with a stray quote at times, or a day fraction.
TIME = r"^'?\d{1,2}[:h.']\d{2}|^0\.\d{5,}$"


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
