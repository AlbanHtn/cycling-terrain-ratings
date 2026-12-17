from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.eval_report import SCORES, Evaluation
from cycling_ratings.plackett_luce_check import PUBLISHED_LOG_LOSS, check_published

ROOT = Path(__file__).resolve().parents[1]


def evaluation_of(*rows):
    """(model, group, log loss) rows as an evaluation."""
    scores = [
        {
            "model": model,
            "group": group,
            "finish_id": str(number),
            "edition_id": "e",
            "terrain": None,
            "log_loss": log_loss,
            "brier": 0.0,
            "spearman": None,
        }
        for number, (model, group, log_loss) in enumerate(rows)
    ]
    return Evaluation(
        seasons=range(2012, 2019),
        fitted_on=range(2012, 2019),
        numbers={},
        scores=pl.DataFrame(scores, schema=SCORES),
        top10={},
        left_out={},
    )


def test_the_published_log_loss_passes():
    evaluation = evaluation_of(
        ("plackett_luce", "later_stage", 3.7),
        ("plackett_luce", "later_stage", 3.7864),
        ("plackett_luce", "conditional", 9.0),
        ("reference", "later_stage", 9.0),
    )

    assert check_published(evaluation) == pytest.approx(3.7432)


def test_another_log_loss_stops_the_check():
    evaluation = evaluation_of(("plackett_luce", "later_stage", 3.7434))

    with pytest.raises(RuntimeError, match="3.7434"):
        check_published(evaluation)


def test_a_check_with_no_stage_of_the_model_stops():
    evaluation = evaluation_of(("reference", "later_stage", 3.7432))

    with pytest.raises(RuntimeError, match="no stage"):
        check_published(evaluation)


def test_the_log_loss_kept_is_the_one_of_the_settings_report():
    """The check holds it itself: the search of the setting writes that report again."""
    report = (ROOT / "reports/plackett_luce_settings.md").read_text(encoding="utf-8")

    assert f"log loss of the winner {PUBLISHED_LOG_LOSS}, beta" in report
