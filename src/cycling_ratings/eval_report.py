"""`make eval`: scores the reference and the floor on the development seasons."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.evaluate import bootstrap_difference, calibration_slope, fit_scale, score
from cycling_ratings.forecasts import Forecast, Tables, forecasts, replay_differences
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
MODELS = ("reference", "floor")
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
    theta: float
    # one row per model and scored finish
    scores: pl.DataFrame
    # (model, group): probability of the top 10 and outcome of every rider of every field
    top10: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]]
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


def _fit_theta(found: dict[str, Forecast], rankings: dict[str, list]) -> float:
    scores, winners = [], []
    for finish_id, forecast in found.items():
        first = [rider for rider, rank in rankings[finish_id] if rank == 1]
        field = forecast.target.field
        if forecast.target.group == "later_stage" and len(first) == 1 and first[0] in field:
            scores.append(forecast.log_strengths)
            winners.append(field.index(first[0]))
    return fit_scale(scores, winners)


def evaluate(tables: Tables, seasons: range) -> Evaluation:
    wanted = wanted_finishes(tables, seasons)
    rankings = {finish_id: [] for finish_id in wanted}
    for finish_id, rider, rank in tables.results.select(
        "finish_id", "rider_id", "rank"
    ).iter_rows():
        if finish_id in rankings:
            rankings[finish_id].append((rider, rank))

    # with theta at 1 the strengths are the scores that theta multiplies
    unscaled = forecasts(tables, PointsRanking, wanted)
    theta = _fit_theta(unscaled, rankings)
    models = {
        "reference": {
            finish_id: Forecast(found.target, theta * found.log_strengths)
            for finish_id, found in unscaled.items()
        },
        "floor": forecasts(tables, Uniform, wanted),
    }

    rows, top10, left_out = [], {}, Counter()
    for model, found in models.items():
        for finish_id, forecast in found.items():
            target = forecast.target
            result = score(forecast, rankings[finish_id])
            if result.left_out:
                if model == MODELS[0]:
                    left_out[target.group, result.left_out] += 1
                continue
            rows.append(
                {
                    "model": model,
                    "group": target.group,
                    "finish_id": finish_id,
                    "edition_id": target.edition_id,
                    "terrain": target.terrain,
                    "log_loss": result.log_loss,
                    "brier": result.brier,
                    "spearman": result.spearman,
                }
            )
            top10.setdefault((model, target.group), []).append((result.top10, result.outcomes))
    return Evaluation(
        seasons=seasons,
        theta=theta,
        scores=pl.DataFrame(rows, schema=SCORES),
        top10={
            key: tuple(np.concatenate(arrays) for arrays in zip(*pairs, strict=True))
            for key, pairs in top10.items()
        },
        left_out=dict(left_out),
    )


def _reference(tables: Tables, finish_ids: list[str]) -> dict[str, Forecast]:
    return forecasts(tables, PointsRanking, finish_ids)


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def _mean(values: pl.Series, digits: int = 4) -> str:
    mean = values.mean()
    return "-" if mean is None else f"{mean:.{digits}f}"


def _group(evaluation: Evaluation, group: str) -> list[str]:
    scores = evaluation.scores.filter(pl.col("group") == group)
    rows = []
    for model in MODELS:
        own = scores.filter(pl.col("model") == model)
        probabilities, outcomes = evaluation.top10[model, group]
        # a floor in fields of one size has a single probability, and so no slope
        slope = (
            f"{calibration_slope(probabilities, outcomes):.2f}" if np.ptp(probabilities) else "-"
        )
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
    differences = []
    for metric, name in (("log_loss", "log loss"), ("brier", "Brier")):
        values = paired[f"{metric}_floor"] - paired[f"{metric}_reference"]
        mean, low, high = bootstrap_difference(values.to_numpy(), paired["edition_id"].to_list())
        differences.append(f"{name} {mean:+.4f} (95% interval {low:+.4f} to {high:+.4f})")
    return [
        f"## {GROUPS[group]}",
        _table(header, rows),
        f"Floor minus reference: {', '.join(differences)}.",
    ]


def _by_class(evaluation: Evaluation) -> str:
    rows = []
    for group, title in GROUPS.items():
        for terrain in (*CLASSES, None):
            own = evaluation.scores.filter(
                (pl.col("group") == group) & pl.col("terrain").eq_missing(pl.lit(terrain))
            )
            if own.is_empty():
                continue
            reference, floor = (own.filter(pl.col("model") == model) for model in MODELS)
            rows.append(
                [
                    title,
                    terrain or "no class",
                    str(reference.height),
                    _mean(reference["log_loss"]),
                    _mean(floor["log_loss"]),
                    _mean(reference["brier"]),
                    _mean(floor["brier"]),
                    _mean(reference["spearman"], 3),
                ]
            )
    header = [
        "Group",
        "Class",
        "Finishes",
        "Log loss, reference",
        "Log loss, floor",
        "Brier, reference",
        "Brier, floor",
        "Spearman, reference",
    ]
    return _table(header, rows)


def _calibration(evaluation: Evaluation) -> str:
    rows = []
    for group, title in GROUPS.items():
        probabilities, outcomes = evaluation.top10["reference", group]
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
    return _table(["Group", "Probability", "Riders", "Mean probability", "Share observed"], rows)


def render(evaluation: Evaluation, replayed: int) -> str:
    seasons = f"{evaluation.seasons.start} to {evaluation.seasons.stop - 1}"
    counts = []
    for group, title in GROUPS.items():
        scored = evaluation.scores.filter(
            (pl.col("group") == group) & (pl.col("model") == MODELS[0])
        ).height
        outside = evaluation.left_out.get((group, "winner outside the field"), 0)
        twice = evaluation.left_out.get((group, "two winners"), 0)
        counts.append([title, str(scored), str(outside), str(twice)])
    parts = [
        f"# Reference and floor, {seasons}",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "How forecasts are evaluated". Written by '
        "`make eval`.",
        f"The reference is a points ranking over 12 months with theta = {evaluation.theta:.3f}. "
        "Theta was chosen on the stages with an earlier stage of these seasons, so the figures of "
        "the reference are in sample for that one number. Lower is better for the log loss and "
        "the Brier score.",
        "## Finishes",
        _table(["Group", "Scored", "Winner outside the field", "Two winners"], counts),
        *_group(evaluation, "later_stage"),
        *_group(evaluation, "conditional"),
        "## By terrain class",
        _by_class(evaluation),
        "## Calibration of the reference, top 10",
        _calibration(evaluation),
        "## Replay",
        f"{replayed} finishes drawn at random were forecast again from tables cut down to what was "
        "known before their start: the strengths of the reference are the same to the last bit.",
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    tables = read_tables(TABLES_PATH, EVALUATED.stop - 1)
    wanted = wanted_finishes(tables, EVALUATED)
    sample = sorted(np.random.default_rng(0).choice(wanted, REPLAYED, replace=False).tolist())
    different = replay_differences(tables, _reference, sample)
    if different:
        raise RuntimeError(f"forecasts that change on replay: {', '.join(different)}")
    report = render(evaluate(tables, EVALUATED), len(sample))
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
