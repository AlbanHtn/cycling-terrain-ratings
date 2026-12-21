"""The finish line of a finish: the riders at their official gaps behind the winner.

Positions are shares of the road, 0 on the line and 1 at its far end. The page only draws them.
"""

from itertools import groupby

import polars as pl

from cycling_ratings.course import GAP_NOT_GIVEN, gap_text, percent, with_forecast_rank

# the first two minutes are drawn to scale on three fifths of a longer road
BREAK_SECONDS = 120
BREAK_AT = 0.6
# on a shorter road, the three fifths would stretch what comes after the break instead
UNBROKEN_SECONDS = BREAK_SECONDS / BREAK_AT
# the shortest road: a finish in one time still has a length
SHORTEST_SECONDS = 10
ROUND_SECONDS = (0, 10, 30, 60, 120, 300, 600, 1200, 1800, 3000)


def position(seconds: float, knots: list) -> float:
    """Where `seconds` behind the winner falls on the road, linear between two knots."""
    for (start, low), (end, high) in zip(knots, knots[1:], strict=False):
        if seconds <= end:
            return low + (high - low) * (seconds - start) / (end - start)
    return knots[-1][1]


def _knots(longest: int) -> list:
    if longest <= UNBROKEN_SECONDS:
        return [[0, 0.0], [max(longest, SHORTEST_SECONDS), 1.0]]
    return [[0, 0.0], [BREAK_SECONDS, BREAK_AT], [longest, 1.0]]


def _clock(seconds: int) -> str:
    return gap_text(1, seconds, "ok").removeprefix("+")


def forecast_band(rank: int | None) -> str:
    if rank is None:
        return "out"
    if rank <= 3:
        return "top3"
    return "top10" if rank <= 10 else "other"


def _classified(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    # ranked on the whole field before the riders without a place are left out
    rows = with_forecast_rank(riders.filter(pl.col("finish_id") == finish_id))
    return rows.filter(pl.col("place").is_not_null()).sort("place", "rider_id")


def surname(name: str) -> str:
    """The surname as the file writes it, or the whole name if none stands out."""
    # the file writes surnames in capitals, "McNULTY" included
    # a first name in two parts, "Jean-Pierre", is mostly lower case
    words = [
        word
        for word in name.split()
        if sum(map(str.isupper, word)) * 2 > sum(map(str.isalpha, word))
    ]
    return " ".join(words) or name


def _tag(row: dict) -> str | None:
    """What is written beside a rider on the road: the winner and the three put first."""
    said = ["winner"] if row["place"] == 1 else []
    rank = row["forecast_rank"]
    if rank is not None and rank <= 3:
        # a bare number beside a finish would read as a place
        said.append(f"forecast {rank}")
    return f"{surname(row['name'])} ({', '.join(said)})" if said else None


def _rider(row: dict) -> dict:
    rank = row["forecast_rank"]
    return {
        "name": row["name"],
        "team": row["team"],
        "place": row["place"],
        "forecast": rank,
        "chance": None if row["p_win"] is None else percent(row["p_win"]),
        "band": forecast_band(rank),
        "restored": row["restored"],
        "tag": _tag(row),
    }


def road(riders: pl.DataFrame, finish_id: str) -> dict:
    """What the finish line draws, in plain values: a group is the riders of one official gap."""
    rows = _classified(riders, finish_id).filter(pl.col("gap_status") == "ok")
    rows = rows.sort("gap_seconds", "place", "rider_id").to_dicts()
    knots = _knots(rows[-1]["gap_seconds"] if rows else 0)
    groups = []
    for seconds, members in groupby(rows, key=lambda row: row["gap_seconds"]):
        members = [_rider(row) for row in members]
        label = gap_text(1, seconds, "ok")
        if len(members) > 1:
            label = f"{label} ({len(members)})"
        groups.append(
            {
                "seconds": seconds,
                "at": position(seconds, knots),
                "label": label,
                "riders": members,
            }
        )
    ticks = [
        {"seconds": seconds, "at": position(seconds, knots), "label": _clock(seconds)}
        for seconds in ROUND_SECONDS
        if seconds <= knots[-1][0]
    ]
    return {
        "view": "observed",
        "label": "Observed · official gaps",
        "knots": knots,
        "ticks": ticks,
        "groups": groups,
    }


def contradiction_share(riders: pl.DataFrame) -> float:
    """The share of the read times of classified riders that contradict the ranking."""
    read = riders.filter(pl.col("gap_status").is_in(["ok", "contradicts_rank"]))
    return (read["gap_status"] == "contradicts_rank").mean()


def apart(riders: pl.DataFrame, finish_id: str) -> pl.DataFrame:
    """The classified riders who cannot be drawn, with the reason."""
    rows = _classified(riders, finish_id).filter(pl.col("gap_status") != "ok")
    return rows.select(
        "place",
        pl.col("name").alias("rider"),
        "team",
        why=pl.col("gap_status").replace_strict(GAP_NOT_GIVEN, return_dtype=pl.String),
    )
