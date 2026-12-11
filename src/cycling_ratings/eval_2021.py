"""The report of the test season. The rules are in docs/decisions.md, "How the test season is
read"; the run that reads the season is `scripts/evaluate_test.py`."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import polars as pl

from cycling_ratings.eval_2019 import (
    ALL,
    CONFIRMED,
    MODELS_2019,
    NO_EMPTY,
    PLACKETT_LUCE,
    Difference,
    difference,
    signed,
    with_empty_place,
)
from cycling_ratings.eval_report import (
    Evaluation,
    calibration_table,
    class_table,
    evaluate,
    finish_counts,
    group_section,
    markdown_table,
    numbers_text,
    wanted_finishes,
)
from cycling_ratings.evaluate import calibration_slope, calibration_slope_interval
from cycling_ratings.forecasts import Model, Tables
from cycling_ratings.ingest.wikitext import stage_number
from cycling_ratings.test_season import RETAINED_COMMIT, StoppedRunError

SLOPE_BOUNDS = (0.8, 1.2)
LISTED = "stage list"


@dataclass(frozen=True)
class SeasonMeasures:
    judged: Evaluation
    confirmed: set[str]
    # the stages with an earlier stage and no empty place among the first ten
    no_empty: set[str]
    tiers: dict[str, str]


@dataclass(frozen=True)
class Coverage:
    # the competition that ended last, and when
    last: tuple[str, date]
    undated: list[str]


def _stages(tables: Tables, season: int) -> pl.DataFrame:
    races = tables.races.filter(pl.col("year") == season).select("edition_id", "competition")
    return tables.finishes.join(races, on="edition_id").with_columns(
        stage=pl.col("stage_label").map_elements(stage_number, return_dtype=pl.String)
    )


def check_classes(tables: Tables, season: int, announced: pl.DataFrame) -> int:
    """Stops on a stage classed from its stage list otherwise than the pages announced it
    beforehand. Returns the number of those stages the pages announced no type for."""
    listed = _stages(tables, season).filter(pl.col("terrain_source") == LISTED)
    found = listed.join(
        announced.select("competition", "stage", announced=pl.col("terrain")),
        on=["competition", "stage"],
        how="left",
    )
    different = found.filter(
        pl.col("announced").is_not_null() & (pl.col("announced") != pl.col("terrain"))
    )
    if not different.is_empty():
        named = ", ".join(sorted(different["finish_id"])[:5])
        raise StoppedRunError(
            f"{different.height} stages of {season} are not classed as announced: {named}"
        )
    return found["announced"].null_count()


def confirmed_from_types(tables: Tables, season: int, table: pl.DataFrame) -> set[str]:
    """The classed stages with an earlier stage whose type the revision before the start
    announces, or whose class comes from the results file."""
    stages = _stages(tables, season).filter(
        (pl.col("stage_order") >= 2) & pl.col("terrain").is_not_null()
    )
    same = table.filter(pl.col("outcome") == "same").select("competition", "stage")
    by_page = stages.filter(pl.col("terrain_source") == LISTED).join(
        same, on=["competition", "stage"], how="semi"
    )
    from_file = stages.filter(pl.col("terrain_source") != LISTED)
    return set(by_page["finish_id"]) | set(from_file["finish_id"])


def coverage(tables: Tables, season: int) -> Coverage:
    races = tables.races.filter(pl.col("year") == season)
    dated = races.filter(pl.col("end_date").is_not_null()).sort("end_date", "competition")
    last = dated.row(-1, named=True)
    undated = races.filter(pl.col("start_date").is_null())["competition"].sort().to_list()
    return Coverage((last["competition"], last["end_date"]), undated)


def measure_test(
    tables: Tables,
    season: int,
    numbers: dict[str, tuple[float, float]],
    confirmed: set[str],
    models: dict[str, Callable[[], Model]] = MODELS_2019,
) -> SeasonMeasures:
    judged = range(season, season + 1)
    scored = evaluate(tables, judged, models=models, numbers=numbers)
    return SeasonMeasures(
        judged=scored,
        confirmed=confirmed,
        no_empty=set(wanted_finishes(tables, judged)) - with_empty_place(tables),
        tiers=dict(tables.races.select("edition_id", "tier").iter_rows()),
    )


def top10_models(evaluation: Evaluation) -> list[str]:
    return list(dict.fromkeys(name for name, _ in evaluation.top10))


def _outside(found: Difference) -> bool:
    return not found.low <= 0 <= found.high


def c3_verdict(winner: Difference, brier: Difference) -> str:
    named = (("the log loss of the winner", winner), ("the Brier score of the top 10", brier))
    above = [name for name, found in named if found.mean >= 0]
    if above:
        return f"C3 is not met: Plackett-Luce is not below the reference on {' and '.join(above)}."
    unsure = [name for name, found in named if not _outside(found)]
    if unsure:
        holds = "intervals of {} and {} hold" if len(unsure) == 2 else "interval of {} holds"
        return (
            "C3 is not distinguishable: Plackett-Luce is below the reference on both, but the "
            f"{holds.format(*unsure)} 0."
        )
    return (
        "C3 is met: Plackett-Luce is below the reference on the log loss of the winner and on the "
        "Brier score of the top 10, and both intervals exclude 0."
    )


def c4_verdict(slope: float, interval: tuple[float, float] | None) -> str:
    low, high = SLOPE_BOUNDS
    given = f"{slope:.2f}" + (
        "" if interval is None else f" (95% interval {interval[0]:.2f} to {interval[1]:.2f})"
    )
    met = "met" if low <= slope <= high else "not met"
    return (
        f"C4 is {met}: the calibration slope of the top 10 of Plackett-Luce is {given}, "
        f"against bounds of {low} and {high}."
    )


def _slope(evaluation: Evaluation) -> tuple[float, tuple[float, float] | None]:
    probabilities, outcomes, editions, _ = evaluation.top10[PLACKETT_LUCE, "later_stage"]
    return (
        calibration_slope(probabilities, outcomes),
        calibration_slope_interval(probabilities, outcomes, editions),
    )


def _row(label: str, scores: pl.DataFrame, model: str, against: str) -> list[str]:
    found = difference(scores, model, against)
    return [
        label,
        str(found.finishes),
        f"{model} minus {against}",
        signed(found),
        signed(difference(scores, model, against, "brier")),
    ]


def _tiers(measures: SeasonMeasures) -> str:
    scores = measures.judged.scores
    rows = []
    for tier in ("first", "second"):
        editions = [edition for edition, own in measures.tiers.items() if own == tier]
        own = scores.filter(
            (pl.col("group") == "later_stage") & pl.col("edition_id").is_in(editions)
        )
        if own.is_empty():
            continue
        rows.append(
            [
                tier,
                str(own.filter(pl.col("model") == PLACKETT_LUCE).height),
                signed(difference(own, PLACKETT_LUCE, "reference")),
                signed(difference(own, PLACKETT_LUCE, "elo_terrain")),
            ]
        )
    return markdown_table(
        ["Tier", "Stages", "Against reference", "Against elo_terrain"],
        rows,
    )


def render_test(
    measures: SeasonMeasures,
    found: Coverage,
    replayed: int,
    renamed: int,
    not_announced: int,
    head: str,
) -> str:
    judged = measures.judged
    season = judged.seasons.start
    scores = judged.scores
    stages = {
        ALL: scores,
        CONFIRMED: scores.filter(pl.col("finish_id").is_in(list(measures.confirmed))),
        NO_EMPTY: scores.filter(pl.col("finish_id").is_in(list(measures.no_empty))),
    }
    winner = difference(scores, PLACKETT_LUCE, "reference")
    brier = difference(scores, PLACKETT_LUCE, "reference", "brier")
    slope, interval = _slope(judged)
    slope_text = f"{slope:.2f}" + (
        " (no interval)" if interval is None else f" ({interval[0]:.2f} to {interval[1]:.2f})"
    )
    criteria = markdown_table(
        ["Criterion", "What is read", "Stages", "Figure (95% interval)", "Rule"],
        [
            [
                "C3",
                f"{PLACKETT_LUCE} minus reference, log loss of the winner",
                str(winner.finishes),
                signed(winner),
                "below 0, interval excluding 0",
            ],
            [
                "C3",
                f"{PLACKETT_LUCE} minus reference, Brier score of the top 10",
                str(brier.finishes),
                signed(brier),
                "below 0, interval excluding 0",
            ],
            [
                "C4",
                f"calibration slope of the top 10 of {PLACKETT_LUCE}",
                str(winner.finishes),
                slope_text,
                f"between {SLOPE_BOUNDS[0]} and {SLOPE_BOUNDS[1]}",
            ],
        ],
    )
    beside = markdown_table(
        ["Stages read", "Number", "Comparison", "Log loss", "Brier"],
        [
            _row(ALL, stages[ALL], "elo_terrain", "elo"),
            _row(ALL, stages[ALL], PLACKETT_LUCE, "elo_terrain"),
            _row(CONFIRMED, stages[CONFIRMED], PLACKETT_LUCE, "reference"),
            _row(CONFIRMED, stages[CONFIRMED], PLACKETT_LUCE, "elo_terrain"),
            _row(CONFIRMED, stages[CONFIRMED], "elo_terrain", "elo"),
            _row(NO_EMPTY, stages[NO_EMPTY], PLACKETT_LUCE, "reference"),
            _row(NO_EMPTY, stages[NO_EMPTY], PLACKETT_LUCE, "elo_terrain"),
        ],
    )
    competition, ended = found.last
    calibrations = []
    for name in top10_models(judged):
        calibrations += [f"### Calibration of the top 10, {name}", calibration_table(judged, name)]
    parts = [
        f"# The test season, {season}",
        "Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). "
        'The rules are in `docs/decisions.md`, "How forecasts are evaluated" and "How the test '
        f'season is read". The retained model was fixed at commit `{RETAINED_COMMIT}`; this '
        f"report was written once, by `scripts/evaluate_test.py`, from commit `{head}`.",
        numbers_text(judged)
        + " The setting and numbers are those fixed in `frozen.py`. Nothing is chosen on the "
        "season scored here. Lower is better for the log loss and the Brier score; a "
        "difference below 0 favours the first model named. The intervals are at 95% and "
        "resample whole editions.",
        "## Coverage",
        "\n".join(
            [
                f"- The last edition of the season in the file is {competition}, which ended on "
                f"{ended.isoformat()}.",
                "- Editions left out for want of a date: "
                + (", ".join(found.undated) if found.undated else "none")
                + ".",
                f"- {renamed} riders of the earlier seasons were renamed, one for one, when the "
                "season was added; nothing else in the earlier tables changed.",
                f"- {not_announced} stages classed from their stage list have no type announced on "
                "their page beforehand; no stage is classed otherwise than announced.",
            ]
        ),
        "## Criteria",
        "On the stages with an earlier stage.",
        criteria,
        c3_verdict(winner, brier),
        c4_verdict(slope, interval),
        "## Ablation and lines beside",
        "These decide nothing: the gain of the ratings by terrain, Plackett-Luce against the Elo "
        "by terrain, and the criteria on the stages with a confirmed type alone and on those "
        "without an empty place among the first ten.",
        beside,
        "## Finishes",
        finish_counts(judged),
        *group_section(judged, "later_stage"),
        *group_section(judged, "conditional"),
        "## Tiers",
        _tiers(measures),
        "## By terrain class",
        class_table(judged),
        "## Calibration of the top 10",
        *calibrations,
        "## Replay",
        f"{replayed} finishes of the season drawn at random were forecast again from tables cut "
        "down to what was known before their start: the strengths of every model are the same to "
        "the last bit.",
    ]
    return "\n\n".join(parts) + "\n"
