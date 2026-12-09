"""`make ratings`: chooses the settings of the global Elo and of the Elo by terrain.

The grids and the rules are in docs/decisions.md, "The grids of the global Elo" and "The grids of
the Elo by terrain".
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
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Elo, Setting
from cycling_ratings.ratings.points import PointsRanking
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    TERRAIN_SD,
    Peloton,
    draw_peloton,
    recovery,
)
from cycling_ratings.terrain import CLASSES

REPORT_PATH = Path("reports/elo_settings.md")
TERRAIN_REPORT_PATH = Path("reports/elo_terrain_settings.md")

# every product of the v0 and m first written down: 0.25 to 256
PELOTON_GRID = [Setting(2.0**power) for power in range(-2, 9)]
PELOTON_CHOICE_SEEDS = range(100, 105)
# chosen on those seeds by `make ratings`
PELOTON_SETTING = Setting(step=0.5)
RHOS = (0, 0.25, 1, 4)
TERRAIN_GRID = [Setting(setting.step, rho=rho) for rho in RHOS for setting in PELOTON_GRID]
# chosen on the same seeds by `make ratings`
TERRAIN_PELOTON_SETTING = Setting(step=0.5, rho=4)
# the lists of the settings tried on real races
REAL_AXES = {
    "places": (3, 10, 20, None),
    "step": (0.5, 2, 8, 32, 128),
    "half_life": (180, 365, 730, None),
}
# those the search of the global Elo ended on, and rho
TERRAIN_AXES = {
    "places": (1, 3, 10, 20, None),
    "step": (0.5, 2, 8, 32, 128),
    "half_life": (180, 365, 730, 1460, None),
    "rho": RHOS,
}
ROUNDS = 10
BEST_SHOWN = 20
# the date only matters to the decay, which the peloton leaves off
PELOTON_DAY = date(2000, 1, 1)


def elo_ratings(peloton: Peloton, setting: Setting) -> pl.DataFrame:
    return model_ratings(peloton, Elo(setting))


def model_ratings(peloton: Peloton, model: Model) -> pl.DataFrame:
    """The ratings on each class after all the finishes of a peloton."""
    rankings = {
        finish_id: tuple(zip(riders, ranks, strict=True))
        for finish_id, riders, ranks in peloton.results.group_by("finish_id")
        .agg("rider_id", "rank")
        .iter_rows()
    }
    for finish_id, terrain in peloton.finishes.iter_rows():
        model.update(
            Finish(finish_id, PELOTON_DAY, "first", "one_day", terrain, rankings[finish_id])
        )
    riders = peloton.strengths["rider_id"].to_list()
    return pl.DataFrame(
        {"rider_id": riders}
        | {terrain: model.log_strengths(riders, terrain, PELOTON_DAY) for terrain in CLASSES}
    )


def lowest_recoveries(
    setting: Setting, seeds: Sequence[int], terrain_sd: float = 0.0
) -> list[float]:
    """For each peloton, the lowest Spearman correlation over the classes."""
    found = []
    for seed in seeds:
        peloton = draw_peloton(np.random.default_rng(seed), terrain_sd=terrain_sd)
        found.append(min(recovery(peloton, elo_ratings(peloton, setting)).values()))
    return found


def choose_on_peloton(
    grid: Sequence[Setting], score: Callable[[Setting], list[float]]
) -> tuple[Setting, dict[Setting, list[float]]]:
    scores = {setting: score(setting) for setting in grid}
    return max(grid, key=lambda setting: min(scores[setting])), scores


def settings_of(axes: dict) -> list[Setting]:
    return [
        Setting(step=step, places=places, half_life=half_life, rho=rho)
        for rho, places, step, half_life in product(
            axes.get("rho", (0,)), axes["places"], axes["step"], axes["half_life"]
        )
    ]


def widen(axes: dict, best: Setting) -> dict | None:
    """The lists with one more value wherever the best setting is at an end; None if nowhere.

    Every place, one place, no half-life and a rho of 0 are ends that nothing lies beyond.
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
    if "rho" in axes and best.rho == max(axes["rho"]):
        wider["rho"] = (*axes["rho"], best.rho * 4)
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
        best = min(scores, key=lambda setting: (scores[setting][0], setting.rho))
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


def render_terrain(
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
    header = ["Rho", "Places read", "Step", "Half-life, days", "Log loss", "Beta"]

    def row(setting: Setting) -> list[str]:
        loss, beta = scores[setting]
        return [f"{setting.rho:g}", *_cells(setting), f"{loss:.4f}", f"{beta:.3f}"]

    ranked = sorted(scores, key=lambda setting: (scores[setting][0], setting.rho))
    by_rho = {}
    for setting in ranked:
        by_rho.setdefault(setting.rho, setting)
    places, step, half_life = _cells(best)
    parts = [
        "# Settings of the Elo by terrain",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "The Elo by terrain" and "The grids of the Elo by '
        'terrain". Written by `make ratings`.',
        "## Synthetic peloton",
        f"{len(peloton)} settings on pelotons with deviations by class, seeds "
        f"{PELOTON_CHOICE_SEEDS.start} to {PELOTON_CHOICE_SEEDS.stop - 1}: their lowest Spearman "
        f"correlation goes from {min(lowest):.4f} to {max(lowest):.4f}. Chosen: step = "
        f"{chosen.step:g}, rho = {chosen.rho:g}.",
        f"With it, on seeds {RECOVERY_SEEDS.start} to {RECOVERY_SEEDS.stop - 1}, the lowest "
        f"correlation of each peloton is {', '.join(f'{value:.4f}' for value in verdict)} "
        f"({RECOVERY_THRESHOLD} asked).",
        "That check hands the model the whole finishing order, and so does not cover the setting "
        "chosen on real races below. With that setting the same pelotons give "
        f"{', '.join(f'{value:.4f}' for value in used)}: "
        f"{sum(value < RECOVERY_THRESHOLD for value in used)} of {len(used)} under "
        f"{RECOVERY_THRESHOLD}.",
        "## Real races, 2012 to 2018",
        f"{len(scores)} settings, on the stages with an earlier stage. The best one has a rho of "
        f"{best.rho:g}, reads {places} places, with a step of {step} and a half-life of "
        f"{half_life} days: log loss of the winner {scores[best][0]:.4f}, beta "
        f"{scores[best][1]:.3f}. On the same finishes the reference has {reference:.4f} and the "
        f"floor {floor:.4f}. A rho of 0 is the global Elo. These figures are in sample, and each "
        "line is the best of many settings: they do not say which model forecasts better.",
        "## Best setting for each rho",
        _table(header, [row(by_rho[rho]) for rho in sorted(by_rho)]),
        f"## The {BEST_SHOWN} best settings",
        _table(header, [row(setting) for setting in ranked[:BEST_SHOWN]]),
    ]
    return "\n\n".join(parts) + "\n"


def _checked_on_peloton(
    grid: Sequence[Setting], recorded: Setting, terrain_sd: float
) -> tuple[dict[Setting, list[float]], list[float]]:
    """Stops before real races if the synthetic peloton is failed."""
    score = partial(lowest_recoveries, seeds=PELOTON_CHOICE_SEEDS, terrain_sd=terrain_sd)
    chosen, peloton = choose_on_peloton(grid, score)
    verdict = lowest_recoveries(chosen, RECOVERY_SEEDS, terrain_sd)
    if chosen != recorded or min(verdict) < RECOVERY_THRESHOLD:
        raise RuntimeError(f"the synthetic peloton no longer gives what was recorded: {chosen}")
    return peloton, verdict


def main() -> None:
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    fitting = wanted_finishes(tables, EVALUATED)
    rankings = rankings_of(tables, fitting)
    score = partial(score_on_races, tables, fitting=fitting, rankings=rankings)
    others = baselines(tables, fitting, rankings)

    for path, report_of, grid, recorded, terrain_sd, axes, used_setting in (
        (REPORT_PATH, render, PELOTON_GRID, PELOTON_SETTING, 0.0, REAL_AXES, SETTING),
        (
            TERRAIN_REPORT_PATH,
            render_terrain,
            TERRAIN_GRID,
            TERRAIN_PELOTON_SETTING,
            TERRAIN_SD,
            TERRAIN_AXES,
            TERRAIN_SETTING,
        ),
    ):
        peloton, verdict = _checked_on_peloton(grid, recorded, terrain_sd)
        best, scores = search(axes, score)
        used = lowest_recoveries(best, RECOVERY_SEEDS, terrain_sd)
        report = report_of(peloton, verdict, used, best, scores, *others)
        path.write_text(report, encoding="utf-8", newline="\n")
        print(f"{path.as_posix()} written, best setting {best}")
        if best != used_setting:
            raise RuntimeError(f"make eval uses {used_setting}, to be changed in ratings/elo.py")


if __name__ == "__main__":
    main()
