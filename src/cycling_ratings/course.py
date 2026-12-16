"""What the race page shows, read from the tables of the app."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import polars as pl

SPLIT_NOTICES = {
    "dev": "In sample: the settings of the model were chosen on 2012 to 2018, this season "
    "included. These forecasts are not a test of it.",
    "tune": "2019 was scored once, with settings fixed on 2012 to 2018. It also decided that "
    "this model was kept over a simpler one, so it is not a neutral test of that choice.",
    "buffer": "2020 only updates the ratings: nothing was chosen or scored on it.",
}
GROUP_NOTICES = {
    "conditional": "One-day race, or a stage with no earlier stage in the file: the field is "
    "the riders who finished, known only after the start. Chances are given that the rider "
    "finishes.",
    "later_stage": "The field is the riders classified on the previous stage. The forecast uses "
    "only what is dated before this stage, earlier stages included.",
}
GAPS_NOTICES = {
    "check": "Some gaps of this finish are missing or contradict the ranking.",
    "insufficient": "Most gaps of this finish are not available.",
}
NO_TERRAIN = "No terrain class: the forecast uses the rider's overall rating only."
EMPTY_PLACE = "Some places of this finish have no rider in the results file."
TERRAIN_NAMES = {"itt": "time trial"}
GAP_NOT_GIVEN = {"contradicts_rank": "time contradicts the ranking", "unreadable": "not given"}


def load(folder: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    finishes = pl.read_parquet(folder / "finishes.parquet")
    wikipedia = pl.read_parquet(folder / "wikipedia.parquet")
    riders = pl.read_parquet(folder / "riders.parquet")
    return finishes.join(wikipedia, on="finish_id", how="left", maintain_order="left"), riders


def finish_label(finish: Mapping) -> str:
    stage = finish["stage"]
    if finish["stage_order"] is None:
        label = "One-day race"
    elif stage is None:
        label = f"Unlabelled stage (finish {finish['stage_order']})"
    elif stage in ("P", "Prologue"):
        label = "Prologue"
    elif stage.startswith("Stage "):
        label = stage
    else:
        label = f"Stage {stage}"
    terrain = finish["terrain"]
    return label if terrain is None else f"{label} · {TERRAIN_NAMES.get(terrain, terrain)}"


def _has_empty_place(places: Sequence[int | None]) -> bool:
    # tied riders share a place, so a place is only empty when one comes later than its turn
    given = sorted(place for place in places if place is not None)
    return any(place > turn for turn, place in enumerate(given, start=1))


def notices(finish: Mapping, places: Sequence[int | None] = ()) -> list[str]:
    said = [SPLIT_NOTICES[finish["split"]], GROUP_NOTICES[finish["group"]]]
    if finish["gaps"] in GAPS_NOTICES:
        said.append(GAPS_NOTICES[finish["gaps"]])
    if finish["terrain"] is None:
        said.append(NO_TERRAIN)
    if _has_empty_place(places):
        said.append(EMPTY_PLACE)
    return said


def percent(p: float) -> str:
    return "<0.1%" if p < 0.001 else f"{p:.1%}"


def gap_text(place: int | None, gap_seconds: int | None, gap_status: str | None) -> str:
    if place is None:
        return "no place in the file"
    if gap_status != "ok":
        return GAP_NOT_GIVEN[gap_status]
    minutes, seconds = divmod(gap_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"+{hours}:{minutes:02d}:{seconds:02d}"
    return f"+{minutes}:{seconds:02d}"


def _field(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    # by rider where chances are equal, never in the order of the result
    return riders.filter(pl.col("finish_id") == finish_id, pl.col("p_win").is_not_null()).sort(
        "p_win", "rider_id", descending=[True, False]
    )


def start_view(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    return _field(riders, finish_id).select(
        pl.col("name").alias("rider"), "team", "p_win", "p_top10", "median_place"
    )


def with_forecast_rank(rows: pl.DataFrame) -> pl.DataFrame:
    """The rows of one finish with the rank the forecast gave each rider of its field."""
    return rows.with_columns(forecast_rank=pl.col("p_win").rank("min", descending=True))


def result_view(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    """Every rider of the finish: the classified in their places, then the field without one."""
    rows = with_forecast_rank(riders.filter(pl.col("finish_id") == finish_id))
    classified = rows.filter(pl.col("place").is_not_null()).sort("place", "rider_id")
    unplaced = rows.filter(pl.col("place").is_null()).sort(
        "p_win", "rider_id", descending=[True, False]
    )
    rows = pl.concat([classified, unplaced])
    gaps = [
        gap_text(place, gap, status)
        for place, gap, status in rows.select("place", "gap_seconds", "gap_status").iter_rows()
    ]
    return rows.with_columns(
        gap=pl.Series(gaps, dtype=pl.String),
        note=pl.concat_str(
            pl.when(pl.col("p_win").is_null()).then(pl.lit("not in the forecast field")),
            pl.when(pl.col("restored")).then(pl.lit("row put back")),
            separator=", ",
            ignore_nulls=True,
        ),
    ).select(
        "place",
        pl.col("name").alias("rider"),
        "team",
        "gap",
        "forecast_rank",
        "p_win",
        "p_top10",
        "median_place",
        "note",
    )


def _ordinal(rank: int) -> str:
    suffix = (
        "th" if rank % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(rank % 10, "th")
    )
    return f"{rank}{suffix}"


def winner_summary(riders: pl.DataFrame, finish_id: str, group: str) -> str:
    winner = riders.filter(pl.col("finish_id") == finish_id, pl.col("place") == 1).row(
        0, named=True
    )
    name, p = winner["name"], winner["p_win"]
    if p is None:
        return f"Winner: {name}, who was not in the field of the forecast."
    chances = _field(riders, finish_id)["p_win"]
    rank = _ordinal(int((chances > p).sum()) + 1)
    if (chances == p).sum() > 1:
        rank = f"joint {rank}"
    opening = "Among the riders who finished" if group == "conditional" else "Before the start"
    return (
        f"Winner: {name}. {opening}, the forecast ranked them {rank} of {chances.len()} "
        f"and gave them {percent(p)} to win."
    )
