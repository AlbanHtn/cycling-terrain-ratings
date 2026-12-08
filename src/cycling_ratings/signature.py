"""Whether each terrain class has winners of its own, on the seasons up to 2018.

The measure is fixed in docs/decisions.md, "How winner signatures are measured", and its verdict in
"The verdict on a pair of classes drops its ratio".
"""

from itertools import combinations
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.splits import load_seasons
from cycling_ratings.staging.report import TERRAIN_COLUMNS
from cycling_ratings.synthetic import RECOVERY_SEEDS, TERRAIN_SD, draw_peloton

TABLES_PATH = Path("data/staging")
REPORT_PATH = Path("reports/terrain_signature.md")
SEASONS = range(2010, 2019)
CLASS_ORDER = tuple(TERRAIN_COLUMNS)
# Every cobbled finish is a one-day race: these pairs are compared among one-day races.
ONE_DAY_PAIRS = (("flat", "cobbles"), ("hilly", "cobbles"))
SHUFFLES = 10_000
SEED = 0
# A distinct pair with a ratio over this is also tried merged by the models.
MERGE_RATIO = 0.8
SIGNIFICANCE = 0.05
MAIN_RIDERS = 2
# The pairs that must come out distinct on a synthetic peloton with strengths by class.
LARGE_PAIRS = (("flat", "hilly"), ("flat", "mountain"), ("hilly", "mountain"))
NAMED_WINNERS = 3
_BATCH = 1000


class SyntheticCheckError(Exception):
    """The measure does not behave as expected where the truth is known."""


def classed_finishes(races: pl.DataFrame, finishes: pl.DataFrame) -> pl.DataFrame:
    """The finishes that have a class, with what their edition says of them."""
    editions = load_seasons(races.lazy(), SEASONS).select("edition_id", "year", "tier", "kind")
    return (
        finishes.lazy()
        .filter(pl.col("terrain").is_not_null())
        .join(editions, on="edition_id")
        .sort("finish_id")
        .collect()
    )


def winners(classed: pl.DataFrame, results: pl.DataFrame) -> tuple[pl.DataFrame, int]:
    """The finishes with their winner, and how many have not exactly one."""
    first = (
        results.filter(pl.col("rank") == 1)
        .filter(pl.len().over("finish_id") == 1)
        .select("finish_id", "rider_id")
    )
    found = classed.join(first, on="finish_id", maintain_order="left")
    return found, classed.height - found.height


def pair_finishes(table: pl.DataFrame, first: str, second: str) -> pl.DataFrame:
    pair = table.filter(pl.col("terrain").is_in([first, second]))
    if (first, second) in ONE_DAY_PAIRS:
        pair = pair.filter(pl.col("kind") == "one_day")
    return pair.sort("year", "tier", "finish_id")


def compare(table: pl.DataFrame, first: str, second: str, shuffles: int = SHUFFLES) -> dict:
    """Couples of one finish of each class won by one rider, against shuffled classes."""
    pair = pair_finishes(table, first, second)
    codes = pair.select(
        rider=pl.col("rider_id").rank("dense"),
        edition=pl.col("edition_id").rank("dense"),
        stratum=pl.struct("year", "tier").rank("dense"),
    )
    rider, edition, stratum = (codes[name].to_numpy() for name in codes.columns)
    same = (rider[:, None] == rider[None, :]) & (edition[:, None] != edition[None, :])
    one, other = np.nonzero(np.triu(same))
    labels = (pair["terrain"] == first).to_numpy()
    observed = int(np.count_nonzero(labels[one] != labels[other]))

    rng = np.random.default_rng(SEED)
    strata = [np.flatnonzero(stratum == code) for code in np.unique(stratum)]
    counts = np.empty(shuffles, dtype=np.int64)
    for start in range(0, shuffles, _BATCH):
        batch = np.tile(labels, (min(_BATCH, shuffles - start), 1))
        for members in strata:
            batch[:, members] = rng.permuted(batch[:, members], axis=1)
        counts[start : start + len(batch)] = (batch[:, one] != batch[:, other]).sum(axis=1)

    expected = float(counts.mean())
    return {
        "first": first,
        "second": second,
        "finishes": (int(labels.sum()), int((~labels).sum())),
        "observed": observed,
        "expected": expected,
        "ratio": observed / expected if expected else None,
        "p": float((1 + np.count_nonzero(counts <= observed)) / (1 + shuffles)),
    }


def holm(p_values: list[float]) -> list[float]:
    corrected = [0.0] * len(p_values)
    highest = 0.0
    for place, index in enumerate(sorted(range(len(p_values)), key=p_values.__getitem__)):
        highest = max(highest, min(1.0, (len(p_values) - place) * p_values[index]))
        corrected[index] = highest
    return corrected


def verdict(corrected: float) -> str:
    return "distinct" if corrected < SIGNIFICANCE else "not shown"


def merge_to_try(row: dict) -> bool:
    return row["verdict"] == "distinct" and row["ratio"] > MERGE_RATIO


def signature(table: pl.DataFrame, shuffles: int = SHUFFLES) -> list[dict]:
    """One row per pair of classes, with its verdict."""
    rows = [compare(table, *pair, shuffles=shuffles) for pair in combinations(CLASS_ORDER, 2)]
    for row, corrected in zip(rows, holm([row["p"] for row in rows]), strict=True):
        row["corrected"] = corrected
        row["verdict"] = verdict(corrected)
    return rows


def main_riders(table: pl.DataFrame, first: str, second: str) -> list[str]:
    """The riders who won the most finishes of a pair."""
    won = pair_finishes(table, first, second).group_by("rider_id").len()
    return won.sort(["len", "rider_id"], descending=[True, False])["rider_id"].to_list()[
        :MAIN_RIDERS
    ]


def synthetic_winners(classed: pl.DataFrame, seed: int, terrain_sd: float) -> pl.DataFrame:
    """Winners of a synthetic peloton, with as many finishes of each class and kind."""
    counts = dict(classed.group_by("terrain").len().iter_rows())
    one_day = dict(
        classed.filter(pl.col("kind") == "one_day").group_by("terrain").len().iter_rows()
    )
    peloton = draw_peloton(
        np.random.default_rng(seed),
        terrain_sd,
        {terrain: counts.get(terrain, 0) for terrain in CLASS_ORDER},
    )
    among_class = pl.int_range(pl.len()).over("terrain")
    wanted = pl.col("terrain").replace_strict(one_day, default=0, return_dtype=pl.Int64)
    return (
        peloton.results.filter(pl.col("rank") == 1)
        .join(peloton.finishes, on="finish_id")
        .sort("finish_id")
        .with_columns(
            edition_id=pl.col("finish_id"),
            year=pl.lit(0),
            tier=pl.lit("synthetic"),
            kind=pl.when(among_class < wanted).then(pl.lit("one_day")).otherwise(pl.lit("stages")),
        )
    )


def check_synthetic(classed: pl.DataFrame, shuffles: int = SHUFFLES) -> dict:
    """In how many pelotons each pair comes out distinct, without and with strengths by class."""
    check = {pair: [0, 0] for pair in combinations(CLASS_ORDER, 2)}
    for column, terrain_sd in enumerate((0.0, TERRAIN_SD)):
        for seed in RECOVERY_SEEDS:
            table = synthetic_winners(classed, seed, terrain_sd)
            for row in signature(table, shuffles):
                check[row["first"], row["second"]][column] += row["verdict"] == "distinct"
    return {pair: tuple(counts) for pair, counts in check.items()}


def passes(check: dict) -> bool:
    return all(without == 0 for without, _ in check.values()) and all(
        check[pair][1] == len(RECOVERY_SEEDS) for pair in LARGE_PAIRS
    )


def _table(header: list[str], rows: list) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines]


def _ratio(ratio: float | None) -> str:
    return "none" if ratio is None else f"{ratio:.2f}"


def _pair_rows(rows: list[dict], table: pl.DataFrame) -> list:
    written = []
    for row in rows:
        pair = row["first"], row["second"]
        others = table.filter(~pl.col("rider_id").is_in(main_riders(table, *pair)))
        without = compare(others, *pair, shuffles=SHUFFLES)
        written.append(
            [
                *pair,
                "{} / {}".format(*row["finishes"]),
                row["observed"],
                f"{row['expected']:.1f}",
                _ratio(row["ratio"]),
                _ratio(without["ratio"]),
                f"{row['p']:.4f}",
                f"{row['corrected']:.4f}",
                row["verdict"],
                "yes" if merge_to_try(row) else "no",
            ]
        )
    return written


def _class_rows(rows: list[dict], table: pl.DataFrame, riders: pl.DataFrame) -> list:
    written = []
    for terrain, label in TERRAIN_COLUMNS.items():
        won = (
            table.filter(pl.col("terrain") == terrain)
            .group_by("rider_id")
            .len()
            .join(riders.select("rider_id", "name"), on="rider_id")
            .sort(["len", "name"], descending=[True, False])
        )
        main = ", ".join(
            f"{name} ({count})"
            for name, count in won.head(NAMED_WINNERS).select("name", "len").iter_rows()
        )
        pairs = [row["verdict"] for row in rows if terrain in (row["first"], row["second"])]
        distinct = pairs.count("distinct")
        written.append(
            [
                label,
                won["len"].sum(),
                won.height,
                main,
                f"{distinct} of {len(pairs)}",
                "yes" if distinct == len(pairs) else "no",
            ]
        )
    return written


def render(
    check: dict, rows: list[dict], table: pl.DataFrame, left_out: int, riders: pl.DataFrame
) -> str:
    pelotons = len(RECOVERY_SEEDS)
    lines = [
        "# Winners by terrain class",
        "",
        "Seasons 2010 to 2018. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English "
        "Wikipedia (CC BY-SA 4.0). The measure and its verdict were fixed before any winner was "
        'looked at: `docs/decisions.md`, "How winner signatures are measured" and "The verdict on '
        'a pair of classes drops its ratio". Written by `make staging`.',
        "",
        "## On a synthetic peloton",
        "",
        f"Pelotons, out of {pelotons}, in which a pair comes out distinct, with as many finishes "
        "of each class as the real ones.",
        "",
        *_table(
            ["First", "Second", "Without strengths by class", "With them"],
            [[*pair, *counts] for pair, counts in check.items()],
        ),
        "",
        "## Pairs of classes",
        "",
        f"{table.height} finishes with a class and one winner, {left_out} left out without."
        " Same winner counts the couples of one finish of each class, from two editions, that one "
        "rider won; expected is its mean once the two classes are shuffled within season and tier. "
        f"The column without main winners drops the {MAIN_RIDERS} riders with most finishes of the "
        "pair and decides nothing. Cobbles against flat and hilly: one-day races only. A distinct "
        f"pair with a ratio over {MERGE_RATIO} is also tried merged by the models.",
        "",
        *_table(
            [
                "First",
                "Second",
                "Finishes",
                "Same winner",
                "Expected",
                "Ratio",
                "Ratio without main winners",
                "p",
                "Corrected p",
                "Verdict",
                "Merge to try",
            ],
            _pair_rows(rows, table),
        ),
        "",
        "## Classes",
        "",
        "A class has winners of its own when all its pairs are distinct.",
        "",
        *_table(
            ["Class", "Finishes", "Winners", "Most wins", "Pairs distinct", "Winners of its own"],
            _class_rows(rows, table, riders),
        ),
        "",
        "## What this does not show",
        "",
        "- Riders choose their races, while the shuffle takes any rider as able to win any finish "
        "of the season and tier. Part of a difference may come from who starts.",
        "- Form is not separated from terrain, and a race won again in a later season counts like "
        "any other couple. Cobbled races all fall within a few weeks of spring.",
        "- Distinct does not mean far apart: the ratio says how far.",
        "- Only winners are counted, nothing of the places behind them.",
        "- Different winners do not show that ratings by class forecast better.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    races = pl.read_parquet(TABLES_PATH / "races.parquet")
    classed = classed_finishes(races, pl.read_parquet(TABLES_PATH / "finishes.parquet"))
    check = check_synthetic(classed)
    if not passes(check):
        raise SyntheticCheckError(f"no real winner is read: {check}")
    results = (
        pl.scan_parquet(TABLES_PATH / "results.parquet")
        .join(classed.lazy(), on="finish_id", how="semi")
        .collect()
    )
    table, left_out = winners(classed, results)
    riders = pl.read_parquet(TABLES_PATH / "riders.parquet")
    report = render(check, signature(table), table, left_out, riders)
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
