"""The committed tables of `app/data`, against the report of 2019."""

from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.marts import MARTS_PATH, SIZE_LIMIT

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / MARTS_PATH
GROUPS = {
    "later_stage": "Stages with an earlier stage",
    "conditional": "One-day races and first stages",
}


def published(name):
    return pl.read_parquet(PUBLISHED / name)


def reported_2019():
    """Group: finishes, log loss and Brier score of Plackett-Luce in the report of 2019."""
    report = (ROOT / "reports/eval_2019.md").read_text(encoding="utf-8")
    table = report.partition("\n### Groups\n")[2].partition("\n### ")[0]
    cells = [[cell.strip() for cell in line.split("|")[1:-1]] for line in table.splitlines()]
    return {
        cell[0]: (int(cell[1]), float(cell[2]), float(cell[3]))
        for cell in cells
        if cell and cell[0] in GROUPS.values()
    }


def test_the_published_tables_hold_2012_to_2020_and_weigh_under_the_limit():
    finishes = published("finishes.parquet")

    assert sorted(finishes["season"].unique()) == list(range(2012, 2021))
    for name in ("riders.parquet", "wikipedia.parquet"):
        assert set(published(name)["finish_id"]) == set(finishes["finish_id"])
    assert sum(path.stat().st_size for path in PUBLISHED.glob("*.parquet")) <= SIZE_LIMIT


def test_the_published_tables_carry_no_stage_label_and_no_order_of_the_result():
    riders = published("riders.parquet")

    assert "stage" not in published("finishes.parquet").columns
    assert riders.select("finish_id", "rider_id").equals(
        riders.select("finish_id", "rider_id").sort("finish_id", "rider_id")
    )


@pytest.mark.parametrize("group", GROUPS)
def test_the_published_tables_give_the_2019_scores_of_the_report(group):
    wanted = published("finishes.parquet").filter(
        (pl.col("season") == 2019) & (pl.col("group") == group)
    )
    riders = published("riders.parquet").join(wanted.select("finish_id"), on="finish_id")
    field = pl.col("p_win").is_not_null()
    won = pl.col("place") == 1
    scores = (
        riders.group_by("finish_id")
        .agg(
            winners=won.sum(),
            winner_p=pl.col("p_win").filter(won & field).first(),
            brier=((pl.col("p_top10") - (pl.col("place") <= 10).fill_null(False)) ** 2)
            .filter(field)
            .mean(),
        )
        # as in the evaluation: one winner, who is in the field
        .filter((pl.col("winners") == 1) & pl.col("winner_p").is_not_null())
    )

    finishes, log_loss, brier = reported_2019()[GROUPS[group]]

    assert scores.height == finishes
    assert -scores["winner_p"].log().mean() == pytest.approx(log_loss, abs=0.001)
    assert scores["brier"].mean() == pytest.approx(brier, abs=0.001)


def test_the_cards_hold_every_stage_of_every_stage_race_for_the_riders_of_its_first_stage():
    finishes = published("finishes.parquet")
    cards = published("cards.parquet")
    riders = published("riders.parquet")
    stages = finishes.group_by("edition_id").agg(count=pl.len()).filter(pl.col("count") > 1)
    staged = finishes.join(stages, on="edition_id").sort("edition_id", "stage_order")

    assert cards.columns == ["finish_id", "rider_id", "log_strength"]
    assert set(cards["finish_id"]) == set(staged["finish_id"])
    assert cards["log_strength"].is_finite().all()

    first = staged.group_by("edition_id", maintain_order=True).agg(
        first=pl.col("finish_id").first()
    )
    classified = (
        riders.join(first, left_on="finish_id", right_on="first")
        .filter(pl.col("place").is_not_null())
        .group_by("edition_id")
        .agg(field=pl.col("rider_id").sort())
    )
    fields = dict(classified.iter_rows())
    found = cards.group_by("finish_id").agg(found=pl.col("rider_id").sort())
    for edition_id, finish_id, riders_found in (
        staged.join(found, on="finish_id").select("edition_id", "finish_id", "found").iter_rows()
    ):
        assert riders_found == fields[edition_id], finish_id
