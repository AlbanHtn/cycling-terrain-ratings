"""The report of the test season. The rules are in docs/decisions.md, "How the test season is
read"; the run that reads the season is `scripts/evaluate_test.py`.

`python -m cycling_ratings.eval_2021` rehearses the whole run on 2019 in place of the test season,
and checks its figures against reports/eval_2019.md. It writes nothing in reports/."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from cycling_ratings.eval_2019 import (
    ALL,
    CONFIRMED,
    JUDGED,
    MODELS_2019,
    NO_EMPTY,
    PLACKETT_LUCE,
    Difference,
    confirmed_stages,
    difference,
    evaluation_without,
    signed,
    with_empty_place,
)
from cycling_ratings.eval_2019 import REPORT_PATH as REPORT_2019_PATH
from cycling_ratings.eval_report import (
    GROUPS,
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
    read_tables,
    wanted_finishes,
)
from cycling_ratings.evaluate import calibration_slope, calibration_slope_interval
from cycling_ratings.forecasts import Model, Tables
from cycling_ratings.ingest.editions import edition_titles, history_editions, read_titles
from cycling_ratings.ingest.pages_2021 import (
    CONFIRMED_2021_PATH,
    EDITIONS,
    EDITIONS_2021_PATH,
    TYPES,
    TYPES_2021_PATH,
)
from cycling_ratings.ingest.revision_check import CONFIRMED_PATH
from cycling_ratings.ingest.uci import RAW_PATH
from cycling_ratings.ingest.wikitext import announced_types, stage_number
from cycling_ratings.splits import TEST_SEASON, load_seasons
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.test_season import (
    RETAINED_COMMIT,
    Gate,
    Steps,
    StoppedRunError,
    cached_pages,
    default_steps,
    head_commit,
    prepare,
)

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


@dataclass(frozen=True)
class ClassCheck:
    # stages classed from their stage list, and those of them the pages announced a type for
    listed: int
    matched: int
    not_announced: int
    # stages announced, of an edition of the season, that are not classed from a stage list
    unclassed: int

    def note(self) -> str:
        return (
            f"{self.listed} stages are classed from their stage list; {self.matched} of them have "
            "the class fixed before the run in `terrain/stage_types_announced_2021.csv`, from the "
            f"pages as they are today, and {self.not_announced} have no type there. No stage is "
            f"classed otherwise. {self.unclassed} types of that table are not those of a stage "
            "classed from its stage list."
        )


@dataclass(frozen=True)
class Confirmation:
    finishes: set[str]
    note: str


@dataclass(frozen=True)
class Expected:
    """What the run of a season is checked against, fixed before the season is read."""

    editions: pl.DataFrame
    announced: pl.DataFrame
    confirmed_of: Callable[[Tables], Confirmation]


def check_dates(tables: Tables, season: int, expected: pl.DataFrame) -> None:
    """Stops when the editions of the season are not those, with the dates, fixed beforehand."""
    columns = ["competition", "start_date", "end_date", "date_source"]
    built = tables.races.filter(pl.col("year") == season).select(columns).sort(columns)
    fixed = expected.select(columns).sort(columns)
    if not built.equals(fixed):
        different = built.join(fixed, on=columns, how="anti", nulls_equal=True)
        named = ", ".join(sorted(different["competition"])[:5])
        raise StoppedRunError(f"the editions or dates of {season} are not those fixed: {named}")


def check_classes(tables: Tables, season: int, announced: pl.DataFrame) -> ClassCheck:
    """Stops on a stage classed from its stage list otherwise than the pages announced it, and
    when no stage at all can be matched to the types announced."""
    stages = _stages(tables, season)
    listed = stages.filter(pl.col("terrain_source") == LISTED)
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
    matched = found["announced"].is_not_null().sum()
    if not announced.is_empty() and matched == 0:
        raise StoppedRunError(f"no stage of {season} matches a type announced")
    within = announced.join(stages.select("competition").unique(), on="competition", how="semi")
    unclassed = within.join(listed, on=["competition", "stage"], how="anti").height
    return ClassCheck(listed.height, int(matched), found.height - int(matched), unclassed)


def confirmed_from_types(tables: Tables, season: int, table: pl.DataFrame) -> Confirmation:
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
    finishes = set(by_page["finish_id"]) | set(from_file["finish_id"])
    if not finishes:
        raise StoppedRunError(f"no stage of {season} has a confirmed type")
    outcomes = dict(table["outcome"].value_counts().iter_rows())
    found = _stages(tables, season).join(same, on=["competition", "stage"], how="semi")
    note = (
        f"Of the {table.height} types announced, the last revision before the start of the edition "
        f"announces the same for {outcomes.get('same', 0)}, another for "
        f"{outcomes.get('changed', 0)}; {outcomes.get('no type', 0)} have no type in it and "
        f"{outcomes.get('no revision', 0)} no revision before the start. "
        f"{found.height} of the {same.height} types confirmed are found among the stages of the "
        f"season, {by_page.height} of them stages with an earlier stage."
    )
    return Confirmation(finishes, note)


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
    checks: list[str],
    head: str,
    reruns: Sequence[str] = (),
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
                f"- The last edition of the season in the file is {competition}, which ends on "
                f"{ended.isoformat()} by its page; the file has no date of its own for a finish.",
                "- Editions left out for want of a date: "
                + (", ".join(found.undated) if found.undated else "none")
                + ".",
                *(f"- {check}" for check in checks),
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
    if reruns:
        parts += ["## Runs", "\n".join(f"- {rerun}" for rerun in reruns)]
    return "\n\n".join(parts) + "\n"


@dataclass(frozen=True)
class Run:
    report: str
    measures: SeasonMeasures


def run_season(
    load_test: Gate,
    season: int,
    steps: Steps,
    expected: Expected,
    models: dict[str, Callable[[], Model]] = MODELS_2019,
    reruns: Sequence[str] = (),
) -> Run:
    """The checks of `prepare`, then those that need the season, and only then the scores."""
    prepared = prepare(load_test, steps)
    tables = prepared.tables
    check_dates(tables, season, expected.editions)
    classes = check_classes(tables, season, expected.announced)
    confirmation = expected.confirmed_of(tables)
    wanted = wanted_finishes(tables, range(season, season + 1))
    sample = sorted(np.random.default_rng(0).choice(wanted, REPLAYED, replace=False).tolist())
    check_replay(tables, models, sample)
    measures = measure_test(tables, season, prepared.numbers, confirmation.finishes, models)
    checks = [
        f"{len(prepared.renamed)} riders of the earlier seasons were renamed, one for one, when "
        "the season was added; nothing else in the earlier tables changed.",
        "The editions of the season and their dates are those fixed before the run in "
        "`terrain/editions_2021.csv`.",
        classes.note(),
        confirmation.note,
    ]
    report = render_test(
        measures, coverage(tables, season), len(sample), checks, head_commit(), reruns
    )
    return Run(report, measures)


def run_test_season(load_test: Gate, reruns: Sequence[str] = ()) -> Run:
    confirmed = pl.read_csv(CONFIRMED_2021_PATH, schema_overrides={"stage": pl.String})
    expected = Expected(
        pl.read_csv(EDITIONS_2021_PATH, schema=EDITIONS),
        pl.read_csv(TYPES_2021_PATH, schema=TYPES),
        lambda tables: confirmed_from_types(tables, TEST_SEASON, confirmed),
    )
    return run_season(load_test, TEST_SEASON, default_steps(), expected, reruns=reruns)


def announced_from_pages(season: int) -> pl.DataFrame:
    """For a past season, what `stage_types_announced_2021.csv` holds for the test season."""
    by_edition = edition_titles(
        history_editions(RAW_PATH, range(season, season + 1)), read_titles()
    )
    pages = cached_pages(sorted({t for names in by_edition.values() for t in names}), season)
    rows = []
    for (_, competition), titles in sorted(by_edition.items()):
        typed = next(
            (found for t in titles if pages.get(t) and (found := announced_types(pages[t].text))),
            {},
        )
        rows += [
            {"competition": competition, "stage": stage, "terrain": terrain}
            for stage, terrain in typed.items()
        ]
    return pl.DataFrame(
        rows, schema={"competition": pl.String, "stage": pl.String, "terrain": pl.String}
    )


def rehearse() -> None:
    """The run on 2019: its figures must be those of reports/eval_2019.md, to the last digit."""
    season = JUDGED.start
    written = read_tables(TABLES_PATH, season).races.filter(pl.col("year") == season)
    confirmed = pl.read_csv(CONFIRMED_PATH)

    def confirmed_of(tables: Tables) -> Confirmation:
        finishes = confirmed_stages(CONFIRMED_PATH, tables, JUDGED)
        outcomes = dict(confirmed["outcome"].value_counts().iter_rows())
        return Confirmation(finishes, f"Confirmed types, by outcome: {outcomes}.")

    found = run_season(
        lambda frame: load_seasons(frame, [season]),
        season,
        default_steps(season, Path("data/rehearsal_2019_never_written.md")),
        Expected(written, announced_from_pages(season), confirmed_of),
    )
    Path("data/rehearsal_2019.md").write_text(found.report, encoding="utf-8", newline="\n")
    judged = found.measures.judged
    earlier = evaluation_without(judged, PLACKETT_LUCE)
    parts = group_section(earlier, "later_stage") + group_section(earlier, "conditional")
    scores = judged.scores
    confirmed = scores.filter(pl.col("finish_id").is_in(list(found.measures.confirmed)))
    no_empty = scores.filter(pl.col("finish_id").is_in(list(found.measures.no_empty)))
    for stages, against in (
        (scores, "elo_terrain"),
        (confirmed, "elo_terrain"),
        (no_empty, "elo_terrain"),
        (scores, "reference"),
        (scores, "elo"),
    ):
        parts.append(signed(difference(stages, PLACKETT_LUCE, against)))
    parts.append(signed(difference(scores, PLACKETT_LUCE, "elo_terrain", "brier")))
    slope, interval = _slope(judged)
    parts.append(f"{slope:.2f} ({interval[0]:.2f} to {interval[1]:.2f})")
    for group in GROUPS:
        own = scores.filter((pl.col("group") == group) & (pl.col("model") == PLACKETT_LUCE))
        parts.append(f"{own['log_loss'].mean():.4f} | {own['brier'].mean():.4f}")
    written = REPORT_2019_PATH.read_text(encoding="utf-8")
    missing = [part for part in parts if part not in written]
    print(f"figures of the 2019 report found again: {len(parts) - len(missing)} of {len(parts)}")
    for part in missing:
        print(part)


if __name__ == "__main__":
    rehearse()
