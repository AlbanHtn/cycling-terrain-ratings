"""What the gain of the ratings by terrain rests on, on 2012 to 2018. Decides nothing.

Every variant keeps the setting of the Elo by terrain and has its own beta. See docs/decisions.md,
"What a review of the Elo by terrain settled".
"""

from collections.abc import Sequence
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.eval_report import EVALUATED, rankings_of, read_tables, wanted_finishes
from cycling_ratings.evaluate import fit_scale, fitting_sample, winner_probabilities
from cycling_ratings.forecasts import Tables, forecasts
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Elo, Setting
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.terrain import CLASSES

REPORT_PATH = Path("reports/terrain_checks.md")
SEEDS = range(3)
GLOBAL, BUILT = "one rating for all classes", "classes as built"


def dealt_again(finishes: pl.DataFrame, groups: Sequence, seed: int) -> pl.DataFrame:
    """The classes shuffled among the finishes of each group, "no class" included."""
    terrain = finishes["terrain"].to_list()
    rng = np.random.default_rng(seed)
    members: dict = {}
    for row, group in enumerate(groups):
        members.setdefault(group, []).append(row)
    dealt = list(terrain)
    for group in sorted(members):
        rows = members[group]
        for row, source in zip(rows, rng.permutation(rows), strict=True):
            dealt[row] = terrain[source]
    return finishes.with_columns(terrain=pl.Series(dealt, dtype=pl.String))


def relabelled(finishes: pl.DataFrame, names: dict[str, str | None]) -> pl.DataFrame:
    return finishes.with_columns(pl.col("terrain").replace(names))


def losses(
    tables: Tables, setting: Setting, fitting: list[str], rankings: dict
) -> dict[str, float]:
    """The log loss of the winner of each finish the numbers are fitted on."""
    found = forecasts(tables, partial(Elo, setting), fitting)
    scores, winners, _, finish_ids = fitting_sample([found[f] for f in fitting], rankings)
    beta = fit_scale(scores, winners)
    return {
        finish_id: float(-np.log(winner_probabilities(beta * values)[winner]))
        for finish_id, values, winner in zip(finish_ids, scores, winners, strict=True)
    }


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render(means: dict[str, float], by_check: dict[str, tuple[int, float]]) -> str:
    parts = [
        "# What the gain of the ratings by terrain rests on",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        "Stages with an earlier stage, 2012 to 2018, in sample. These figures decide nothing. "
        "Written by `uv run python -m cycling_ratings.terrain_checks`.",
        "## Classes given to the model",
        "The setting is that of the Elo by terrain, with a beta of its own for each line.",
        _table(
            ["Classes", "Log loss of the winner", "Against one rating"],
            [[name, f"{mean:.3f}", f"{mean - means[GLOBAL]:+.3f}"] for name, mean in means.items()],
        ),
        "## Gain by the way a stage was matched to its page",
        "A stage takes its type from the listed stage its winner points to, by name or by place "
        "in the list; a standing without a list has none from a page.",
        _table(
            ["Stage matched by", "Stages", "Against one rating"],
            [
                [check, str(number), f"{gain:+.3f}"]
                for check, (number, gain) in sorted(by_check.items())
            ],
        ),
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    fitting = wanted_finishes(tables, EVALUATED)
    rankings = rankings_of(tables, fitting)

    def scored(finishes: pl.DataFrame, setting: Setting = TERRAIN_SETTING) -> dict[str, float]:
        return losses(Tables(tables.races, finishes, tables.results), setting, fitting, rankings)

    finishes = tables.finishes
    keys = finishes.join(
        tables.races.select("edition_id", "year"), on="edition_id", maintain_order="left"
    )
    global_losses = scored(finishes, SETTING)
    built = scored(finishes)
    variants = {}
    for seed in SEEDS:
        variants[f"dealt again within each season, seed {seed}"] = dealt_again(
            finishes, keys["year"].to_list(), seed
        )
    for seed in SEEDS:
        variants[f"dealt again within each edition, seed {seed}"] = dealt_again(
            finishes, finishes["edition_id"].to_list(), seed
        )
    variants["flat and hilly merged"] = relabelled(finishes, {"hilly": "flat"})
    for kept in (("itt", "mountain"), ("itt",)):
        names = {terrain: None for terrain in CLASSES if terrain not in kept}
        variants[f"only {' and '.join(kept)}"] = relabelled(finishes, names)

    means = {GLOBAL: np.mean(list(global_losses.values())), BUILT: np.mean(list(built.values()))}
    means |= {name: np.mean(list(scored(given).values())) for name, given in variants.items()}
    checks = dict(finishes.select("finish_id", "stage_check").iter_rows())
    gains: dict[str, list[float]] = {}
    for finish_id, loss in built.items():
        gains.setdefault(checks[finish_id], []).append(loss - global_losses[finish_id])
    by_check = {check: (len(found), float(np.mean(found))) for check, found in gains.items()}
    REPORT_PATH.write_text(render(means, by_check), encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
