"""What a forecast may know: its field and the finishes run before it.

A model never receives the finish it forecasts. The rules are in docs/decisions.md,
"How forecasts are evaluated".
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol, Self

import numpy as np
import polars as pl


@dataclass(frozen=True)
class Tables:
    races: pl.DataFrame
    finishes: pl.DataFrame
    results: pl.DataFrame


@dataclass(frozen=True)
class Finish:
    """A finish a model learns from."""

    finish_id: str
    # the end of its edition: the dates of the stages are not known
    ended: date
    tier: str
    kind: str
    terrain: str | None
    # (rider_id, rank), winner first
    ranking: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Target:
    """A finish to forecast, as far as it is known before the start."""

    finish_id: str
    edition_id: str
    season: int
    # "later_stage" or "conditional" (on finishing)
    group: str
    terrain: str | None
    start: date
    field: tuple[str, ...]


@dataclass(frozen=True)
class Forecast:
    target: Target
    # in the order of the field
    log_strengths: np.ndarray


class Model(Protocol):
    def copy(self) -> Self: ...

    def update(self, finish: Finish) -> None: ...

    def log_strengths(
        self, field: Sequence[str], terrain: str | None, start: date
    ) -> np.ndarray: ...


def _finishes_by_edition(tables: Tables) -> dict[str, list[Finish]]:
    rankings = {
        finish_id: tuple(zip(riders, ranks, strict=True))
        for finish_id, riders, ranks in tables.results.sort("finish_id", "rank", "rider_id")
        .group_by("finish_id", maintain_order=True)
        .agg("rider_id", "rank")
        .iter_rows()
    }
    rows = (
        tables.finishes.select("finish_id", "edition_id", "stage_order", "terrain")
        .join(
            tables.races.select("edition_id", "end_date", "tier", "kind"),
            on="edition_id",
        )
        .sort("edition_id", "stage_order", "finish_id")
    )
    editions: dict[str, list[Finish]] = {}
    for row in rows.iter_rows(named=True):
        editions.setdefault(row["edition_id"], []).append(
            Finish(
                finish_id=row["finish_id"],
                ended=row["end_date"],
                tier=row["tier"],
                kind=row["kind"],
                terrain=row["terrain"],
                ranking=rankings.get(row["finish_id"], ()),
            )
        )
    return editions


def forecasts(
    tables: Tables, new_model: Callable[[], Model], wanted: Iterable[str]
) -> dict[str, Forecast]:
    """The forecasts of the wanted finishes, in the order of the starts.

    One model learns each edition once it is over. A copy of it, made at the start of an
    edition, learns the stages of that edition one by one: races that overlap do not see
    each other. Undated editions are neither learnt nor forecast.
    """
    wanted = set(wanted)
    editions = _finishes_by_edition(tables)
    dated = tables.races.filter(pl.col("start_date").is_not_null())
    starting = dated.sort("start_date", "edition_id").to_dicts()
    ending = dated.sort("end_date", "start_date", "edition_id").to_dicts()
    model, learnt = new_model(), 0
    found = {}
    for edition in starting:
        while learnt < len(ending) and ending[learnt]["end_date"] < edition["start_date"]:
            for finish in editions.get(ending[learnt]["edition_id"], []):
                model.update(finish)
            learnt += 1
        current = model.copy()
        previous = None
        for finish in editions.get(edition["edition_id"], []):
            if finish.finish_id in wanted:
                source = previous or finish
                target = Target(
                    finish_id=finish.finish_id,
                    edition_id=edition["edition_id"],
                    season=edition["year"],
                    group="later_stage" if previous else "conditional",
                    terrain=finish.terrain,
                    start=edition["start_date"],
                    field=tuple(sorted(rider for rider, _ in source.ranking)),
                )
                strengths = current.log_strengths(target.field, target.terrain, target.start)
                found[finish.finish_id] = Forecast(target, strengths)
            current.update(finish)
            previous = finish
    return found


def known_at(tables: Tables, finish_id: str) -> Tables:
    """The tables cut down to what is known before a finish.

    The finish itself stays, to be forecast. A later stage loses its result; elsewhere the
    riders are the field, so they stay and their ranks are moved one rider along.
    """
    target = tables.finishes.row(by_predicate=pl.col("finish_id") == finish_id, named=True)
    race = tables.races.row(by_predicate=pl.col("edition_id") == target["edition_id"], named=True)
    over = tables.races.filter(pl.col("end_date") < race["start_date"])["edition_id"]
    earlier = pl.col("edition_id").is_in(over.implode())
    own = pl.col("edition_id") == target["edition_id"]
    if target["stage_order"] is not None:
        own &= pl.col("stage_order") <= target["stage_order"]
    finishes = tables.finishes.filter(earlier | own)
    races = tables.races.filter(pl.col("edition_id").is_in(finishes["edition_id"].implode()))

    results = tables.results.filter(pl.col("finish_id").is_in(finishes["finish_id"].implode()))
    its_own = results.filter(pl.col("finish_id") == finish_id).sort("rank", "rider_id")
    results = results.filter(pl.col("finish_id") != finish_id)
    if (target["stage_order"] or 1) == 1:
        moved = its_own.with_columns(rank=its_own["rank"].shift(-1).fill_null(its_own["rank"][0]))
        results = pl.concat([results, moved])
    return Tables(races, finishes, results)


def replay_differences(
    tables: Tables,
    run: Callable[[Tables, list[str]], dict[str, Forecast]],
    finish_ids: Sequence[str],
) -> list[str]:
    """The finishes whose forecast changes once everything unknown at the time is removed."""
    full = run(tables, list(finish_ids))
    different = []
    for finish_id in finish_ids:
        again = run(known_at(tables, finish_id), [finish_id])[finish_id]
        first = full[finish_id]
        same = first.target == again.target and np.array_equal(
            first.log_strengths, again.log_strengths
        )
        if not same:
            different.append(finish_id)
    return different
