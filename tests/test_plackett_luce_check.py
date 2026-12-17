import polars as pl
import pytest

from cycling_ratings.eval_report import SCORES, Evaluation
from cycling_ratings.plackett_luce_check import check_published

SETTINGS_REPORT = (
    "## Real races, 2012 to 2018\n\n640 settings. The best one has a rho of 0.25: log loss of "
    "the winner 3.7432, beta 1.064. On the same finishes the reference has 4.0944.\n"
)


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

    assert check_published(evaluation, SETTINGS_REPORT) == pytest.approx(3.7432)


def test_another_log_loss_stops_the_check():
    evaluation = evaluation_of(("plackett_luce", "later_stage", 3.7434))

    with pytest.raises(RuntimeError, match="3.7434"):
        check_published(evaluation, SETTINGS_REPORT)


def test_a_check_with_no_stage_of_the_model_stops():
    evaluation = evaluation_of(("reference", "later_stage", 3.7432))

    with pytest.raises(RuntimeError, match="no stage"):
        check_published(evaluation, SETTINGS_REPORT)


def test_a_report_without_the_figure_stops_the_check():
    evaluation = evaluation_of(("plackett_luce", "later_stage", 3.7432))

    with pytest.raises(RuntimeError, match="does not give"):
        check_published(evaluation, "## Synthetic peloton\n")
