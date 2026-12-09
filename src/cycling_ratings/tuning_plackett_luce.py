"""The settings of the Plackett-Luce rating, first on the synthetic peloton.

The grids and the rules are in docs/decisions.md, "The Plackett-Luce rating".
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.ratings.plackett_luce import PlackettLuce, Setting
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    TERRAIN_SD,
    Peloton,
    draw_peloton,
    recovery,
)
from cycling_ratings.tuning import PELOTON_CHOICE_SEEDS, model_ratings

REPORT_PATH = Path("reports/plackett_luce_settings.md")

PRIORS = (0.25, 0.5, 1, 2, 4, 8, 16, 32, 64)
RHOS = (0, 0.25, 1, 4)
PELOTON_GRID = [Setting(prior, rho=rho) for rho in RHOS for prior in PRIORS]
# chosen on seeds 100 to 104 by the run of 2026-12-09, which passed on seeds 0 to 4
PELOTON_SETTING = Setting(prior=0.5, rho=1)


def peloton_ratings(peloton: Peloton, setting: Setting) -> pl.DataFrame:
    return model_ratings(peloton, PlackettLuce(setting))


def lowest_recoveries(
    setting: Setting, seeds: Sequence[int], terrain_sd: float = TERRAIN_SD
) -> list[float]:
    """For each peloton, the lowest Spearman correlation over the classes."""
    found = []
    for seed in seeds:
        peloton = draw_peloton(np.random.default_rng(seed), terrain_sd=terrain_sd)
        found.append(min(recovery(peloton, peloton_ratings(peloton, setting)).values()))
    return found


def choose(scores: dict[Setting, list[float]]) -> Setting:
    """The setting with deviations whose lowest correlation is the highest; the first of a tie."""
    return max((setting for setting in scores if setting.rho > 0), key=lambda s: min(scores[s]))


def _values(values: Sequence[float]) -> str:
    return ", ".join(f"{value:.4f}" for value in values)


def render(scores: dict[Setting, list[float]], verdict: list[float]) -> str:
    chosen = choose(scores)
    lowest = [min(values) for values in scores.values()]
    without = max(min(values) for setting, values in scores.items() if setting.rho == 0)
    parts = [
        "# Settings of the Plackett-Luce rating",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "The Plackett-Luce rating". Written by '
        "`uv run python -m cycling_ratings.tuning_plackett_luce`.",
        "## Synthetic peloton",
        f"{len(scores)} settings on pelotons with deviations by class, seeds "
        f"{PELOTON_CHOICE_SEEDS.start} to {PELOTON_CHOICE_SEEDS.stop - 1}: their lowest Spearman "
        f"correlation goes from {min(lowest):.4f} to {max(lowest):.4f}. Without deviations the "
        f"best is {without:.4f}. Chosen among those with deviations: prior = {chosen.prior:g}, "
        f"rho = {chosen.rho:g}.",
        f"With it, on seeds {RECOVERY_SEEDS.start} to {RECOVERY_SEEDS.stop - 1}, the lowest "
        f"correlation of each peloton is {_values(verdict)} ({RECOVERY_THRESHOLD} asked).",
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    scores = {setting: lowest_recoveries(setting, PELOTON_CHOICE_SEEDS) for setting in PELOTON_GRID}
    chosen = choose(scores)
    verdict = lowest_recoveries(chosen, RECOVERY_SEEDS)
    REPORT_PATH.write_text(render(scores, verdict), encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written, chosen {chosen}, verdict {verdict}")
    if min(verdict) < RECOVERY_THRESHOLD:
        raise SystemExit("the synthetic peloton is failed: Plackett-Luce stops before real races")
    if chosen != PELOTON_SETTING:
        raise RuntimeError(f"the synthetic peloton no longer gives what was recorded: {chosen}")


if __name__ == "__main__":
    main()
