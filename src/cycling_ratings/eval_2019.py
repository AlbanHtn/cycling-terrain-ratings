"""`make eval`, second part: reads the criteria on 2019, every choice being fixed.

The rules are in docs/decisions.md, "What is fixed before 2019 is computed", "What is added
before 2019 is computed" and "When Plackett-Luce is kept".
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.eval_report import (
    EVALUATED,
    FLOOR,
    GROUPS,
    MODELS,
    REPLAYED,
    Evaluation,
    calibration_table,
    check_replay,
    class_table,
    evaluate,
    finish_counts,
    group_section,
    markdown_table,
    numbers_text,
    rankings_of,
    read_tables,
    wanted_finishes,
)
from cycling_ratings.evaluate import (
    bootstrap_difference,
    calibration_slope,
    calibration_slope_interval,
    fit_scale,
    fitting_sample,
    winner_probabilities,
)
from cycling_ratings.forecasts import Finish, Model, Tables, forecasts
from cycling_ratings.frozen import PLACKETT_LUCE as PLACKETT_LUCE_SETTING
from cycling_ratings.frozen import check_inputs, check_numbers
from cycling_ratings.ingest.revision_check import CONFIRMED_PATH
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Elo, Setting
from cycling_ratings.ratings.plackett_luce import PlackettLuce
from cycling_ratings.splits import SPLIT_SEASONS
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.terrain import CLASSES
from cycling_ratings.terrain_checks import dealt_again, relabelled

REPORT_PATH = Path("reports/eval_2019.md")
JUDGED = SPLIT_SEASONS["tune"]
SEEDS = range(3)
TOP = 10
SLOPE_MODELS = ("reference", "elo", "elo_terrain")
PLACKETT_LUCE = "plackett_luce"
# the models of the report written before Plackett-Luce, with Plackett-Luce before the floor
MODELS_2019: dict[str, Callable[[], Model]] = {
    **{name: model for name, model in MODELS.items() if name != FLOOR},
    PLACKETT_LUCE: partial(PlackettLuce, PLACKETT_LUCE_SETTING),
    FLOOR: MODELS[FLOOR],
}
SECTION = "\n## Plackett-Luce\n"

ALL = "all finishes"
NO_EMPTY = "no empty place in the first ten"
NO_GAP = "no unlisted stage, none after a gap"
NO_RESTORED = "no restored row"
NOT_LEARNT = "unlisted stages not learnt"
CONFIRMED = "confirmed types alone"
GLOBAL = "one rating for all classes"
BUILT = "classes as built"


@dataclass(frozen=True)
class Difference:
    """Of the log loss or the Brier score between two models, over stages."""

    finishes: int
    mean: float
    low: float
    high: float


@dataclass(frozen=True)
class Verdict:
    retained: str
    back_to_scoping: bool
    text: str


@dataclass(frozen=True)
class Measures:
    judged: Evaluation
    # season label: sensitivity: the finishes scored under it
    sensitivities: dict[str, dict[str, Evaluation]]
    confirmed: set[str]
    # variant of the classes: log loss of the winner of each stage
    variants: dict[str, dict[str, float]]
    # season label: its finishes
    periods: dict[str, set[str]]
    # edition: tier
    tiers: dict[str, str]
    edition_of: dict[str, str]


def _label(seasons: range) -> str:
    if len(seasons) == 1:
        return str(seasons.start)
    return f"{seasons.start} to {seasons.stop - 1}"


def difference(
    scores: pl.DataFrame, model: str, against: str, metric: str = "log_loss"
) -> Difference:
    later = scores.filter(pl.col("group") == "later_stage")
    paired = later.filter(pl.col("model") == model).join(
        later.filter(pl.col("model") == against).select("finish_id", other=metric),
        on="finish_id",
        maintain_order="left",
    )
    mean, low, high = bootstrap_difference(
        (paired[metric] - paired["other"]).to_numpy(), paired["edition_id"].to_list()
    )
    return Difference(paired.height, mean, low, high)


def reading(found: Difference) -> str:
    text = "below 0" if found.mean < 0 else "not below 0"
    if found.low <= 0 <= found.high:
        text += ", not distinguishable from 0"
    return text


def _unsure(found: Difference) -> str:
    if found.low <= 0 <= found.high:
        return " by a difference not distinguishable from 0"
    return ""


def verdict(c1: Difference, c2: Difference, confirmed: Difference) -> Verdict:
    """What the written rules make of C1, C2 and C2 on the confirmed types."""
    if c2.mean < 0:
        retained = "elo_terrain"
        sentences = [
            f"C2 is met{_unsure(c2)}: the Elo by terrain beats the global Elo and is retained."
        ]
    else:
        retained = "elo"
        sentences = [
            f"C2 is not met{_unsure(c2)}: the global Elo is retained and the ratings by terrain "
            "are dropped."
        ]
    if c1.mean < 0:
        sentences.append(f"C1 is met{_unsure(c1)}: the Elo by terrain beats the reference.")
    else:
        sentences.append(
            f"C1 is not met{_unsure(c1)}: the Elo by terrain does not beat the reference."
        )
    back = bool(np.sign(c2.mean) != np.sign(confirmed.mean))
    if back:
        sentences.append(
            "On the stages with a confirmed type alone the difference of C2 does not have the same "
            "sign: the question goes back to scoping."
        )
    else:
        sentences.append(
            "On the stages with a confirmed type alone the difference of C2 has the same sign."
        )
    return Verdict(retained, back, " ".join(sentences))


def with_empty_place(tables: Tables) -> set[str]:
    """The finishes where a rank from 1 to 10 is held by no row."""
    held = tables.results.group_by("finish_id").agg(
        held=pl.col("rank").filter(pl.col("rank") <= TOP).n_unique()
    )
    return set(held.filter(pl.col("held") < TOP)["finish_id"])


def follows_a_gap_or_unlisted(tables: Tables) -> set[str]:
    previous = pl.col("listed_index").shift(1).over("edition_id", order_by="stage_order")
    gap = (pl.col("listed_index") - previous) > 1
    found = tables.finishes.filter((pl.col("stage_check") == "unlisted") | gap.fill_null(False))
    return set(found["finish_id"])


def without_restored(tables: Tables) -> Tables:
    return Tables(tables.races, tables.finishes, tables.results.filter(~pl.col("restored")))


class _Skipping:
    """A model that does not learn from some finishes."""

    def __init__(self, model: Model, skipped: set[str]):
        self.model, self.skipped = model, skipped

    def copy(self) -> "_Skipping":
        return _Skipping(self.model.copy(), self.skipped)

    def update(self, finish: Finish) -> None:
        if finish.finish_id not in self.skipped:
            self.model.update(finish)

    def log_strengths(self, field, terrain, start) -> np.ndarray:
        return self.model.log_strengths(field, terrain, start)


def skipping(
    models: dict[str, Callable[[], Model]], skipped: set[str]
) -> dict[str, Callable[[], Model]]:
    return {
        name: lambda new_model=new_model: _Skipping(new_model(), skipped)
        for name, new_model in models.items()
    }


def only(evaluation: Evaluation, finish_ids: set[str]) -> Evaluation:
    """The scores of some finishes. The counts of the finishes left out are dropped."""
    wanted = list(finish_ids)
    top10 = {}
    for key, arrays in evaluation.top10.items():
        inside = np.isin(arrays[3], wanted)
        top10[key] = tuple(array[inside] for array in arrays)
    return replace(
        evaluation,
        scores=evaluation.scores.filter(pl.col("finish_id").is_in(wanted)),
        top10=top10,
        left_out={},
    )


def evaluation_without(evaluation: Evaluation, model: str) -> Evaluation:
    return replace(
        evaluation,
        numbers={name: found for name, found in evaluation.numbers.items() if name != model},
        scores=evaluation.scores.filter(pl.col("model") != model),
        top10={key: found for key, found in evaluation.top10.items() if key[0] != model},
    )


def without_model(measures: Measures, model: str) -> Measures:
    """The measures as they would be had the model not been scored."""
    return replace(
        measures,
        judged=evaluation_without(measures.judged, model),
        sensitivities={
            label: {name: evaluation_without(found, model) for name, found in by_name.items()}
            for label, by_name in measures.sensitivities.items()
        },
    )


def check_unchanged(written: str, kept: str) -> None:
    """Stops when the lines written before Plackett-Luce come out different."""
    if written.partition(SECTION)[0] != kept:
        raise RuntimeError("the lines of the models already in the report changed")


def confirmed_stages(path: Path, tables: Tables, seasons: range) -> set[str]:
    """The stages whose type the table confirms, once it is checked to give the same classes."""
    editions = tables.races.filter(
        pl.col("year").is_in(list(seasons)) & pl.col("start_date").is_not_null()
    )
    stages = tables.finishes.join(editions, on="edition_id", how="semi").filter(
        (pl.col("stage_order") >= 2) & pl.col("terrain").is_not_null()
    )
    found = pl.read_csv(path)
    expected = dict(stages.select("finish_id", "terrain").iter_rows())
    given = dict(found.select("finish_id", "terrain").iter_rows())
    different = sorted(
        finish for finish in expected.keys() | given if expected.get(finish) != given.get(finish)
    )
    if different:
        raise ValueError(
            f"{path} does not give the classed stages of the season: {', '.join(different[:5])}"
        )
    return set(found.filter(pl.col("confirmed"))["finish_id"])


def variant_losses(
    tables: Tables,
    setting: Setting,
    fitted_on: Sequence[str],
    wanted: Sequence[str],
    rankings: dict,
) -> dict[str, float]:
    """The log loss of the winner of each wanted stage, with a beta fitted on other finishes."""
    found = forecasts(tables, partial(Elo, setting), [*fitted_on, *wanted])
    beta = fit_scale(*fitting_sample([found[f] for f in fitted_on], rankings)[:2])
    scores, winners, _, finish_ids = fitting_sample([found[f] for f in wanted], rankings)
    return {
        finish_id: float(-np.log(winner_probabilities(beta * values)[winner]))
        for finish_id, values, winner in zip(finish_ids, scores, winners, strict=True)
    }


def class_variants(finishes: pl.DataFrame) -> dict[str, pl.DataFrame]:
    kept = ("itt", "mountain")
    variants = {
        BUILT: finishes,
        "flat and hilly merged": relabelled(finishes, {"hilly": "flat"}),
        "time trials and mountain alone": relabelled(
            finishes, {terrain: None for terrain in CLASSES if terrain not in kept}
        ),
    }
    editions = finishes["edition_id"].to_list()
    for seed in SEEDS:
        variants[f"dealt again within each edition, seed {seed}"] = dealt_again(
            finishes, editions, seed
        )
    return variants


def measure(
    tables: Tables,
    judged: range,
    confirmed: set[str],
    models: dict[str, Callable[[], Model]] = MODELS,
    check: Callable[[dict], None] = check_numbers,
) -> Measures:
    scored = evaluate(tables, judged, models=models)
    check(scored.numbers)

    wanted = {
        _label(judged): wanted_finishes(tables, judged),
        _label(EVALUATED): wanted_finishes(tables, EVALUATED),
    }
    periods = {label: set(finishes) for label, finishes in wanted.items()}
    development = evaluate(tables, EVALUATED, models=models, numbers=scored.numbers)
    base = {_label(judged): scored, _label(EVALUATED): development}

    seasons = range(EVALUATED.start, judged.stop)
    unlisted = set(tables.finishes.filter(pl.col("stage_check") == "unlisted")["finish_id"])
    histories = {
        NO_RESTORED: evaluate(
            without_restored(tables), seasons, models=models, numbers=scored.numbers
        ),
        NOT_LEARNT: evaluate(
            tables, seasons, models=skipping(models, unlisted), numbers=scored.numbers
        ),
    }
    empty, gaps = with_empty_place(tables), follows_a_gap_or_unlisted(tables)
    sensitivities = {}
    for label, finishes in periods.items():
        sensitivities[label] = {
            ALL: base[label],
            NO_EMPTY: only(base[label], finishes - empty),
            NO_GAP: only(base[label], finishes - gaps),
            **{name: only(found, finishes) for name, found in histories.items()},
        }

    every = [finish for finishes in wanted.values() for finish in finishes]
    fitted_on = wanted[_label(EVALUATED)]
    rankings = rankings_of(tables, every)
    variants = {GLOBAL: variant_losses(tables, SETTING, fitted_on, every, rankings)}
    for name, finishes in class_variants(tables.finishes).items():
        classed = Tables(tables.races, finishes, tables.results)
        variants[name] = variant_losses(classed, TERRAIN_SETTING, fitted_on, every, rankings)

    return Measures(
        judged=scored,
        sensitivities=sensitivities,
        confirmed=confirmed,
        variants=variants,
        periods=periods,
        tiers=dict(tables.races.select("edition_id", "tier").iter_rows()),
        edition_of=dict(tables.finishes.select("finish_id", "edition_id").iter_rows()),
    )


def _signed(found: Difference, digits: int = 4) -> str:
    return (
        f"{found.mean:+.{digits}f} ({found.low:+.{digits}f} to {found.high:+.{digits}f})"
        if found.finishes
        else "-"
    )


def _criteria(measures: Measures) -> tuple[list[str], Verdict]:
    own = measures.sensitivities[_label(measures.judged.seasons)]
    scores = own[ALL].scores
    stages = {
        ALL: scores,
        CONFIRMED: scores.filter(pl.col("finish_id").is_in(list(measures.confirmed))),
        NO_EMPTY: own[NO_EMPTY].scores,
    }
    read = {}
    rows = []
    for criterion, against, name in (
        ("C1", "reference", ALL),
        ("C2", "elo", ALL),
        ("C2", "elo", CONFIRMED),
        ("C1", "reference", NO_EMPTY),
        ("C2", "elo", NO_EMPTY),
    ):
        found = difference(stages[name], "elo_terrain", against)
        read[criterion, name] = found
        rows.append(
            [
                criterion,
                name,
                str(found.finishes),
                f"elo_terrain minus {against}",
                f"{found.mean:+.4f}",
                f"{found.low:+.4f} to {found.high:+.4f}",
                reading(found),
            ]
        )
    header = [
        "Criterion",
        "Stages read",
        "Number",
        "Comparison",
        "Difference of log loss",
        "95% interval",
        "Reading",
    ]
    slopes = []
    for model in SLOPE_MODELS:
        for name in (ALL, NO_EMPTY):
            probabilities, outcomes, editions, _ = own[name].top10[model, "later_stage"]
            interval = calibration_slope_interval(probabilities, outcomes, editions)
            slopes.append(
                [
                    model,
                    name,
                    f"{calibration_slope(probabilities, outcomes):.2f}",
                    "none" if interval is None else f"{interval[0]:.2f} to {interval[1]:.2f}",
                ]
            )
    found = verdict(read["C1", ALL], read["C2", ALL], read["C2", CONFIRMED])
    parts = [
        "## Criteria",
        "On the stages with an earlier stage. The stages with all their finishes decide; the other "
        "lines are given beside them. A difference below 0 favours the Elo by terrain. The "
        "intervals resample whole editions.",
        markdown_table(header, rows),
        "## Calibration slope of the top 10",
        "C4 asks the retained model for a slope from 0.8 to 1.2 and is decided on the test season. "
        "These figures decide nothing.",
        markdown_table(["Model", "Stages read", "Slope", "95% interval"], slopes),
        "## Verdict",
        found.text,
    ]
    return parts, found


def _sensitivity_tables(measures: Measures) -> list[str]:
    scores_rows, difference_rows = [], []
    names = measures.judged.scores["model"].unique(maintain_order=True).to_list()
    for name in (ALL, NO_EMPTY, NO_GAP, NO_RESTORED, NOT_LEARNT):
        for label, found in measures.sensitivities.items():
            evaluation = found[name]
            later = evaluation.scores.filter(pl.col("group") == "later_stage")
            by_model = {model: later.filter(pl.col("model") == model) for model in names}
            probabilities, outcomes, *_ = evaluation.top10["elo_terrain", "later_stage"]
            scores_rows.append(
                [
                    name,
                    label,
                    str(by_model["reference"].height),
                    *(f"{by_model[model]['log_loss'].mean():.4f}" for model in names),
                    *(f"{by_model[model]['brier'].mean():.4f}" for model in names),
                    f"{calibration_slope(probabilities, outcomes):.2f}",
                ]
            )
            difference_rows.append(
                [
                    name,
                    label,
                    *(
                        _signed(difference(evaluation.scores, "elo_terrain", against, metric))
                        for metric in ("log_loss", "brier")
                        for against in ("reference", "elo")
                    ),
                ]
            )
    return [
        "### Finishes and history",
        markdown_table(
            [
                "Sensitivity",
                "Seasons",
                "Stages",
                *(f"Log loss, {model}" for model in names),
                *(f"Brier, {model}" for model in names),
                "Slope, elo_terrain",
            ],
            scores_rows,
        ),
        markdown_table(
            [
                "Sensitivity",
                "Seasons",
                "Log loss against reference (C1)",
                "Log loss against elo (C2)",
                "Brier against reference",
                "Brier against elo",
            ],
            difference_rows,
        ),
    ]


def _variant_table(measures: Measures) -> list[str]:
    rows = []
    for name, losses in measures.variants.items():
        for label, finishes in measures.periods.items():
            stages = [stage for stage in losses if stage in finishes]
            values = np.array([losses[stage] for stage in stages])
            against = "-"
            if name != GLOBAL:
                global_values = np.array([measures.variants[GLOBAL][stage] for stage in stages])
                mean, low, high = bootstrap_difference(
                    values - global_values, [measures.edition_of[stage] for stage in stages]
                )
                against = _signed(Difference(len(stages), mean, low, high))
            rows.append([name, label, str(len(stages)), f"{values.mean():.4f}", against])
    return [
        "### Classes",
        "The setting of the Elo by terrain, with a beta of its own for each line, chosen on "
        f"{_label(EVALUATED)}. The first line is the global Elo.",
        markdown_table(
            ["Classes", "Seasons", "Stages", "Log loss of the winner", "Against one rating"], rows
        ),
    ]


def _tier_table(measures: Measures) -> list[str]:
    rows = []
    for tier in ("first", "second"):
        editions = [edition for edition, own in measures.tiers.items() if own == tier]
        for label, found in measures.sensitivities.items():
            scores = found[ALL].scores.filter(
                (pl.col("group") == "later_stage") & pl.col("edition_id").is_in(editions)
            )
            if scores.is_empty():
                continue
            means = [
                scores.filter(pl.col("model") == model)["log_loss"].mean() for model in SLOPE_MODELS
            ]
            rows.append(
                [
                    tier,
                    label,
                    str(scores.filter(pl.col("model") == "reference").height),
                    *(f"{mean:.4f}" for mean in means),
                    _signed(difference(scores, "elo_terrain", "reference")),
                    _signed(difference(scores, "elo_terrain", "elo")),
                ]
            )
    return [
        "### Tiers",
        markdown_table(
            [
                "Tier",
                "Seasons",
                "Stages",
                *(f"Log loss, {model}" for model in SLOPE_MODELS),
                "Against reference (C1)",
                "Against elo (C2)",
            ],
            rows,
        ),
    ]


def render(measures: Measures, replayed: int) -> str:
    judged = measures.judged
    criteria, _ = _criteria(measures)
    calibrations = []
    for name in judged.numbers:
        calibrations += [
            f"## Calibration of the top 10, {name}",
            calibration_table(judged, name),
        ]
    parts = [
        f"# Forecasts of {_label(judged.seasons)}",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "How forecasts are evaluated", "What is fixed '
        'before 2019 is computed" and "What is added before 2019 is computed". Written by '
        "`make eval`.",
        numbers_text(judged) + " Nothing is chosen on the season scored here. Lower is better for "
        "the log loss and the Brier score.",
        *criteria,
        "## Finishes",
        finish_counts(judged),
        *group_section(judged, "later_stage"),
        *group_section(judged, "conditional"),
        "## By terrain class",
        class_table(judged),
        *calibrations,
        "## Sensitivity",
        "On the stages with an earlier stage, with the same settings and numbers. These figures "
        f"decide nothing; those of {_label(EVALUATED)} are in sample.",
        *_sensitivity_tables(measures),
        *_variant_table(measures),
        *_tier_table(measures),
        "## Replay",
        f"{replayed} finishes of the season drawn at random were forecast again from tables cut "
        "down to what was known before their start: the strengths of every model are the same to "
        "the last bit.",
    ]
    return "\n\n".join(parts) + "\n"


def plackett_luce_verdict(found: Difference, confirmed: Difference) -> Verdict:
    """What "When Plackett-Luce is kept" makes of its difference with the Elo by terrain."""
    if found.mean < 0:
        retained = PLACKETT_LUCE
        sentences = [
            f"Plackett-Luce beats the Elo by terrain{_unsure(found)}: it is retained as the third "
            "level, and the Elo by terrain stays as the ablation."
        ]
    else:
        retained = "elo_terrain"
        sentences = [
            f"Plackett-Luce does not beat the Elo by terrain{_unsure(found)}: the Elo by terrain "
            "stays the retained model."
        ]
    back = bool(np.sign(found.mean) != np.sign(confirmed.mean))
    if back:
        sentences.append(
            "On the stages with a confirmed type alone the difference does not have the same sign: "
            "the question goes back to scoping."
        )
    else:
        sentences.append(
            "On the stages with a confirmed type alone the difference has the same sign."
        )
    return Verdict(retained, back, " ".join(sentences))


def plackett_luce_section(measures: Measures) -> tuple[list[str], Verdict]:
    judged = measures.judged
    own = measures.sensitivities[_label(judged.seasons)]
    scores = own[ALL].scores
    stages = {
        ALL: scores,
        CONFIRMED: scores.filter(pl.col("finish_id").is_in(list(measures.confirmed))),
        NO_EMPTY: own[NO_EMPTY].scores,
    }
    read = {}
    rows = []
    for name, against in (
        (ALL, "elo_terrain"),
        (CONFIRMED, "elo_terrain"),
        (NO_EMPTY, "elo_terrain"),
        (ALL, "reference"),
        (ALL, "elo"),
    ):
        found = difference(stages[name], PLACKETT_LUCE, against)
        brier = difference(stages[name], PLACKETT_LUCE, against, "brier")
        read[name, against] = found
        rows.append(
            [
                name,
                str(found.finishes),
                f"{PLACKETT_LUCE} minus {against}",
                _signed(found),
                reading(found),
                _signed(brier),
            ]
        )
    found = plackett_luce_verdict(read[ALL, "elo_terrain"], read[CONFIRMED, "elo_terrain"])

    groups = []
    for group, title in GROUPS.items():
        group_scores = scores.filter(pl.col("group") == group)
        mine = group_scores.filter(pl.col("model") == PLACKETT_LUCE)
        probabilities, outcomes, editions, _ = judged.top10[PLACKETT_LUCE, group]
        interval = calibration_slope_interval(probabilities, outcomes, editions)
        paired = group_scores.with_columns(group=pl.lit("later_stage"))
        groups.append(
            [
                title,
                str(mine.height),
                f"{mine['log_loss'].mean():.4f}",
                f"{mine['brier'].mean():.4f}",
                f"{mine['spearman'].mean():.3f}",
                f"{calibration_slope(probabilities, outcomes):.2f}"
                + ("" if interval is None else f" ({interval[0]:.2f} to {interval[1]:.2f})"),
                _signed(difference(paired, PLACKETT_LUCE, "elo_terrain")),
            ]
        )

    tiers = []
    for tier in ("first", "second"):
        editions = [edition for edition, own_tier in measures.tiers.items() if own_tier == tier]
        tier_scores = scores.filter(
            (pl.col("group") == "later_stage") & pl.col("edition_id").is_in(editions)
        )
        if tier_scores.is_empty():
            continue
        tiers.append(
            [
                tier,
                str(tier_scores.filter(pl.col("model") == PLACKETT_LUCE).height),
                *(
                    f"{tier_scores.filter(pl.col('model') == model)['log_loss'].mean():.4f}"
                    for model in ("elo_terrain", PLACKETT_LUCE)
                ),
                _signed(difference(tier_scores, PLACKETT_LUCE, "elo_terrain")),
            ]
        )

    beta, multiple = judged.numbers[PLACKETT_LUCE]
    setting = PLACKETT_LUCE_SETTING
    parts = [
        "## Plackett-Luce",
        'Added once, by the rule of "When Plackett-Luce is kept" in `docs/decisions.md`. Its '
        f"setting has a prior of {setting.prior:g}, reads {setting.places} places, with a "
        f"half-life of {setting.half_life:g} days and a `rho` of {setting.rho:g}. Its beta is "
        f"{beta:.3f}, and for the top 10 it is multiplied by {multiple:.3f}. The setting and "
        f"both numbers are chosen on the stages with an earlier stage of {_label(EVALUATED)}. "
        "The lines above are those written before it, unchanged.",
        "### Comparisons",
        "On the stages with an earlier stage. The first line decides; the others are given beside "
        "it. A difference below 0 favours Plackett-Luce. The intervals resample whole editions.",
        markdown_table(
            [
                "Stages read",
                "Number",
                "Comparison",
                "Difference of log loss (95% interval)",
                "Reading",
                "Difference of Brier (95% interval)",
            ],
            rows,
        ),
        "### Groups",
        markdown_table(
            [
                "Group",
                "Finishes",
                "Log loss of the winner",
                "Brier, top 10",
                "Spearman, top 20",
                "Calibration slope",
                "Log loss against elo_terrain",
            ],
            groups,
        ),
        "### Tiers",
        markdown_table(
            [
                "Tier",
                "Stages",
                "Log loss, elo_terrain",
                f"Log loss, {PLACKETT_LUCE}",
                "Against elo_terrain",
            ],
            tiers,
        ),
        f"### Calibration of the top 10, {PLACKETT_LUCE}",
        calibration_table(judged, PLACKETT_LUCE),
        "### Verdict",
        found.text,
    ]
    return parts, found


def render_all(measures: Measures, replayed: int) -> str:
    """The report written before Plackett-Luce, then its section."""
    parts, _ = plackett_luce_section(measures)
    kept = render(without_model(measures, PLACKETT_LUCE), replayed)
    return kept + "\n" + "\n\n".join(parts) + "\n"


def main() -> None:
    check_inputs(TABLES_PATH)
    tables = read_tables(TABLES_PATH, JUDGED.stop - 1)
    confirmed = confirmed_stages(CONFIRMED_PATH, tables, JUDGED)
    wanted = wanted_finishes(tables, JUDGED)
    sample = sorted(np.random.default_rng(0).choice(wanted, REPLAYED, replace=False).tolist())
    written = REPORT_PATH.read_text(encoding="utf-8")
    check_replay(tables, MODELS_2019, sample)
    measures = measure(tables, JUDGED, confirmed, MODELS_2019)
    check_unchanged(written, render(without_model(measures, PLACKETT_LUCE), len(sample)))
    report = render_all(measures, len(sample))
    REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
