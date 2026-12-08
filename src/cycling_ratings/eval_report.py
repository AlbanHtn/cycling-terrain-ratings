"""`make eval`: scores the models on the development seasons."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.evaluate import (
    bootstrap_difference,
    calibration_slope,
    calibration_slope_interval,
    fit_scale,
    fit_top10_scale,
    fitting_sample,
    score,
)
from cycling_ratings.forecasts import Forecast, Model, Tables, forecasts, replay_differences
from cycling_ratings.frozen import check_inputs, check_numbers
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Elo
from cycling_ratings.ratings.points import PointsRanking, Uniform
from cycling_ratings.splits import SPLIT_SEASONS, load_seasons
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.terrain import CLASSES

REPORT_PATH = Path("reports/eval_dev.md")
FIRST_SEASON = SPLIT_SEASONS["warmup"].start
EVALUATED = SPLIT_SEASONS["dev"]
REPLAYED = 50

GROUPS = {
    "later_stage": "Stages with an earlier stage",
    "conditional": "One-day races and first stages",
}
REFERENCE, FLOOR = "reference", "floor"
# every model that is scored; the reference first and the floor last
MODELS: dict[str, Callable[[], Model]] = {
    REFERENCE: PointsRanking,
    "elo": partial(Elo, SETTING),
    "elo_terrain": partial(Elo, TERRAIN_SETTING),
    FLOOR: Uniform,
}
BINS = (0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0)
SCORES = {
    "model": pl.String,
    "group": pl.String,
    "finish_id": pl.String,
    "edition_id": pl.String,
    "terrain": pl.String,
    "log_loss": pl.Float64,
    "brier": pl.Float64,
    "spearman": pl.Float64,
}


@dataclass(frozen=True)
class Evaluation:
    seasons: range
    # the seasons the numbers of the models are chosen on
    fitted_on: range
    # model: theta and the theta of the top 10 for the reference, beta and its multiple for others
    numbers: dict[str, tuple[float, float]]
    # one row per model and scored finish
    scores: pl.DataFrame
    # (model, group): probability of the top 10, outcome, edition and finish of every rider of
    # every field
    top10: dict[tuple[str, str], tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]
    # (group, reason): finishes
    left_out: dict[tuple[str, str], int]


def read_tables(path: Path, last_season: int) -> Tables:
    """The staging tables up to a season; later ones are not loaded."""
    seasons = range(FIRST_SEASON, last_season + 1)
    races = load_seasons(pl.scan_parquet(path / "races.parquet"), seasons).collect()
    finishes = pl.read_parquet(path / "finishes.parquet").join(races, on="edition_id", how="semi")
    results = pl.read_parquet(path / "results.parquet").join(finishes, on="finish_id", how="semi")
    return Tables(races, finishes, results)


def wanted_finishes(tables: Tables, seasons: range) -> list[str]:
    races = tables.races.filter(
        pl.col("year").is_in(list(seasons)) & pl.col("start_date").is_not_null()
    )
    return sorted(tables.finishes.join(races, on="edition_id", how="semi")["finish_id"])


def rankings_of(tables: Tables, finish_ids: list[str]) -> dict[str, list[tuple[str, int]]]:
    rankings = {finish_id: [] for finish_id in finish_ids}
    for finish_id, rider, rank in tables.results.select(
        "finish_id", "rider_id", "rank"
    ).iter_rows():
        if finish_id in rankings:
            rankings[finish_id].append((rider, rank))
    return rankings


def _fit(name: str, found: list[Forecast], rankings: dict) -> tuple[float, float, float]:
    """The factor of the strengths for the winner, the one for the top 10, and the second number.

    The second number of the reference is a theta of its own; that of a model multiplies beta.
    """
    scores, winners, outcomes, finish_ids = fitting_sample(found, rankings)
    scale = fit_scale(scores, winners)
    unit = 1.0 if name == REFERENCE else scale
    second = fit_top10_scale([unit * values for values in scores], outcomes, finish_ids)
    return scale, unit * second, second


def evaluate(
    tables: Tables,
    seasons: range,
    fitted_on: range = EVALUATED,
    models: dict[str, Callable[[], Model]] = MODELS,
    numbers: dict[str, tuple[float, float]] | None = None,
) -> Evaluation:
    """The numbers are fitted on `fitted_on` unless they are given."""
    wanted = wanted_finishes(tables, seasons)
    fitting = [] if numbers else wanted_finishes(tables, fitted_on)
    rankings = rankings_of(tables, [*wanted, *fitting])

    given, numbers = numbers, {}
    rows, top10, left_out = [], {}, Counter()
    for name, new_model in models.items():
        # unscaled: the strengths that theta or beta multiply
        unscaled = forecasts(tables, new_model, rankings)
        scale = top10_scale = 1.0
        if name != FLOOR:
            if given:
                scale, second = given[name]
                top10_scale = second if name == REFERENCE else scale * second
            else:
                scale, top10_scale, second = _fit(
                    name, [unscaled[finish] for finish in fitting], rankings
                )
            numbers[name] = (scale, second)
        for finish_id in wanted:
            if finish_id not in unscaled:
                continue
            found = unscaled[finish_id]
            target = found.target
            result = score(
                Forecast(target, scale * found.log_strengths),
                rankings[finish_id],
                top10_scale * found.log_strengths,
            )
            if result.left_out:
                if name == REFERENCE:
                    left_out[target.group, result.left_out] += 1
                continue
            rows.append(
                {
                    "model": name,
                    "group": target.group,
                    "finish_id": finish_id,
                    "edition_id": target.edition_id,
                    "terrain": target.terrain,
                    "log_loss": result.log_loss,
                    "brier": result.brier,
                    "spearman": result.spearman,
                }
            )
            editions = np.full(len(target.field), target.edition_id)
            finishes = np.full(len(target.field), finish_id)
            top10.setdefault((name, target.group), []).append(
                (result.top10, result.outcomes, editions, finishes)
            )
    return Evaluation(
        seasons=seasons,
        fitted_on=fitted_on,
        numbers=numbers,
        scores=pl.DataFrame(rows, schema=SCORES),
        top10={
            key: tuple(np.concatenate(arrays) for arrays in zip(*found, strict=True))
            for key, found in top10.items()
        },
        left_out=dict(left_out),
    )


def check_replay(
    tables: Tables, models: dict[str, Callable[[], Model]], finish_ids: list[str]
) -> None:
    """Stops when a model forecasts differently once everything unknown at the time is removed."""
    for name, new_model in models.items():

        def run(tables, wanted, new_model=new_model):
            return forecasts(tables, new_model, wanted)

        different = replay_differences(tables, run, finish_ids)
        if different:
            raise RuntimeError(f"forecasts of {name} that change on replay: {', '.join(different)}")


def markdown_table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def _mean(values: pl.Series, digits: int = 4) -> str:
    mean = values.mean()
    return "-" if mean is None else f"{mean:.{digits}f}"


def _names(evaluation: Evaluation) -> list[str]:
    """The models scored, in the order they were given: the reference first."""
    return evaluation.scores["model"].unique(maintain_order=True).to_list()


def group_section(evaluation: Evaluation, group: str) -> list[str]:
    scores = evaluation.scores.filter(pl.col("group") == group)
    rows = []
    for model in _names(evaluation):
        own = scores.filter(pl.col("model") == model)
        probabilities, outcomes, editions, _ = evaluation.top10[model, group]
        # a floor in fields of one size has a single probability, and so no slope
        slope = (
            f"{calibration_slope(probabilities, outcomes):.2f}" if np.ptp(probabilities) else "-"
        )
        # the floor says nothing about a rider: its slope is given without an interval
        if model != FLOOR:
            interval = calibration_slope_interval(probabilities, outcomes, editions)
            if interval is None:
                slope += " (no interval)"
            else:
                slope += f" ({interval[0]:.2f} to {interval[1]:.2f})"
        rows.append(
            [
                model,
                str(own.height),
                _mean(own["log_loss"]),
                _mean(own["brier"]),
                _mean(own["spearman"], 3),
                str(own["spearman"].null_count()),
                slope,
                f"{probabilities.mean():.4f}",
                f"{outcomes.mean():.4f}",
            ]
        )
    header = [
        "Model",
        "Finishes",
        "Log loss of the winner",
        "Brier, top 10",
        "Spearman, top 20",
        "Without Spearman",
        "Calibration slope",
        "Mean probability",
        "Share observed",
    ]
    paired = scores.pivot(
        on="model", index=["finish_id", "edition_id"], values=["log_loss", "brier"]
    )
    names = _names(evaluation)
    pairs = [(model, REFERENCE) for model in names[1:]]
    # the pair of criterion C2
    if {"elo", "elo_terrain"} <= set(names):
        pairs.append(("elo_terrain", "elo"))
    comparisons = []
    for model, against in pairs:
        differences = []
        for metric, name in (("log_loss", "log loss"), ("brier", "Brier")):
            values = paired[f"{metric}_{model}"] - paired[f"{metric}_{against}"]
            mean, low, high = bootstrap_difference(
                values.to_numpy(), paired["edition_id"].to_list()
            )
            differences.append(f"{name} {mean:+.4f} (95% interval {low:+.4f} to {high:+.4f})")
        comparisons.append(f"- {model} minus {against}: {', '.join(differences)}.")
    return [f"## {GROUPS[group]}", markdown_table(header, rows), "\n".join(comparisons)]


def class_table(evaluation: Evaluation) -> str:
    names = _names(evaluation)
    fitted = [name for name in names if name != FLOOR]
    rows = []
    for group, title in GROUPS.items():
        for terrain in (*CLASSES, None):
            own = evaluation.scores.filter(
                (pl.col("group") == group) & pl.col("terrain").eq_missing(pl.lit(terrain))
            )
            if own.is_empty():
                continue
            by_model = {name: own.filter(pl.col("model") == name) for name in names}
            rows.append(
                [
                    title,
                    terrain or "no class",
                    str(by_model[REFERENCE].height),
                    *(_mean(by_model[name]["log_loss"]) for name in names),
                    *(_mean(by_model[name]["brier"]) for name in names),
                    *(_mean(by_model[name]["spearman"], 3) for name in fitted),
                ]
            )
    header = [
        "Group",
        "Class",
        "Finishes",
        *(f"Log loss, {name}" for name in names),
        *(f"Brier, {name}" for name in names),
        *(f"Spearman, {name}" for name in fitted),
    ]
    return markdown_table(header, rows)


def calibration_table(evaluation: Evaluation, model: str) -> str:
    rows = []
    for group, title in GROUPS.items():
        probabilities, outcomes, *_ = evaluation.top10[model, group]
        bins = np.digitize(probabilities, BINS[1:-1])
        for index in range(len(BINS) - 1):
            inside = bins == index
            if inside.any():
                rows.append(
                    [
                        title,
                        f"{BINS[index]:.2f} to {BINS[index + 1]:.2f}",
                        str(inside.sum()),
                        f"{probabilities[inside].mean():.3f}",
                        f"{outcomes[inside].mean():.3f}",
                    ]
                )
    return markdown_table(
        ["Group", "Probability", "Riders", "Mean probability", "Share observed"], rows
    )


def numbers_text(evaluation: Evaluation) -> str:
    fitted_on = evaluation.fitted_on
    theta, theta_top10 = evaluation.numbers[REFERENCE]
    chosen = [
        f"The reference is a points ranking over 12 months. Its theta is {theta:.3f} for the "
        f"winner and {theta_top10:.3f} for the top 10."
    ]
    for name, (beta, multiple) in evaluation.numbers.items():
        if name != REFERENCE:
            chosen.append(
                f"The beta of {name} is {beta:.3f}, and for the top 10 it is multiplied by "
                f"{multiple:.3f}."
            )
    chosen.append(
        "All these numbers are chosen on the stages with an earlier stage of "
        f"{fitted_on.start} to {fitted_on.stop - 1}."
    )
    if set(evaluation.seasons) <= set(fitted_on):
        chosen.append("The figures of the fitted models are therefore in sample for them.")
    if "elo" in evaluation.numbers:
        chosen.append(
            "The setting of each Elo is also the best of those of `reports/elo_settings.md` or "
            "`reports/elo_terrain_settings.md` on those seasons, which the reference has no match "
            "for."
        )
    return " ".join(chosen)


def finish_counts(evaluation: Evaluation) -> str:
    counts = []
    for group, title in GROUPS.items():
        scored = evaluation.scores.filter(
            (pl.col("group") == group) & (pl.col("model") == REFERENCE)
        ).height
        outside = evaluation.left_out.get((group, "winner outside the field"), 0)
        twice = evaluation.left_out.get((group, "two winners"), 0)
        counts.append([title, str(scored), str(outside), str(twice)])
    return markdown_table(["Group", "Scored", "Winner outside the field", "Two winners"], counts)


def render(evaluation: Evaluation, replayed: int) -> str:
    seasons = f"{evaluation.seasons.start} to {evaluation.seasons.stop - 1}"
    calibrations = []
    for name in evaluation.numbers:
        calibrations += [
            f"## Calibration of the top 10, {name}",
            calibration_table(evaluation, name),
        ]
    parts = [
        f"# Forecasts of {seasons}",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "How forecasts are evaluated". Written by '
        "`make eval`.",
        numbers_text(evaluation) + " Lower is better for the log loss and the Brier score.",
        "## Finishes",
        finish_counts(evaluation),
        *group_section(evaluation, "later_stage"),
        *group_section(evaluation, "conditional"),
        "## By terrain class",
        class_table(evaluation),
        *calibrations,
        "## Replay",
        f"{replayed} finishes drawn at random were forecast again from tables cut down to what was "
        "known before their start: the strengths of every model are the same to the last bit.",
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    check_inputs(TABLES_PATH)
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    wanted = wanted_finishes(tables, EVALUATED)
    sample = sorted(np.random.default_rng(0).choice(wanted, REPLAYED, replace=False).tolist())
    check_replay(tables, MODELS, sample)
    evaluation = evaluate(tables, EVALUATED)
    check_numbers(evaluation.numbers)
    report = render(evaluation, len(sample))
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
