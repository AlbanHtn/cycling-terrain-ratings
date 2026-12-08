"""`make ratings`: chooses the settings of the Elo.

The grids and the rules are in docs/decisions.md, "The grids of the global Elo".
"""

from collections.abc import Callable, Sequence
from datetime import date
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.eval_report import EVALUATED, rankings_of, read_tables, wanted_finishes
from cycling_ratings.evaluate import fit_scale, fitting_sample, winner_probabilities
from cycling_ratings.forecasts import Finish, Model, Tables, forecasts
from cycling_ratings.ratings.elo import SETTING, Elo, Setting
from cycling_ratings.ratings.points import PointsRanking
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    Peloton,
    draw_peloton,
    recovery,
)
from cycling_ratings.terrain import CLASSES

REPORT_PATH = Path("reports/elo_settings.md")

# every product of the v0 and m first written down: 0.25 to 256
PELOTON_GRID = [Setting(2.0**power) for power in range(-2, 9)]
PELOTON_CHOICE_SEEDS = range(100, 105)
# chosen on those seeds by `make ratings`
PELOTON_SETTING = Setting(step=0.5)
# the lists of the settings tried on real races
REAL_AXES = {
    "places": (3, 10, 20, None),
    "step": (0.5, 2, 8, 32, 128),
    "half_life": (180, 365, 730, None),
}
ROUNDS = 10
# the date only matters to the decay, which the peloton leaves off
PELOTON_DAY = date(2000, 1, 1)


def elo_ratings(peloton: Peloton, setting: Setting) -> pl.DataFrame:
    """The ratings after all the finishes of a peloton, the same on every class."""
    rankings = {
        finish_id: tuple(zip(riders, ranks, strict=True))
        for finish_id, riders, ranks in peloton.results.group_by("finish_id")
        .agg("rider_id", "rank")
        .iter_rows()
    }
    model = Elo(setting)
    for finish_id in peloton.finishes["finish_id"]:
        model.update(Finish(finish_id, PELOTON_DAY, "first", "one_day", None, rankings[finish_id]))
    riders = peloton.strengths["rider_id"].to_list()
    rating = model.log_strengths(riders, None, PELOTON_DAY)
    return pl.DataFrame({"rider_id": riders} | {terrain: rating for terrain in CLASSES})


def lowest_recoveries(setting: Setting, seeds: Sequence[int]) -> list[float]:
    """For each peloton without terrain, the lowest Spearman correlation over the classes."""
    found = []
    for seed in seeds:
        peloton = draw_peloton(np.random.default_rng(seed), terrain_sd=0.0)
        found.append(min(recovery(peloton, elo_ratings(peloton, setting)).values()))
    return found


def choose_on_peloton(
    grid: Sequence[Setting], score: Callable[[Setting], list[float]]
) -> tuple[Setting, dict[Setting, list[float]]]:
    scores = {setting: score(setting) for setting in grid}
    return max(grid, key=lambda setting: min(scores[setting])), scores


def settings_of(axes: dict) -> list[Setting]:
    return [
        Setting(step=step, places=places, half_life=half_life)
        for places, step, half_life in product(axes["places"], axes["step"], axes["half_life"])
    ]


def widen(axes: dict, best: Setting) -> dict | None:
    """The lists with one more value wherever the best setting is at an end; None if nowhere.

    Every place, one place and no half-life are ends that nothing lies beyond.
    """
    wider = dict(axes)
    if best.step == min(axes["step"]):
        wider["step"] = (best.step / 4, *axes["step"])
    elif best.step == max(axes["step"]):
        wider["step"] = (*axes["step"], best.step * 4)
    if best.places not in (None, 1) and best.places == min(filter(None, axes["places"])):
        wider["places"] = (1, *axes["places"])
    days = [half_life for half_life in axes["half_life"] if half_life]
    if best.half_life == min(days):
        wider["half_life"] = (best.half_life // 2, *axes["half_life"])
    elif best.half_life == max(days):
        wider["half_life"] = (*days, best.half_life * 2, None)
    return None if wider == axes else wider


def search(
    axes: dict, score: Callable[[Setting], tuple[float, float]]
) -> tuple[Setting, dict[Setting, tuple[float, float]]]:
    """The setting with the lowest log loss, and (log loss, beta) of every setting tried."""
    scores = {}
    for _ in range(ROUNDS):
        for setting in settings_of(axes):
            if setting not in scores:
                scores[setting] = score(setting)
        best = min(scores, key=lambda setting: scores[setting][0])
        wider = widen(axes, best)
        if wider is None:
            return best, scores
        axes = wider
    raise RuntimeError(f"the best setting is still at the end of a list: {best}")


def _loss_and_scale(
    tables: Tables, new_model: Callable[[], Model], fitting: list[str], rankings: dict
) -> tuple[float, float]:
    found = forecasts(tables, new_model, fitting)
    scores, winners, _, _ = fitting_sample([found[finish] for finish in fitting], rankings)
    scale = fit_scale(scores, winners)
    losses = [
        -np.log(winner_probabilities(scale * values)[winner])
        for values, winner in zip(scores, winners, strict=True)
    ]
    return float(np.mean(losses)), scale


def score_on_races(
    tables: Tables, setting: Setting, fitting: list[str], rankings: dict
) -> tuple[float, float]:
    """Log loss of the winner on the later stages, and the beta that gives it."""
    return _loss_and_scale(tables, partial(Elo, setting), fitting, rankings)


def baselines(tables: Tables, fitting: list[str], rankings: dict) -> tuple[float, float]:
    """Log loss of the reference and of the floor on the same finishes."""
    reference, _ = _loss_and_scale(tables, PointsRanking, fitting, rankings)
    found = forecasts(tables, PointsRanking, fitting)
    scores = fitting_sample([found[finish] for finish in fitting], rankings)[0]
    return reference, float(np.mean([np.log(len(values)) for values in scores]))


def _cells(setting: Setting) -> list[str]:
    return [
        "every" if setting.places is None else str(setting.places),
        f"{setting.step:g}",
        "none" if setting.half_life is None else str(setting.half_life),
    ]


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render(
    peloton: dict[Setting, list[float]],
    verdict: list[float],
    used: list[float],
    best: Setting,
    scores: dict[Setting, tuple[float, float]],
    reference: float,
    floor: float,
) -> str:
    chosen = max(peloton, key=lambda setting: min(peloton[setting]))
    lowest = [min(values) for values in peloton.values()]
    header = ["Places read", "Step", "Half-life, days"]
    ranked = sorted(scores, key=lambda setting: scores[setting][0])
    places, step, half_life = _cells(best)
    parts = [
        "# Settings of the global Elo",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "The global Elo" and "The grids of the global '
        'Elo". Written by `make ratings`.',
        "## Synthetic peloton",
        f"{len(peloton)} settings on the pelotons of seeds {PELOTON_CHOICE_SEEDS.start} to "
        f"{PELOTON_CHOICE_SEEDS.stop - 1}: their lowest Spearman correlation goes from "
        f"{min(lowest):.4f} to {max(lowest):.4f}. Chosen: step = {chosen.step:g}.",
        f"With it, on seeds {RECOVERY_SEEDS.start} to {RECOVERY_SEEDS.stop - 1}, the lowest "
        f"correlation of each peloton is {', '.join(f'{value:.4f}' for value in verdict)} "
        f"({RECOVERY_THRESHOLD} asked).",
        "That check hands the model the whole finishing order, and so does not cover the setting "
        "chosen on real races below. With that setting the same pelotons give "
        f"{', '.join(f'{value:.4f}' for value in used)}: "
        f"{sum(value < RECOVERY_THRESHOLD for value in used)} of {len(used)} under "
        f"{RECOVERY_THRESHOLD}.",
        "## Real races, 2012 to 2018",
        f"{len(scores)} settings, on the stages with an earlier stage. The best one reads "
        f"{places} places, with a step of {step} and a half-life of {half_life} days: log loss "
        f"of the winner {scores[best][0]:.4f}, beta {scores[best][1]:.3f}. On the same finishes "
        f"the reference has {reference:.4f} and the floor {floor:.4f}. These figures are in "
        "sample, and the Elo is the best of all these settings: they do not say which of the Elo "
        "and the reference forecasts better.",
        _table(
            [*header, "Log loss", "Beta"],
            [
                [*_cells(setting), f"{scores[setting][0]:.4f}", f"{scores[setting][1]:.3f}"]
                for setting in ranked
            ],
        ),
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    chosen, peloton = choose_on_peloton(
        PELOTON_GRID, partial(lowest_recoveries, seeds=PELOTON_CHOICE_SEEDS)
    )
    verdict = lowest_recoveries(chosen, RECOVERY_SEEDS)
    if chosen != PELOTON_SETTING or min(verdict) < RECOVERY_THRESHOLD:
        raise RuntimeError(f"the synthetic peloton no longer gives what was recorded: {chosen}")

    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    fitting = wanted_finishes(tables, EVALUATED)
    rankings = rankings_of(tables, fitting)
    best, scores = search(
        REAL_AXES, partial(score_on_races, tables, fitting=fitting, rankings=rankings)
    )
    report = render(
        peloton,
        verdict,
        lowest_recoveries(best, RECOVERY_SEEDS),
        best,
        scores,
        *baselines(tables, fitting, rankings),
    )
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written, best setting {best}")
    if best != SETTING:
        raise RuntimeError(f"make eval uses {SETTING}, to be changed in ratings/elo.py")


if __name__ == "__main__":
    main()
