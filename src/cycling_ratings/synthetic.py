"""A peloton whose strengths are known, to test a model before it sees real races.

The design and the criterion a model has to meet on it are fixed in docs/decisions.md,
"What the synthetic peloton checks".
"""

from dataclasses import dataclass

import numpy as np
import polars as pl

from cycling_ratings.simulate import draw_orders
from cycling_ratings.terrain import CLASSES

RIDERS = 200
FIELD = 150
FINISHES_PER_CLASS = {"flat": 180, "hilly": 240, "mountain": 108, "itt": 54, "cobbles": 18}
OVERALL_SD = 1.0
TERRAIN_SD = 0.75

RECOVERY_SEEDS = range(5)
RECOVERY_THRESHOLD = 0.9


@dataclass(frozen=True)
class Peloton:
    # rider_id, overall, then the true log strength on each class
    strengths: pl.DataFrame
    # finish_id, terrain; in the order they were run
    finishes: pl.DataFrame
    # finish_id, rider_id, rank
    results: pl.DataFrame


def draw_peloton(
    rng: np.random.Generator,
    terrain_sd: float = TERRAIN_SD,
    finishes_per_class: dict[str, int] = FINISHES_PER_CLASS,
) -> Peloton:
    """Strengths that do not change over time, and the finishes they produce.

    With `terrain_sd` at 0 every rider is as strong on each class as overall.
    """
    riders = np.array([f"rider-{number:03d}" for number in range(RIDERS)])
    overall = rng.normal(0.0, OVERALL_SD, RIDERS)
    by_class = overall[:, None] + rng.normal(0.0, terrain_sd, (RIDERS, len(CLASSES)))
    counts = [finishes_per_class[terrain] for terrain in CLASSES]
    terrains = rng.permutation(np.repeat(CLASSES, counts)).tolist()

    finish_ids = [f"finish-{number:04d}" for number in range(len(terrains))]
    results = []
    for finish_id, terrain in zip(finish_ids, terrains, strict=True):
        starters = rng.choice(RIDERS, FIELD, replace=False)
        order = draw_orders(by_class[starters, CLASSES.index(terrain)], 1, rng)[0]
        results.append(
            pl.DataFrame(
                {"rider_id": riders[starters[order]].tolist(), "rank": range(1, FIELD + 1)}
            ).select(pl.lit(finish_id).alias("finish_id"), "rider_id", "rank")
        )

    return Peloton(
        strengths=pl.DataFrame(
            {"rider_id": riders.tolist(), "overall": overall}
            | {terrain: by_class[:, column] for column, terrain in enumerate(CLASSES)}
        ),
        finishes=pl.DataFrame({"finish_id": finish_ids, "terrain": terrains}),
        results=pl.concat(results),
    )


def recovery(peloton: Peloton, ratings: pl.DataFrame) -> dict[str, float]:
    """Spearman correlation, on each class, between ratings and true strengths.

    `ratings` has a `rider_id` column and one column per class, higher meaning stronger.
    """
    joined = peloton.strengths.join(ratings, on="rider_id", how="left", suffix="_rating")
    scores = {}
    for terrain in CLASSES:
        rating = joined[f"{terrain}_rating"]
        if rating.null_count() or rating.is_nan().any():
            raise ValueError(f"a rider has no rating on {terrain}")
        scores[terrain] = joined.select(
            pl.corr(terrain, f"{terrain}_rating", method="spearman")
        ).item()
    return scores
