"""The rules the staging tables must satisfy before they are written."""

import pandera.polars as pa
import polars as pl

from cycling_ratings.ingest.scope import ROAD_DISCIPLINES
from cycling_ratings.splits import SPLIT_SEASONS, TEST_SEASON
from cycling_ratings.stages import MIN_RIDERS
from cycling_ratings.staging.build import Staging
from cycling_ratings.terrain import CLASSES, SOURCES

# Two stages can be run on one day.
EXTRA_STAGES = 1


class StagingError(Exception):
    """A staging table breaks a rule."""


SCHEMAS = {
    "races": pa.DataFrameSchema(
        {
            "edition_id": pa.Column(pl.String, unique=True),
            "year": pa.Column(
                pl.Int64, pa.Check.in_range(SPLIT_SEASONS["warmup"].start, TEST_SEASON)
            ),
            "competition": pa.Column(pl.String),
            "tier": pa.Column(pl.String, pa.Check.isin(["first", "second"])),
            "kind": pa.Column(pl.String, pa.Check.isin(["one_day", "stages"])),
            "start_date": pa.Column(pl.Date, nullable=True),
            "end_date": pa.Column(pl.Date, nullable=True),
            "date_source": pa.Column(
                pl.String, pa.Check.isin(["edition page", "season page"]), nullable=True
            ),
        },
        strict=True,
    ),
    "finishes": pa.DataFrameSchema(
        {
            "finish_id": pa.Column(pl.String, unique=True),
            "edition_id": pa.Column(pl.String),
            "stage_order": pa.Column(pl.Int64, pa.Check.ge(1), nullable=True),
            "stage_label": pa.Column(pl.String, nullable=True),
            "listed_index": pa.Column(pl.Int64, pa.Check.ge(0), nullable=True),
            "stage_check": pa.Column(
                pl.String, pa.Check.isin(["name", "position", "unlisted"]), nullable=True
            ),
            "discipline": pa.Column(pl.String, pa.Check.isin(list(ROAD_DISCIPLINES))),
            "terrain": pa.Column(pl.String, pa.Check.isin(list(CLASSES)), nullable=True),
            "terrain_source": pa.Column(pl.String, pa.Check.isin(list(SOURCES))),
            "riders": pa.Column(pl.Int64, pa.Check.ge(MIN_RIDERS)),
        },
        strict=True,
    ),
    "results": pa.DataFrameSchema(
        {
            "finish_id": pa.Column(pl.String),
            "rider_id": pa.Column(pl.String),
            "rank": pa.Column(pl.Int64, pa.Check.in_range(1, 1000)),
            "restored": pa.Column(pl.Boolean),
            "team": pa.Column(pl.String, nullable=True),
            "result": pa.Column(pl.String, nullable=True),
        },
        unique=["finish_id", "rider_id"],
        strict=True,
    ),
    "riders": pa.DataFrameSchema(
        {
            "rider_id": pa.Column(pl.String, unique=True),
            "name": pa.Column(pl.String),
            "country": pa.Column(pl.String, pa.Check.str_matches(r"^[A-Z]{3}$")),
            "birth_year": pa.Column(pl.Int64, pa.Check.in_range(1950, 2005), nullable=True),
        },
        strict=True,
    ),
    "stage_types": pa.DataFrameSchema(
        {
            "edition_id": pa.Column(pl.String),
            "listed_index": pa.Column(pl.Int64, pa.Check.ge(0)),
            "stage_label": pa.Column(pl.String),
            "terrain": pa.Column(pl.String, pa.Check.isin(list(CLASSES))),
            "page": pa.Column(pl.String),
            "revision": pa.Column(pl.Int64),
        },
        unique=["edition_id", "listed_index"],
        strict=True,
    ),
}


def _dates(races: pl.DataFrame) -> pl.DataFrame:
    """Races with dates that cannot be right."""
    start, end = pl.col("start_date"), pl.col("end_date")
    return races.filter(
        (start.is_null() != end.is_null()) | (start > end) | (start.dt.year() != pl.col("year"))
    )


def _across(staging: Staging) -> list[str]:
    races, finishes, results = staging.races, staging.finishes, staging.results
    problems = []

    def report(what: str, rows: pl.DataFrame, column: str) -> None:
        if rows.height:
            examples = ", ".join(str(value) for value in rows[column].unique().sort().head(5))
            problems.append(f"{what}: {rows.height} ({examples})")

    report("races with impossible dates", _dates(races), "edition_id")
    report(
        "finishes without an edition",
        finishes.join(races, on="edition_id", how="anti"),
        "finish_id",
    )
    report(
        "results without a finish", results.join(finishes, on="finish_id", how="anti"), "finish_id"
    )
    report(
        "results without a rider",
        results.join(staging.riders, on="rider_id", how="anti"),
        "rider_id",
    )
    winners = results.filter(pl.col("rank") == 1)
    report(
        "finishes without a winner", finishes.join(winners, on="finish_id", how="anti"), "finish_id"
    )

    report(
        "finishes with a class and no source, or the reverse",
        finishes.filter(pl.col("terrain").is_null() != (pl.col("terrain_source") == "none")),
        "finish_id",
    )

    per_edition = (
        finishes.group_by("edition_id")
        .agg(pl.len().alias("finishes"), pl.col("stage_order").sort().alias("orders"))
        .join(races, on="edition_id")
    )
    one_day = races.filter(pl.col("kind") == "one_day").join(
        per_edition, on="edition_id", how="left"
    )
    report(
        "one-day races without exactly one finish",
        one_day.filter(pl.col("finishes").fill_null(0) != 1),
        "edition_id",
    )
    stage_races = per_edition.filter(pl.col("kind") == "stages")
    report(
        "stage races whose stages are not numbered from 1",
        stage_races.filter(pl.col("orders").ne_missing(pl.int_ranges(1, pl.col("finishes") + 1))),
        "edition_id",
    )
    days = (pl.col("end_date") - pl.col("start_date")).dt.total_days() + 1
    report(
        "stage races with more stages than days",
        stage_races.filter(pl.col("finishes") > days + EXTRA_STAGES),
        "edition_id",
    )
    return problems


def validate(staging: Staging) -> None:
    """Raises with every rule that is broken."""
    problems = []
    for name, schema in SCHEMAS.items():
        try:
            schema.validate(getattr(staging, name), lazy=True)
        except pa.errors.SchemaErrors as error:
            problems.append(f"{name}: {error}")
    problems += _across(staging)
    if problems:
        raise StagingError("\n".join(problems))
