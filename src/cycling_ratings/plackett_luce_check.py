"""The figures of Plackett-Luce on 2012 to 2018, computed again with the setting kept.

Its log loss, its two numbers and the replay of its forecasts, as recorded in docs/decisions.md,
"The setting and numbers of Plackett-Luce are fixed". Nothing is chosen and no report is written.
"""

import re
from functools import partial
from pathlib import Path

import numpy as np

from cycling_ratings.eval_report import (
    EVALUATED,
    MODELS,
    REFERENCE,
    REPLAYED,
    Evaluation,
    check_replay,
    evaluate,
    read_tables,
    wanted_finishes,
)
from cycling_ratings.frozen import PLACKETT_LUCE, check_inputs, check_numbers
from cycling_ratings.ratings.plackett_luce import PlackettLuce
from cycling_ratings.staging.__main__ import TABLES_PATH
from cycling_ratings.tuning_plackett_luce import REPORT_PATH, process_pool

NAME = "plackett_luce"
CHECKED = {REFERENCE: MODELS[REFERENCE], NAME: partial(PlackettLuce, PLACKETT_LUCE)}
# the replay is the long part; each process holds its own copy of the tables
WORKERS = 4


def check_published(evaluation: Evaluation, settings_report: str) -> float:
    """The log loss of the winner, which has to be the one the report of the settings gives."""
    given = re.search(r"log loss of the winner (\d+\.\d{4}), beta", settings_report)
    if given is None:
        raise RuntimeError("the report does not give the log loss of the setting kept")
    losses = evaluation.scores.filter(model=NAME, group="later_stage")["log_loss"]
    if losses.is_empty():
        raise RuntimeError(f"no stage was scored for {NAME}")
    found = float(losses.mean())
    if f"{found:.4f}" != given[1]:
        raise RuntimeError(f"log loss of {NAME}: {found:.4f}, published {given[1]}")
    return found


def _fit(path: Path) -> Evaluation:
    tables = read_tables(path, EVALUATED.stop - 1)
    return evaluate(tables, EVALUATED, EVALUATED, models=CHECKED)


def _replay(path: Path, finish_ids: list[str]) -> None:
    check_replay(read_tables(path, EVALUATED.stop - 1), CHECKED, finish_ids)


def main() -> None:
    check_inputs(TABLES_PATH)
    wanted = wanted_finishes(read_tables(TABLES_PATH, EVALUATED.stop - 1), EVALUATED)
    sample = sorted(np.random.default_rng(0).choice(wanted, REPLAYED, replace=False).tolist())
    with process_pool(WORKERS) as pool:
        fitted = pool.submit(_fit, TABLES_PATH)
        replays = [pool.submit(_replay, TABLES_PATH, sample[i::WORKERS]) for i in range(WORKERS)]
        for replay in replays:
            replay.result()
        evaluation = fitted.result()
    check_numbers(evaluation.numbers, required=tuple(CHECKED))
    log_loss = check_published(evaluation, REPORT_PATH.read_text(encoding="utf-8"))
    beta, multiple = evaluation.numbers[NAME]
    print(f"replay: {len(sample)} finishes, no forecast changed")
    print(f"{NAME}: log loss {log_loss:.4f}, beta {beta:.3f}, top 10 {multiple:.3f}")


if __name__ == "__main__":
    main()
