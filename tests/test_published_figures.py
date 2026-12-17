"""The figures quoted in the README and the model card, against the committed reports.

The test season is read once: only the report written then is read here, never the results.
"""

import re
from math import exp
from pathlib import Path

import pytest

from cycling_ratings.plotting.class_gain import GROUP, class_gaps

ROOT = Path(__file__).resolve().parents[1]


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def prose(name):
    """A document on one line, so that a sentence is found wherever its lines are cut."""
    return " ".join(text(name).split())


def section(report, heading):
    return text(report).partition(f"\n{heading}\n")[2].split("\n##")[0]


def rows(part):
    return [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in part.splitlines()
        if line.startswith("|")
    ]


def later_stages():
    """Model: its row of the table of the stages with an earlier stage of 2021."""
    table = rows(section("reports/eval_2021.md", "## Stages with an earlier stage"))
    return {row[0]: dict(zip(table[0], row, strict=True)) for row in table[2:]}


def gaps(model):
    """Log loss and Brier score of a model minus the reference's, with their intervals."""
    number = r"([+-]\d+\.\d+)"
    interval = rf"\(95% interval {number} to {number}\)"
    found = re.search(
        rf"- {model} minus reference: log loss {number} {interval}, Brier {number} {interval}",
        section("reports/eval_2021.md", "## Stages with an earlier stage"),
    )
    return [float(value) for value in found.groups()]


def favourites(report):
    """Group: riders given 0.7 or more for the top 10, mean probability and share observed."""
    table = rows(section(report, "### Calibration of the top 10, plackett_luce"))
    return {
        row[0]: (int(row[2]), float(row[3]), float(row[4]))
        for row in table
        if row[1] == "0.70 to 1.00"
    }


@pytest.mark.parametrize(
    ("label", "model"),
    [
        ("Uniform floor", "floor"),
        ("Points ranking (the reference)", "reference"),
        ("Plackett-Luce by terrain", "plackett_luce"),
    ],
)
def test_the_readme_table_is_the_one_of_the_report(label, model):
    row = later_stages()[model]
    loss = float(row["Log loss of the winner"])
    brier = float(row["Brier, top 10"])

    assert f"| {label} | {loss:.2f} | {brier:.4f} |" in text("README.md")


def test_the_differences_quoted_are_those_of_the_report():
    loss, low, high, brier, brier_low, brier_high = gaps("plackett_luce")
    slope = later_stages()["plackett_luce"]["Calibration slope"]
    readme = prose("README.md")

    assert f"{loss:.2f} on the log loss (95% interval {low:.2f} to {high:.2f})" in readme
    assert f"{brier:.4f} on the Brier score ({brier_low:.4f} to {brier_high:.4f})" in readme
    assert f"top 10 is {slope}" in readme


def test_the_part_of_the_gain_held_by_the_elo_by_terrain_follows_from_the_report():
    loss, *_, brier, _, _ = gaps("plackett_luce")
    elo_loss, *_, elo_brier, _, _ = gaps("elo_terrain")
    readme, card = prose("README.md"), prose("model_card.md")

    assert f"{elo_loss:.2f} of the {loss:.2f} on the log loss" in readme
    assert f"{elo_brier:.4f} of the {brier:.4f} on the Brier score" in readme
    assert f"adds {loss - elo_loss:.2f} and {brier - elo_brier:.4f}" in readme
    assert f"on the log loss ({elo_loss / loss:.0%})" in card
    assert f"on the Brier score ({elo_brier / brier:.0%})" in card


def test_the_share_of_favourites_follows_from_the_calibration_tables():
    riders, said, seen = favourites("reports/eval_2021.md")[GROUP]
    _, one_day_said, one_day_seen = favourites("reports/eval_2021.md")[
        "One-day races and first stages"
    ]
    _, tuned_said, tuned_seen = favourites("reports/eval_2019.md")[GROUP]
    readme = prose("README.md")

    assert f"{seen:.0%} of the time for a mean of {said:.2f} ({riders} riders in 2021)" in readme
    assert f"{one_day_seen:.0%} for {one_day_said:.2f}" in readme
    assert f"{tuned_seen:.0%} for {tuned_said:.2f} in 2019" in readme


def test_the_weight_of_the_time_trials_follows_from_the_table_by_class():
    report = text("reports/eval_2021.md")
    classes = {gap.name: gap for gap in class_gaps(report, GROUP)}
    summed = {name: gap.against_elo_terrain * gap.stages for name, gap in classes.items()}
    share = summed["itt"] / sum(summed.values())
    readme, card = prose("README.md"), prose("model_card.md")

    assert f"about {round(share * 10) * 10}% of it is in {classes['itt'].stages}" in readme
    assert f"{classes['hilly'].stages} stages" in readme
    for name in ("flat", "mountain", "itt"):
        assert f"{-classes[name].against_reference * classes[name].stages:.1f}" in card
    assert f"{classes['hilly'].against_reference * classes['hilly'].stages:.1f}" in card


def test_the_recovery_of_the_retained_setting_is_the_one_of_its_report():
    given = re.search(
        r"With that setting the same pelotons give ([\d., ]+):",
        text("reports/plackett_luce_settings.md"),
    )
    values = [float(value) for value in given[1].split(", ")]

    assert f"correlation of {min(values):.2f} to {max(values):.2f}" in prose("README.md")


def test_the_chance_given_to_the_winners_follows_from_the_log_loss():
    chances = {
        model: exp(-float(row["Log loss of the winner"])) for model, row in later_stages().items()
    }

    assert (
        f"had been given {chances['plackett_luce']:.1%} on average (geometric mean), against "
        f"{chances['reference']:.1%} with the points ranking and {chances['floor']:.1%}"
    ) in prose("README.md")
