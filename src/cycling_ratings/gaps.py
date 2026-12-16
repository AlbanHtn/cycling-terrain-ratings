"""The gap of each classified rider behind the winner of a finish.

The rules are in docs/decisions.md, "How the gap of a rider is read".
"""

import re
from itertools import groupby

import polars as pl

_DAY_FRACTION = re.compile(r"0\.\d{5,}")
_SCIENTIFIC_DAY_FRACTION = re.compile(r"\d\.\d{5,}E-\d{1,2}")
_CLOCK = re.compile(
    r"(?:(\d{1,2}(?::\d{2}){1,2}|\d{1,2}:\d{2}'\d{2}|\d{1,2}h\d{2}'\d{2}(?:''|\"\"?)?"
    r"|\d{1,2}'\d{2}(?:''|\"\"?)?)(?:[.,]\d+)?"
    r"|(\d{1,2}(?:\.\d{2}){1,2}))"
)
# a gap alone: a plain number of seconds, which the file also writes with ".00"
_PLAIN_SECONDS = re.compile(r"(\d+)(?:\.00)?")

# Finishes whose gaps are written with a field too many: none above 0 can be told apart.
_MISWRITTEN = frozenset(
    [f"2017-santos-tour-down-under-0{stage}" for stage in (4, 5, 6)]
    + [f"2017-tour-of-oman-0{stage}" for stage in (1, 2, 3)]
)

# How good a finish is: the ranks that must all have a gap, and the shares of its riders.
TOP_RANKS = 10
USABLE_SHARE = 0.95
INSUFFICIENT_SHARE = 0.5


def _seconds(text: str) -> int | None:
    clock = _CLOCK.fullmatch(text)
    if not clock:
        return None
    total = 0
    for part in re.findall(r"\d+", clock[1] or clock[2]):
        total = total * 60 + int(part)
    return total


def parse_result(text: str | None) -> tuple[str, int] | None:
    """`("gap", seconds)` or `("time", seconds)`, or None for a text that is neither."""
    text = (text or "").strip().lstrip("'").strip()
    if text.startswith("+"):
        written = text[1:].strip()
        plain = _PLAIN_SECONDS.fullmatch(written)
        seconds = int(plain[1]) if plain else _seconds(written)
        return None if seconds is None else ("gap", seconds)
    if _DAY_FRACTION.fullmatch(text) or _SCIENTIFIC_DAY_FRACTION.fullmatch(text):
        return "time", round(float(text) * 86400)
    seconds = _seconds(text)
    return None if seconds is None else ("time", seconds)


def _kept(gaps: list[int]) -> set[int]:
    """Positions of the largest set of gaps that never decrease and, among sets of that size, of
    greatest total."""
    best: list[tuple[int, int]] = []
    previous: list[int | None] = []
    for place, gap in enumerate(gaps):
        before = max(
            (other for other in range(place) if gaps[other] <= gap),
            key=best.__getitem__,
            default=None,
        )
        length, total = (0, 0) if before is None else best[before]
        best.append((length + 1, total + gap))
        previous.append(before)
    kept = set()
    place = max(range(len(gaps)), key=best.__getitem__, default=None)
    while place is not None:
        kept.add(place)
        place = previous[place]
    return kept


def _times_under_the_winner(
    rows: list[int], read: list[tuple[str, int] | None], ranks: list[int], winner: int | None
) -> set[int]:
    """The rows whose full time is really a gap: those under the winner's time, when they are more
    than half of the full times read after the winner. A time under the winner's is not a time of
    arrival."""
    if winner is None:
        return set()
    others = [row for row in rows if ranks[row] > 1 and read[row] and read[row][0] == "time"]
    under = {row for row in others if read[row][1] < winner}
    return under if 2 * len(under) > len(others) else set()


def add_gaps(results: pl.DataFrame) -> pl.DataFrame:
    """`results` with `gap_seconds` and `gap_status`, finish by finish in the order of the ranks.
    Needs the columns `finish_id`, `rider_id`, `rank` and `result`."""
    ordered = results.sort("finish_id", "rank", "rider_id")
    finishes, ranks = ordered["finish_id"].to_list(), ordered["rank"].to_list()
    read = [parse_result(text) for text in ordered["result"]]
    gaps: list[int | None] = [None] * ordered.height
    statuses = ["unreadable"] * ordered.height
    for _, group in groupby(range(ordered.height), key=finishes.__getitem__):
        rows = list(group)
        first = [read[row] for row in rows if ranks[row] == 1 and read[row]]
        winner = min((seconds for kind, seconds in first if kind == "time"), default=None)
        under = _times_under_the_winner(rows, read, ranks, winner)
        behind = {}
        for row in rows:
            if read[row] is None:
                continue
            kind, seconds = read[row]
            if kind == "gap" or row in under:
                behind[row] = seconds
            elif winner is not None:
                behind[row] = seconds - winner
        order = sorted(
            (row for row in behind if behind[row] >= 0),
            key=lambda row: (ranks[row], behind[row], row),
        )
        kept = {order[place] for place in _kept([behind[row] for row in order])}
        miswritten = finishes[rows[0]] in _MISWRITTEN
        for row in behind:
            if miswritten and behind[row] > 0:
                continue
            if row in kept:
                gaps[row], statuses[row] = behind[row], "ok"
            else:
                statuses[row] = "contradicts_rank"
    return ordered.with_columns(
        pl.Series("gap_seconds", gaps, dtype=pl.Int64),
        pl.Series("gap_status", statuses, dtype=pl.String),
    )


def finish_quality(results: pl.DataFrame) -> pl.DataFrame:
    """One row per finish of what `add_gaps` gives: `usable`, `check` or `insufficient`."""
    ok = pl.col("gap_status") == "ok"
    shares = results.group_by("finish_id").agg(
        top=ok.filter(pl.col("rank") <= TOP_RANKS).all(), share=ok.mean()
    )
    quality = (
        pl.when(pl.col("top") & (pl.col("share") >= USABLE_SHARE))
        .then(pl.lit("usable"))
        .when(pl.col("share") < INSUFFICIENT_SHARE)
        .then(pl.lit("insufficient"))
        .otherwise(pl.lit("check"))
    )
    return shares.select("finish_id", quality=quality).sort("finish_id")
