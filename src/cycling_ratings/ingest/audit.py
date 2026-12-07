"""Checks run on the results file before anything is built on it (vision section 3)."""

import re
from dataclasses import dataclass

import polars as pl

from cycling_ratings.ingest.scope import classification_class, in_scope

DATE_PATTERN = (
    r"^(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}\.\d{1,2}\.\d{2,4}"
    r"|\d{1,2} [A-Za-z]{3,9} \d{4})"
)
STAGE_NAME_PATTERN = r"(?i)stage|[eé]tape|prologue"
STATUS_CODES = ("DNF", "DNS", "DSQ", "DQ", "OTL", "LAP")
FINISH_KEYS = ["year", "competition", "discipline", "classification"]


def date_like_columns(frame: pl.LazyFrame, min_share: float = 0.5) -> list[str]:
    """Text columns in which most known values look like a calendar date."""
    schema = frame.collect_schema()
    names = [name for name, dtype in schema.items() if dtype == pl.String]
    known = lambda name: pl.col(name).filter(pl.col(name) != "NA")  # noqa: E731
    shares = frame.select(
        [
            (known(name).str.contains(DATE_PATTERN).sum() / known(name).len()).alias(name)
            for name in names
        ]
    ).collect(engine="streaming")
    return [name for name in names if (shares[name].item() or 0) >= min_share]


def stage_columns(names: list[str]) -> list[str]:
    return [name for name in names if re.search(r"(?i)stage|[eé]tape|prologue|round", name)]


def race_kind() -> pl.Expr:
    stages = classification_class().str.starts_with("2.") | (classification_class() == "CPE")
    return pl.when(stages).then(pl.lit("stages")).otherwise(pl.lit("one_day"))


def stage_name_share(frame: pl.LazyFrame) -> float:
    """Share of stage-race editions whose competition name says which stage it is."""
    editions = (
        in_scope(frame)
        .filter(race_kind() == "stages")
        .select("year", "competition")
        .unique()
        .select(pl.col("competition").str.contains(STAGE_NAME_PATTERN).mean())
        .collect(engine="streaming")
    )
    return editions.item()


def calendar_order(frame: pl.LazyFrame, calendar: list[tuple[str, str]]) -> pl.DataFrame:
    """Whether the races of `calendar`, listed from earliest to latest, appear in the file
    from last to first within each year. Needs a row order, so `frame` must come straight
    from the reader."""
    race = pl.coalesce(
        *[
            pl.when(pl.col("competition").str.contains(pattern)).then(pl.lit(label))
            for label, pattern in calendar
        ]
    )
    first_rows = (
        in_scope(frame.with_row_index("row"))
        .with_columns(race.alias("race"))
        .filter(pl.col("race").is_not_null())
        .group_by("year", "race")
        .agg(pl.col("row").min().alias("first_row"))
        .collect(engine="streaming")
    )
    labels = [label for label, _ in calendar]
    rows = []
    for (year,), group in first_rows.group_by("year", maintain_order=False):
        positions = dict(zip(group["race"], group["first_row"], strict=True))
        found = [positions[label] for label in labels if label in positions]
        in_order = len(found) == len(labels) and all(
            later < earlier for earlier, later in zip(found, found[1:], strict=False)
        )
        rows.append({"year": year, "found": len(found), "in_order": in_order})
    return pl.DataFrame(
        rows, schema={"year": pl.Int64, "found": pl.Int64, "in_order": pl.Boolean}
    ).sort("year")


def finish_blocks(frame: pl.LazyFrame) -> pl.LazyFrame:
    """Standings of the scope, cut where the rank starts over.

    The file has no stage or classification label, so a finish is a run of consecutive rows
    of one race whose ranks keep increasing.
    """
    rank = pl.col("rank").cast(pl.Int64, strict=False)
    previous = rank.shift(1).over(FINISH_KEYS, order_by="row")
    starts_over = previous.is_null() | (rank <= previous).fill_null(False)
    return (
        in_scope(frame.with_row_index("row"))
        .with_columns(
            race_kind().alias("kind"),
            starts_over.cast(pl.Int64).cum_sum().over(FINISH_KEYS, order_by="row").alias("block"),
        )
        .group_by(*FINISH_KEYS, "kind", "block")
        .agg(
            pl.len().alias("n"),
            rank.filter(rank.is_between(1, 20)).n_unique().alias("top20"),
            (rank.min() == 1).alias("starts_at_1"),
            pl.col("row").min().alias("first_row"),
        )
        .sort("first_row")
    )


def top20_completeness(finishes: pl.LazyFrame) -> pl.DataFrame:
    return (
        finishes.group_by("kind", "year")
        .agg(pl.len().alias("finishes"), (pl.col("top20") == 20).sum().alias("complete"))
        .sort("kind", "year")
        .collect(engine="streaming")
    )


def rank_anomalies(frame: pl.LazyFrame) -> pl.DataFrame:
    rank = pl.col("rank").cast(pl.Int64, strict=False)
    kind = (
        pl.when(rank.is_null())
        .then(pl.lit("non_numeric"))
        .when(rank < 0)
        .then(pl.lit("negative"))
        .when(rank == 0)
        .then(pl.lit("zero"))
        .when(rank > 1000)
        .then(pl.lit("above_1000"))
    )
    return (
        frame.with_columns(kind.alias("kind"))
        .filter(pl.col("kind").is_not_null())
        .group_by("kind", "rank", "result")
        .agg(pl.len().alias("rows"))
        .sort(["kind", "rows", "rank"], descending=[False, True, False])
        .collect(engine="streaming")
    )


def status_results(frame: pl.LazyFrame) -> pl.DataFrame:
    rank = pl.col("rank").cast(pl.Int64, strict=False)
    return (
        frame.filter(pl.col("result").is_in(STATUS_CODES))
        .group_by("result")
        .agg(
            pl.len().alias("rows"),
            (rank > 0).fill_null(False).mean().alias("positive_rank_share"),
        )
        .sort("result")
        .collect(engine="streaming")
    )


def normalise_name(column: str = "fullname") -> pl.Expr:
    """Lower case, no accents or punctuation, words sorted so that the order does not matter."""
    folded = (
        pl.col(column)
        .str.normalize("NFKD")
        .str.replace_all(r"\p{M}", "")
        .str.to_lowercase()
        .str.replace_many({"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ł": "l"})
    )
    words = folded.str.replace_all(r"[^\p{L} ]", " ").str.split(" ")
    return words.list.eval(pl.element().filter(pl.element() != "")).list.sort().list.join(" ")


@dataclass(frozen=True)
class RiderMatching:
    rows: int
    usable_rows: int
    names: int
    names_in_several_countries: int
    names_with_variants: int
    riders: int
    riders_with_birth_spread: int
    ambiguous_rows: int

    @property
    def ambiguity_rate(self) -> float:
        return self.ambiguous_rows / self.usable_rows


def rider_matching(frame: pl.LazyFrame) -> RiderMatching:
    """How far name, country and birth year (season minus age) identify a rider.

    A birth year can be off by one with the way ages are rounded, so only a spread above
    one year is counted as two people.
    """
    named = in_scope(frame).filter(pl.col("fullname") != "NA")
    rows = named.select(pl.len()).collect(engine="streaming").item()
    usable = (
        named.filter(pl.col("country") != "NA")
        .select(
            "fullname",
            normalise_name().alias("name"),
            "country",
            (pl.col("year") - pl.col("age").cast(pl.Int64, strict=False)).alias("birth_year"),
        )
        .filter(pl.col("birth_year").is_not_null())
        .collect(engine="streaming")
    )
    by_name = usable.group_by("name").agg(
        pl.col("country").n_unique().alias("countries"),
        pl.col("fullname").n_unique().alias("spellings"),
    )
    by_rider = usable.group_by("name", "country").agg(
        (pl.col("birth_year").max() - pl.col("birth_year").min()).alias("spread")
    )
    flagged = usable.join(by_name, on="name").join(by_rider, on=["name", "country"])
    ambiguous = (pl.col("countries") > 1) | (pl.col("spread") > 1)
    return RiderMatching(
        rows=rows,
        usable_rows=usable.height,
        names=by_name.height,
        names_in_several_countries=by_name.filter(pl.col("countries") > 1).height,
        names_with_variants=by_name.filter(pl.col("spellings") > 1).height,
        riders=by_rider.height,
        riders_with_birth_spread=by_rider.filter(pl.col("spread") > 1).height,
        ambiguous_rows=flagged.filter(ambiguous).height,
    )
