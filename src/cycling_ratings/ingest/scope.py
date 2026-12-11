"""Reading the results file and selecting the project's scope."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from cycling_ratings.splits import TEST_SEASON, load_seasons

ROAD_DISCIPLINES = ("Individual Road Race", "Individual Time Trial")

# Classes are read from the part of `classification` before the first " - ".
# CPE, AU1 and the historic classes label the 2010 ProTour and World Calendar races.
FIRST_TIER = ("1.UWT", "2.UWT", "CPE", "AU1", "1.CH", "2.CH")
SECOND_TIER = ("1.HC", "2.HC", "1.Pro", "2.Pro")

# What the 2021 coverage may read: no standings, no rider.
METADATA_COLUMNS = (
    "sport",
    "discipline",
    "classification",
    "competition",
    "jr_u23_elite_masters",
    "year",
    "class_code",
    "gender",
)


def read_results(path: Path) -> pl.LazyFrame:
    """Every column as text, since missing values are written NA; only `year` is parsed."""
    frame = pl.scan_csv(path, separator=";", infer_schema=False)
    return frame.with_columns(pl.col("year").cast(pl.Int64, strict=False))


def read_history(path: Path, seasons: Iterable[int]) -> pl.LazyFrame:
    """The scope of past seasons, never 2021. `row` is the position in the file, which carries
    the order of the stages."""
    return in_scope(load_seasons(read_results(path).with_row_index("row"), seasons))


def mask_test_season(frame: pl.LazyFrame) -> pl.LazyFrame:
    """Empties every column but the metadata in the rows of the test season, and in rows whose
    season cannot be read."""
    hidden = [name for name in frame.collect_schema().names() if name not in METADATA_COLUMNS]
    return frame.with_columns(
        pl.when(pl.col("year") != TEST_SEASON).then(pl.col(name)).alias(name) for name in hidden
    )


def classification_class() -> pl.Expr:
    return pl.col("classification").str.split(" - ").list.first()


def tier() -> pl.Expr:
    return (
        pl.when(classification_class().is_in(FIRST_TIER))
        .then(pl.lit("first"))
        .when(classification_class().is_in(SECOND_TIER))
        .then(pl.lit("second"))
    )


def elite_men_road(frame: pl.LazyFrame) -> pl.LazyFrame:
    return frame.filter(
        (pl.col("sport") == "road")
        & (pl.col("jr_u23_elite_masters") == "Elite")
        & (pl.col("gender") == "M")
        & pl.col("discipline").is_in(ROAD_DISCIPLINES)
    )


def in_scope(frame: pl.LazyFrame) -> pl.LazyFrame:
    return (
        elite_men_road(frame)
        .with_columns(tier().alias("tier"))
        .filter(pl.col("tier").is_not_null())
    )


def _class_counts(frame: pl.LazyFrame, by: list[str]) -> pl.LazyFrame:
    return (
        elite_men_road(frame)
        .with_columns(tier().fill_null("excluded").alias("tier"))
        .group_by(*by, "tier", "classification", "class_code")
        .agg(pl.len().alias("rows"))
        .sort(*by, "tier", "classification", "class_code")
    )


def classes_by_year(frame: pl.LazyFrame) -> pl.DataFrame:
    return _class_counts(frame, ["year"]).collect(engine="streaming")


@dataclass(frozen=True)
class Season2021Coverage:
    rows: int
    scope_rows: int
    scope_competitions: int
    last_competition: str | None
    classes: pl.DataFrame
    races: dict[str, bool] = field(default_factory=dict)


def season_2021_coverage(
    frame: pl.LazyFrame, calendar: list[tuple[str, str]]
) -> Season2021Coverage:
    """Counts only. Standings and rider names are never selected.

    The file lists the races of a season from the latest to the earliest, so the first
    in-scope row of 2021 belongs to the latest race present. `calendar` lists races by label
    and name pattern; the result says which of them have a row in the scope.
    """
    season = frame.select(METADATA_COLUMNS).with_row_index("row").filter(pl.col("year") == 2021)
    scope = in_scope(season).sort("row")
    counts = (
        pl.concat(
            [
                season.select(pl.len().alias("rows")),
                scope.select(
                    pl.len().alias("scope_rows"),
                    pl.col("competition").n_unique().alias("scope_competitions"),
                    pl.col("competition").first().alias("last_competition"),
                ),
                scope.select(
                    [
                        pl.col("competition").str.contains(pattern).any().alias(f"race:{label}")
                        for label, pattern in calendar
                    ]
                ),
            ],
            how="horizontal",
        )
        .collect(engine="streaming")
        .row(0, named=True)
    )
    races = {label: counts[f"race:{label}"] for label, _ in calendar}
    classes = _class_counts(season, []).collect(engine="streaming")
    return Season2021Coverage(
        counts["rows"],
        counts["scope_rows"],
        counts["scope_competitions"],
        counts["last_competition"],
        classes,
        races,
    )


def season_2021_names(frame: pl.LazyFrame) -> pl.DataFrame:
    """The races of the scope in 2021 and their class, to complete the catalogues before the test
    season is read. Standings and rider names are never selected."""
    season = frame.select(METADATA_COLUMNS).filter(pl.col("year") == 2021)
    return (
        in_scope(season)
        .select("competition", classification_class().alias("class"))
        .unique()
        .sort("competition", "class")
        .collect(engine="streaming")
    )


def read_2021_names(path: Path) -> pl.DataFrame:
    return season_2021_names(read_results(path))


def read_with_test_season(
    path: Path, seasons: Iterable[int], load_test: Callable[[pl.LazyFrame], pl.LazyFrame]
) -> pl.LazyFrame:
    """The scope of past seasons and of the test season, with the row of the file. Only the
    evaluation of the test season passes `load_test`, the gate of `splits`."""
    frame = read_results(path).with_row_index("row")
    return in_scope(pl.concat([load_seasons(frame, seasons), load_test(frame)]))
