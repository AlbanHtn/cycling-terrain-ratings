"""Whether the gain of the ratings by terrain holds with the types announced before the races.

The rule is in docs/decisions.md, "How the types announced before the races are measured on 2012
to 2018".
"""

from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.eval_report import EVALUATED, rankings_of, read_tables, wanted_finishes
from cycling_ratings.evaluate import bootstrap_difference
from cycling_ratings.forecasts import Tables
from cycling_ratings.ingest.revision_check import EARLIER_PATH
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.terrain import CLASSES
from cycling_ratings.terrain_checks import losses

REPORT_PATH = Path("reports/announced_types.md")
GLOBAL = "one rating for all classes"
BUILT = "types read today, as built"
COVERED = "types read today, where a type was announced"
ANNOUNCED = "types announced before the start"


def announced_classes(
    finishes: pl.DataFrame, found: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The classes of variants 2 and 3: today's and the announced ones, on the same stages."""
    listed = found.select("finish_id", "before", listed=pl.lit(True))
    joined = finishes.join(listed, on="finish_id", how="left", maintain_order="left")
    kept = pl.col("listed").is_null()
    typed = pl.col("before").is_in(list(CLASSES))
    return tuple(
        joined.with_columns(terrain=pl.when(kept).then("terrain").when(typed).then(source)).select(
            finishes.columns
        )
        for source in ("terrain", "before")
    )


def verdict(gain: tuple[float, float, float]) -> str:
    return "the gain holds" if gain[2] < 0 else "back to scoping"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render(
    stages: int,
    means: dict[str, float],
    gains: dict[str, tuple[float, float, float]],
    edits: tuple[float, float, float],
) -> str:
    rows = []
    for name, mean in means.items():
        gain = gains.get(name)
        against = [f"{gain[0]:+.3f}", f"{gain[1]:+.3f} to {gain[2]:+.3f}"] if gain else ["-", "-"]
        rows.append([name, f"{mean:.3f}", *against])
    parts = [
        "# The ratings by terrain with the types announced before the races",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        f"{stages} stages with an earlier stage, 2012 to 2018, in sample. The rule is in "
        '`docs/decisions.md`, "How the types announced before the races are measured on 2012 to '
        '2018". Written by `uv run python -m cycling_ratings.announced_check`.',
        _table(["Classes", "Log loss of the winner", "Against one rating", "95% interval"], rows),
        "The intervals resample whole editions. Types announced before the start against types "
        "read today on the same stages, which is what the later edits are worth: "
        f"{edits[0]:+.3f} ({edits[1]:+.3f} to {edits[2]:+.3f}).",
        f"Verdict: {verdict(gains[ANNOUNCED])}.",
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    fitting = wanted_finishes(tables, EVALUATED)
    rankings = rankings_of(tables, fitting)
    found = pl.read_csv(EARLIER_PATH, schema_overrides={"before": pl.String})

    covered, announced = announced_classes(tables.finishes, found)
    given = {BUILT: tables.finishes, COVERED: covered, ANNOUNCED: announced}
    scored = {GLOBAL: losses(tables, SETTING, fitting, rankings)}
    for name, finishes in given.items():
        classed = Tables(tables.races, finishes, tables.results)
        scored[name] = losses(classed, TERRAIN_SETTING, fitting, rankings)

    edition_of = dict(tables.finishes.select("finish_id", "edition_id").iter_rows())
    stages = list(scored[GLOBAL])
    editions = [edition_of[stage] for stage in stages]
    values = {name: np.array([loss[stage] for stage in stages]) for name, loss in scored.items()}
    gains = {name: bootstrap_difference(values[name] - values[GLOBAL], editions) for name in given}
    edits = bootstrap_difference(values[ANNOUNCED] - values[COVERED], editions)
    means = {name: float(value.mean()) for name, value in values.items()}
    REPORT_PATH.write_text(render(len(stages), means, gains, edits), encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written: {verdict(gains[ANNOUNCED])}")


if __name__ == "__main__":
    main()
