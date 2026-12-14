"""The settings of the Plackett-Luce rating, first on the synthetic peloton.

The grids and the rules are in docs/decisions.md, "The Plackett-Luce rating".
"""

import hashlib
import json
import os
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from functools import partial
from itertools import product
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings import evaluate, forecasts
from cycling_ratings.eval_report import EVALUATED, rankings_of, read_tables, wanted_finishes
from cycling_ratings.forecasts import Tables
from cycling_ratings.ratings import plackett_luce
from cycling_ratings.ratings.elo import SETTING as ELO_SETTING
from cycling_ratings.ratings.elo import TERRAIN_SETTING
from cycling_ratings.ratings.plackett_luce import SETTING, PlackettLuce, Setting
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.synthetic import (
    RECOVERY_SEEDS,
    RECOVERY_THRESHOLD,
    TERRAIN_SD,
    Peloton,
    draw_peloton,
    recovery,
)
from cycling_ratings.tuning import (
    BEST_SHOWN,
    PELOTON_CHOICE_SEEDS,
    ROUNDS,
    baselines,
    loss_and_scale,
    model_ratings,
)
from cycling_ratings.tuning import score_on_races as score_elo_on_races

REPORT_PATH = Path("reports/plackett_luce_settings.md")
CACHE_PATH = Path("data/plackett_luce_scores.jsonl")

PRIORS = (0.25, 0.5, 1, 2, 4, 8, 16, 32, 64)
RHOS = (0, 0.25, 1, 4)
PELOTON_GRID = [Setting(prior, rho=rho) for rho in RHOS for prior in PRIORS]
REAL_AXES = {
    "places": (1, 3, 10, 20, None),
    "prior": (0.25, 1, 4),
    "half_life": (180, 365, 730, 1460, None),
    "rho": (0, 0.25, 1, 4),
}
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


def settings_of(axes: dict) -> list[Setting]:
    return [
        Setting(prior=prior, places=places, half_life=half_life, rho=rho)
        for rho, places, prior, half_life in product(
            axes["rho"], axes["places"], axes["prior"], axes["half_life"]
        )
    ]


def widen(axes: dict, best: Setting) -> dict | None:
    """The lists with one more value wherever the best setting is at an end; None if nowhere.

    Every place, one place, no half-life and a rho of 0 are ends that nothing lies beyond.
    """
    wider = dict(axes)
    if best.prior == min(axes["prior"]):
        wider["prior"] = (best.prior / 4, *axes["prior"])
    elif best.prior == max(axes["prior"]):
        wider["prior"] = (*axes["prior"], best.prior * 4)
    days = [half_life for half_life in axes["half_life"] if half_life]
    if best.half_life == min(days):
        wider["half_life"] = (best.half_life // 2, *axes["half_life"])
    elif best.half_life == max(days):
        wider["half_life"] = (*days, best.half_life * 2, None)
    if best.rho == max(axes["rho"]):
        wider["rho"] = (*axes["rho"], best.rho * 4)
    return None if wider == axes else wider


def search(
    axes: dict, score: Callable[[list[Setting]], list[tuple[float, float]]]
) -> tuple[Setting, dict[Setting, tuple[float, float]]]:
    """The setting with the lowest log loss, and (log loss, beta) of every setting tried."""
    scores: dict[Setting, tuple[float, float]] = {}
    for _ in range(ROUNDS):
        new = [setting for setting in settings_of(axes) if setting not in scores]
        scores.update(zip(new, score(new), strict=True))
        best = min(scores, key=lambda s: (scores[s][0], s.rho, s.prior))
        wider = widen(axes, best)
        if wider is None:
            return best, scores
        axes = wider
    raise RuntimeError(f"the best setting is still at the end of a list: {best}")


# a process that opens one thread per core for its matrices, next to ten others, runs over 20 times
# slower than with one thread
ONE_THREAD = {
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "POLARS_MAX_THREADS": "1",
}


def process_pool(workers: int | None = None, **options) -> ProcessPoolExecutor:
    """Processes that compute on one thread each, one fewer than the cores by default.

    The limits are read when a process starts, so they are set before the pool is made. The
    processes are spawned: a fork, the default on Linux, can hang on the threads Polars holds.
    """
    os.environ.update(ONE_THREAD)
    return ProcessPoolExecutor(
        workers or max(1, (os.cpu_count() or 2) - 1), mp_context=get_context("spawn"), **options
    )


def score_on_races(
    tables: Tables, setting: Setting, fitting: list[str], rankings: dict
) -> tuple[float, float]:
    """Log loss of the winner on the later stages, and the beta that gives it."""
    return loss_and_scale(tables, partial(PlackettLuce, setting), fitting, rankings)


_races: tuple[Tables, list[str], dict] | None = None


def _load(path: Path, last_season: int) -> None:
    global _races
    tables = read_tables(path, last_season)
    fitting = wanted_finishes(tables, range(EVALUATED.start, last_season + 1))
    _races = (tables, fitting, rankings_of(tables, fitting))


def _score(setting: Setting) -> tuple[float, float]:
    assert _races is not None
    return score_on_races(_races[0], setting, *_races[1:])


def _code_fingerprint() -> str:
    """What the score of a setting depends on, so that a cached score is not read after a change."""
    digest = hashlib.sha256()
    for module in (plackett_luce, forecasts, evaluate):
        digest.update(Path(module.__file__).read_bytes())
    return digest.hexdigest()


def remember(cache: Path, last_season: int, setting: Setting, score: tuple[float, float]) -> None:
    line = {
        "code": _code_fingerprint(),
        "season": last_season,
        "setting": [setting.prior, setting.places, setting.half_life, setting.rho],
        "loss": score[0],
        "beta": score[1],
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("a", encoding="utf-8", newline="\n") as lines:
        lines.write(json.dumps(line) + "\n")


def recall(cache: Path, last_season: int) -> dict[Setting, tuple[float, float]]:
    """The scores written by this code on these seasons; other or cut-short lines are skipped."""
    if not cache.exists():
        return {}
    code, found = _code_fingerprint(), {}
    for text in cache.read_text(encoding="utf-8").splitlines():
        try:
            line = json.loads(text)
        except json.JSONDecodeError:
            continue
        if line["code"] == code and line["season"] == last_season:
            found[Setting(*line["setting"])] = (line["loss"], line["beta"])
    return found


def score_in_parallel(
    settings: Sequence[Setting],
    path: Path,
    last_season: int,
    workers: int | None = None,
    cache: Path | None = None,
    log: Callable[[str], None] | None = None,
) -> list[tuple[float, float]]:
    """Each setting is scored alone, so the processes agree with one process.

    With a cache, a setting scored by an earlier run is not scored again, and each score is written
    as soon as it is known.
    """
    log = log or partial(print, flush=True)
    found = recall(cache, last_season) if cache is not None else {}
    todo = [setting for setting in dict.fromkeys(settings) if setting not in found]
    if todo:
        start = time.time()
        with process_pool(workers, initializer=_load, initargs=(path, last_season)) as pool:
            futures = {pool.submit(_score, setting): setting for setting in todo}
            for done, future in enumerate(as_completed(futures), 1):
                setting, score = futures[future], future.result()
                found[setting] = score
                if cache is not None:
                    remember(cache, last_season, setting, score)
                seconds = time.time() - start
                log(f"{done}/{len(todo)} {setting} {score[0]:.4f} after {seconds:.0f} s")
    return [found[setting] for setting in settings]


@dataclass
class Races:
    scores: dict[Setting, tuple[float, float]]
    best: Setting
    used: list[float]
    reference: float
    floor: float
    elos: dict[str, float]


def _cells(setting: Setting) -> list[str]:
    return [
        f"{setting.rho:g}",
        "every" if setting.places is None else str(setting.places),
        f"{setting.prior:g}",
        "none" if setting.half_life is None else str(setting.half_life),
    ]


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def _races_section(races: Races) -> list[str]:
    scores, best = races.scores, races.best
    header = ["Rho", "Places read", "Prior", "Half-life, days", "Log loss", "Beta"]

    def row(setting: Setting) -> list[str]:
        loss, beta = scores[setting]
        return [*_cells(setting), f"{loss:.4f}", f"{beta:.3f}"]

    ranked = sorted(scores, key=lambda s: (scores[s][0], s.rho, s.prior))
    by_rho = {}
    for setting in ranked:
        by_rho.setdefault(setting.rho, setting)
    rho, places, prior, half_life = _cells(best)
    elos = ", ".join(f"{name} {value:.4f}" for name, value in races.elos.items())
    return [
        "## Real races, 2012 to 2018",
        f"{len(scores)} settings, on the stages with an earlier stage. The best one has a rho of "
        f"{rho}, reads {places} places, with a prior of {prior} and a half-life of {half_life} "
        f"days: log loss of the winner {scores[best][0]:.4f}, beta {scores[best][1]:.3f}. On the "
        f"same finishes the reference has {races.reference:.4f} and the floor {races.floor:.4f}; "
        f"the Elos with the settings they use have {elos}. A rho of 0 is the global model. These "
        "figures are in sample, and each line is the best of many settings: they do not say which "
        "model forecasts better.",
        "With that setting the same pelotons give "
        f"{_values(races.used)}: {sum(value < RECOVERY_THRESHOLD for value in races.used)} of "
        f"{len(races.used)} under {RECOVERY_THRESHOLD}. This decides nothing.",
        "## Best setting for each rho",
        _table(header, [row(by_rho[rho]) for rho in sorted(by_rho)]),
        f"## The {BEST_SHOWN} best settings",
        _table(header, [row(setting) for setting in ranked[:BEST_SHOWN]]),
    ]


def _values(values: Sequence[float]) -> str:
    return ", ".join(f"{value:.4f}" for value in values)


def render(
    scores: dict[Setting, list[float]], verdict: list[float], races: Races | None = None
) -> str:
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
    if races is not None:
        parts += _races_section(races)
    return "\n\n".join(parts) + "\n"


def main() -> None:
    with process_pool() as pool:
        found = pool.map(partial(lowest_recoveries, seeds=PELOTON_CHOICE_SEEDS), PELOTON_GRID)
        scores = dict(zip(PELOTON_GRID, found, strict=True))
    chosen = choose(scores)
    verdict = lowest_recoveries(chosen, RECOVERY_SEEDS)
    if min(verdict) < RECOVERY_THRESHOLD:
        REPORT_PATH.write_text(render(scores, verdict), encoding="utf-8", newline="\n")
        raise SystemExit("the synthetic peloton is failed: Plackett-Luce stops before real races")
    if chosen != PELOTON_SETTING:
        raise RuntimeError(f"the synthetic peloton no longer gives what was recorded: {chosen}")

    last_season = EVALUATED.stop - 1
    best, found = search(
        REAL_AXES,
        partial(score_in_parallel, path=TABLES_PATH, last_season=last_season, cache=CACHE_PATH),
    )
    tables = read_tables(TABLES_PATH, last_season)
    fitting = wanted_finishes(tables, EVALUATED)
    rankings = rankings_of(tables, fitting)
    reference, floor = baselines(tables, fitting, rankings)
    elos = {
        "global Elo": score_elo_on_races(tables, ELO_SETTING, fitting, rankings)[0],
        "Elo by terrain": score_elo_on_races(tables, TERRAIN_SETTING, fitting, rankings)[0],
    }
    used = lowest_recoveries(best, RECOVERY_SEEDS)
    races = Races(found, best, used, reference, floor, elos)
    REPORT_PATH.write_text(render(scores, verdict, races), encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written, best setting {best}")
    if best != SETTING:
        raise RuntimeError(f"the search no longer gives what was recorded: {best}")


if __name__ == "__main__":
    main()
