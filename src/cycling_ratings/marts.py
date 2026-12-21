"""`make marts`: the tables the app reads, for the dated finishes of 2012 to 2020.

The rules are in docs/decisions.md, "What the tables of the app hold" and "The stage race page".
"""

import hashlib
import io
from dataclasses import dataclass, fields
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings import reliability
from cycling_ratings.eval_report import read_tables, wanted_finishes
from cycling_ratings.evaluate import DRAWS, TOP, top10_probabilities, winner_probabilities
from cycling_ratings.forecasts import Forecast, Tables, forecasts
from cycling_ratings.frozen import PLACKETT_LUCE, check_inputs
from cycling_ratings.gaps import add_gaps, finish_quality
from cycling_ratings.ratings.plackett_luce import PlackettLuce
from cycling_ratings.simulate import draw_orders
from cycling_ratings.simulate_race import Scales, SpreadPlackettLuce, race_cards
from cycling_ratings.splits import SPLIT_SEASONS, split_of
from cycling_ratings.staging.__main__ import TABLES_PATH

MARTS_PATH = Path("app/data")
SHOWN = range(SPLIT_SEASONS["dev"].start, SPLIT_SEASONS["buffer"].stop)
SIZE_LIMIT = 10_000_000


@dataclass(frozen=True)
class Marts:
    """One table per file. What comes from Wikipedia is only in `wikipedia`."""

    finishes: pl.DataFrame
    riders: pl.DataFrame
    wikipedia: pl.DataFrame
    cards: pl.DataFrame


def _field_table(forecast: Forecast, scales: Scales, draws: int) -> pl.DataFrame:
    finish_id, field = forecast.target.finish_id, forecast.target.field
    strengths = scales.top10 * forecast.log_strengths
    # the draws of the evaluation, so that the top 10 and the place agree
    seed = int.from_bytes(hashlib.sha256(finish_id.encode()).digest()[:8])
    orders = draw_orders(strengths, draws, np.random.default_rng(seed))
    places = np.empty_like(orders)
    np.put_along_axis(places, orders, np.arange(1, len(field) + 1)[None, :], axis=1)
    if np.ptp(strengths):
        top10 = (places <= TOP).mean(axis=0)
    else:
        top10 = top10_probabilities(strengths, finish_id, draws)
    return pl.DataFrame(
        {
            "finish_id": [finish_id] * len(field),
            "rider_id": list(field),
            "p_win": winner_probabilities(scales.win * forecast.log_strengths),
            "p_top10": top10,
            "median_place": np.median(places, axis=0),
        },
        schema_overrides={
            "p_win": pl.Float32,
            "p_top10": pl.Float32,
            "median_place": pl.Float32,
        },
    )


def _riders(
    tables: Tables, field: pl.DataFrame, results: pl.DataFrame, names: pl.DataFrame
) -> pl.DataFrame:
    # the finish the field of a later stage comes from
    sources = tables.finishes.sort("edition_id", "stage_order", "finish_id").select(
        "finish_id",
        source=pl.col("finish_id").shift(1).over("edition_id").fill_null(pl.col("finish_id")),
    )
    earlier = results.select(source="finish_id", rider_id="rider_id", team_before="team")
    classified = results.select(
        "finish_id",
        "rider_id",
        "team",
        "gap_seconds",
        "gap_status",
        "restored",
        place="rank",
    )
    return (
        field.join(classified, on=["finish_id", "rider_id"], how="full", coalesce=True)
        .join(sources, on="finish_id", how="left")
        .join(earlier, on=["source", "rider_id"], how="left")
        .join(names, on="rider_id", how="left")
        # the team of the result is not known before the start; outside the field there is no other
        .with_columns(team=pl.when(pl.col("p_win").is_null()).then("team").otherwise("team_before"))
        .select(
            "finish_id",
            "rider_id",
            "name",
            "team",
            "p_win",
            "p_top10",
            "median_place",
            pl.col("place").cast(pl.Int16),
            pl.col("gap_seconds").cast(pl.Int32),
            "gap_status",
            "restored",
        )
        # not by place: riders of equal chances would be listed in the order of the finish
        .sort("finish_id", "rider_id")
    )


def _cards(tables: Tables, wanted: list[str]) -> pl.DataFrame:
    """The strengths of the riders at the start of each stage race shown, for each of its stages.

    The terrain of a stage is not in it: it only chose the strength.
    """
    shown = tables.finishes.filter(pl.col("finish_id").is_in(wanted))
    sizes = shown.group_by("edition_id").len()
    staged = sizes.filter(pl.col("len") > 1)["edition_id"].sort().to_list()
    cards = race_cards(tables, partial(SpreadPlackettLuce, PLACKETT_LUCE), staged)
    schema = {"finish_id": pl.String, "rider_id": pl.String, "log_strength": pl.Float64}
    stages = [
        pl.DataFrame(
            {
                "finish_id": stage.finish_id,
                "rider_id": list(card.field),
                "log_strength": stage.log_strengths,
            },
            schema=schema,
        )
        for card in cards.values()
        for stage in card.stages
    ]
    return pl.concat([pl.DataFrame(schema=schema), *stages]).sort("finish_id", "rider_id")


def build(tables: Tables, names: pl.DataFrame, scales: Scales, draws: int = DRAWS) -> Marts:
    wanted = wanted_finishes(tables, SHOWN)
    found = forecasts(tables, partial(PlackettLuce, PLACKETT_LUCE), wanted)
    shown = pl.DataFrame({"finish_id": wanted})
    results = add_gaps(tables.results.join(shown, on="finish_id", how="semi"))
    field = pl.concat([_field_table(found[finish_id], scales, draws) for finish_id in wanted])

    finishes = (
        tables.finishes.join(shown, on="finish_id", how="semi")
        .join(tables.races, on="edition_id", how="left")
        .join(
            pl.DataFrame(
                {
                    "finish_id": wanted,
                    "group": [found[finish_id].target.group for finish_id in wanted],
                    "field_size": [len(found[finish_id].target.field) for finish_id in wanted],
                }
            ),
            on="finish_id",
        )
        .join(finish_quality(results), on="finish_id", how="left")
        .sort("finish_id")
    )
    splits = {season: split_of(season) for season in SHOWN}
    return Marts(
        finishes=finishes.select(
            "finish_id",
            "edition_id",
            race="competition",
            season="year",
            split=pl.col("year").replace_strict(splits, return_dtype=pl.String),
            tier="tier",
            stage_order="stage_order",
            group="group",
            field_size="field_size",
            gaps="quality",
        ),
        riders=_riders(tables, field, results, names),
        wikipedia=finishes.select(
            "finish_id",
            "start_date",
            "end_date",
            stage="stage_label",
            terrain="terrain",
            terrain_source="terrain_source",
            listed_index="listed_index",
        ),
        cards=_cards(tables, wanted),
    )


def serialise(marts: Marts) -> dict[str, bytes]:
    files = {}
    for field in fields(marts):
        buffer = io.BytesIO()
        getattr(marts, field.name).write_parquet(buffer, compression="zstd", compression_level=19)
        files[f"{field.name}.parquet"] = buffer.getvalue()
    return files


def write(marts: Marts, path: Path, limit: int = SIZE_LIMIT) -> dict[str, int]:
    """The size of each file written. Nothing is written when they are too large in all."""
    files = serialise(marts)
    sizes = {name: len(content) for name, content in files.items()}
    if sum(sizes.values()) > limit:
        raise ValueError(f"the tables have a size of {sum(sizes.values())} bytes, above {limit}")
    path.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (path / name).write_bytes(content)
    return sizes


def main() -> None:
    check_inputs(TABLES_PATH)
    tables = read_tables(TABLES_PATH, SHOWN.stop - 1)
    names = pl.read_parquet(TABLES_PATH / "riders.parquet", columns=["rider_id", "name"])
    sizes = write(build(tables, names, Scales.from_frozen()), MARTS_PATH)
    for name, size in sizes.items():
        print(f"{(MARTS_PATH / name).as_posix()}: {size / 1e6:.2f} MB")
    print(f"total: {sum(sizes.values()) / 1e6:.2f} MB")
    reliability.main()


if __name__ == "__main__":
    main()
