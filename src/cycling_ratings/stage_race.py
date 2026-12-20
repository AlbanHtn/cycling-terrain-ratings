"""What the stage race page shows, read from the tables of the app.

The rules are in docs/decisions.md, "The stage race page". The page draws nothing of its own: it
reads a card back from the tables and calls the race simulator on it.
"""

from dataclasses import replace

import numpy as np
import polars as pl

from cycling_ratings.course import finish_label
from cycling_ratings.evaluate import winner_probabilities
from cycling_ratings.simulate_race import (
    NO_TEAM,
    ActualWins,
    RaceCard,
    RaceSimulation,
    Scales,
    StageCard,
    simulate_race,
)
from cycling_ratings.terrain import CLASSES

DRAWS = 10_000
SEED = 0


def stage_races(finishes: pl.DataFrame, cards: pl.DataFrame) -> pl.DataFrame:
    """The finishes of the stage races that have a card."""
    return finishes.filter(pl.col("finish_id").is_in(cards["finish_id"].unique().implode()))


def card_of(
    finishes: pl.DataFrame, riders: pl.DataFrame, cards: pl.DataFrame, edition_id: str
) -> RaceCard:
    """The card of a stage race: field, teams and strengths at its start, nothing of its results."""
    stages = finishes.filter(pl.col("edition_id") == edition_id).sort("stage_order")
    by_stage = {
        found["finish_id"][0]: found.sort("rider_id")
        for found in cards.filter(
            pl.col("finish_id").is_in(stages["finish_id"].implode())
        ).partition_by("finish_id")
    }
    first = stages["finish_id"][0]
    field = by_stage[first]["rider_id"].to_list()
    teams = dict(riders.filter(pl.col("finish_id") == first).select("rider_id", "team").iter_rows())
    return RaceCard(
        edition_id=edition_id,
        start=stages["start_date"][0],
        field=tuple(field),
        teams=tuple(teams.get(rider) or NO_TEAM for rider in field),
        stages=tuple(
            StageCard(
                finish_id=row["finish_id"],
                label=finish_label(row),
                terrain=row["terrain"],
                log_strengths=by_stage[row["finish_id"]]["log_strength"].to_numpy(),
            )
            for row in stages.iter_rows(named=True)
        ),
        # the page never draws with the uncertainty of the ratings
        rating_variance=np.zeros(len(field)),
        deviation_variance=np.zeros((len(field), len(CLASSES))),
    )


def _winners(riders: pl.DataFrame, card: RaceCard, upto: int) -> pl.DataFrame:
    finish_ids = [stage.finish_id for stage in card.stages[:upto]]
    return riders.filter(
        pl.col("finish_id").is_in(finish_ids) & (pl.col("place") == 1)
    ).with_columns(team=pl.col("team").fill_null(NO_TEAM))


def actual_wins(riders: pl.DataFrame, card: RaceCard, upto: int) -> ActualWins:
    """The stages won among the first ones, by rider and by team, from the real places."""
    won = _winners(riders, card, upto)
    return ActualWins(
        riders=won.group_by("rider_id").agg(actual_wins=pl.len()).sort("rider_id"),
        teams=won.group_by("team").agg(actual_wins=pl.len()).sort("team"),
    )


def after_stage(riders: pl.DataFrame, card: RaceCard, upto: int) -> RaceSimulation:
    """The race cut after a stage: what is expected of it, and the real wins so far."""
    cut = replace(card, stages=card.stages[:upto])
    return simulate_race(cut, Scales.from_frozen(), DRAWS, SEED).with_actual(
        actual_wins(riders, card, upto)
    )


def rider_table(found: RaceSimulation, names: dict[str, str]) -> pl.DataFrame:
    return (
        found.riders.with_columns(
            rider=pl.col("rider_id").replace_strict(names, default=None),
        )
        .sort(["stage_wins_exact", "rider_id"], descending=[True, False])
        .select(
            "rider",
            "team",
            expected="stage_wins_exact",
            at_least_one="at_least_one",
            real="actual_wins",
            best_stage="best_stage",
            best_stage_chance="best_stage_p",
        )
    )


def team_table(found: RaceSimulation) -> pl.DataFrame:
    return found.teams.sort(["stage_wins_exact", "team"], descending=[True, False]).select(
        "team",
        expected="stage_wins_exact",
        at_least_one="at_least_one",
        real="actual_wins",
    )


def stage_table(
    riders: pl.DataFrame, card: RaceCard, upto: int, names: dict[str, str]
) -> pl.DataFrame:
    """Stage by stage: the real winner and the chance the card gave them, and the favourite."""
    win = Scales.from_frozen().win
    chances = [
        dict(zip(card.field, winner_probabilities(win * stage.log_strengths), strict=True))
        for stage in card.stages[:upto]
    ]
    won = dict(
        _winners(riders, card, upto)
        .select("finish_id", "rider_id")
        .sort("finish_id", "rider_id")
        .unique("finish_id", keep="first", maintain_order=True)
        .iter_rows()
    )
    rows = []
    for stage, chance in zip(card.stages[:upto], chances, strict=True):
        winner = won.get(stage.finish_id)
        favourite = max(chance, key=lambda rider: (chance[rider], -card.field.index(rider)))
        rows.append(
            {
                "stage": stage.label,
                "winner": None if winner is None else names.get(winner),
                "winner_chance": chance.get(winner),
                "favourite": names.get(favourite),
                "favourite_chance": chance[favourite],
                "note": "winner not in the field" if winner and winner not in chance else None,
            }
        )
    return pl.DataFrame(
        rows,
        schema={
            "stage": pl.String,
            "winner": pl.String,
            "winner_chance": pl.Float64,
            "favourite": pl.String,
            "favourite_chance": pl.Float64,
            "note": pl.String,
        },
    )
