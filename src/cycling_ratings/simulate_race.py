"""A race drawn from the ratings at its start.

The rules are in docs/decisions.md, "The race simulator". Plackett-Luce is used as it was retained,
nothing is learnt during the race, and every stage is drawn on its own.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import polars as pl

from cycling_ratings.evaluate import winner_probabilities
from cycling_ratings.forecasts import Tables, _finishes_by_edition
from cycling_ratings.frozen import NUMBERS
from cycling_ratings.frozen import PLACKETT_LUCE as PLACKETT_LUCE_SETTING
from cycling_ratings.ratings.plackett_luce import _VARIANCES, PlackettLuce
from cycling_ratings.simulate import draw_orders
from cycling_ratings.terrain import CLASSES

NO_TEAM = "no team"
PODIUM = 3
TOP = 10


@dataclass(frozen=True)
class Scales:
    """What multiplies the log strengths: the beta of the winner, and the one of the top 10."""

    win: float
    top10: float

    @classmethod
    def from_frozen(cls) -> "Scales":
        beta, multiple = NUMBERS["plackett_luce"]
        return cls(win=beta, top10=beta * multiple)


class SpreadPlackettLuce(PlackettLuce):
    """Plackett-Luce that also gives the variances its ratings keep."""

    def copy(self) -> "SpreadPlackettLuce":
        return SpreadPlackettLuce(self.setting, self._riders)

    def spreads(self, field: Sequence[str], start: date) -> tuple[np.ndarray, np.ndarray]:
        """The variance of the rating of each rider, and of the deviation of each class."""
        states = self._at(field, start.toordinal())
        return states[:, 1], states[:, _VARIANCES]


@dataclass(frozen=True)
class StageCard:
    finish_id: str
    label: str
    terrain: str | None
    # the strengths before beta, in the order of the field
    log_strengths: np.ndarray

    @property
    def class_index(self) -> int | None:
        return None if self.terrain is None else CLASSES.index(self.terrain)


@dataclass(frozen=True)
class RaceCard:
    edition_id: str
    start: date
    field: tuple[str, ...]
    teams: tuple[str, ...]
    stages: tuple[StageCard, ...]
    # of each rider, then of each rider and class
    rating_variance: np.ndarray
    deviation_variance: np.ndarray


def _card(
    tables: Tables, model: SpreadPlackettLuce, race: dict, stages: list, labels: dict
) -> RaceCard:
    first = tables.results.filter(pl.col("finish_id") == stages[0].finish_id)
    field = tuple(sorted(first["rider_id"]))
    teams = dict(first.select("rider_id", "team").iter_rows()) if "team" in first.columns else {}
    start = race["start_date"]
    rating_variance, deviation_variance = model.spreads(field, start)
    return RaceCard(
        edition_id=race["edition_id"],
        start=start,
        field=field,
        teams=tuple(teams.get(rider) or NO_TEAM for rider in field),
        stages=tuple(
            StageCard(
                finish.finish_id,
                labels[finish.finish_id],
                finish.terrain,
                model.log_strengths(field, finish.terrain, start),
            )
            for finish in stages
        ),
        rating_variance=rating_variance,
        deviation_variance=deviation_variance,
    )


def race_cards(
    tables: Tables, new_model: Callable[[], SpreadPlackettLuce], edition_ids: Sequence[str]
) -> dict[str, RaceCard]:
    """The ratings at the start of each edition: what ended before it, nothing of its own stages.

    One model learns the editions in the order of their ends, as for the forecasts, and each card
    is read from it at the start of its race. The field is the riders classified in the first stage
    and the stages have the class of their terrain.
    """
    dated = tables.races.filter(pl.col("start_date").is_not_null())
    wanted = dated.filter(pl.col("edition_id").is_in(list(edition_ids)))
    missing = set(edition_ids) - set(wanted["edition_id"])
    if missing:
        raise ValueError(f"{', '.join(sorted(missing))} has no date")
    editions = _finishes_by_edition(tables)
    ending = dated.sort("end_date", "start_date", "edition_id").to_dicts()
    labels = dict(
        tables.finishes.select(
            "finish_id",
            pl.col("stage_label")
            if "stage_label" in tables.finishes.columns
            else pl.col("stage_order").cast(pl.String),
        ).iter_rows()
    )
    model, learnt = new_model(), 0
    found = {}
    for race in wanted.sort("start_date", "edition_id").to_dicts():
        while learnt < len(ending) and ending[learnt]["end_date"] < race["start_date"]:
            for finish in editions.get(ending[learnt]["edition_id"], []):
                model.update(finish)
            learnt += 1
        edition_id = race["edition_id"]
        found[edition_id] = _card(tables, model, race, editions[edition_id], labels)
    return found


def race_card(
    tables: Tables, new_model: Callable[[], SpreadPlackettLuce], edition_id: str
) -> RaceCard:
    """The card of one race."""
    return race_cards(tables, new_model, [edition_id])[edition_id]


@dataclass(frozen=True)
class RaceSimulation:
    riders: pl.DataFrame
    teams: pl.DataFrame
    seed: int
    draws: int
    uncertainty: bool
    # real stage wins by riders who were not in the field, which the tables cannot show
    outside_field: int = 0

    def with_actual(self, actual: "ActualWins") -> "RaceSimulation":
        riders = self.riders.join(actual.riders, on="rider_id", how="left")
        teams = self.teams.join(actual.teams, on="team", how="left")
        outside = actual.riders.filter(~pl.col("rider_id").is_in(self.riders["rider_id"].implode()))
        return replace(
            self,
            riders=riders.with_columns(pl.col("actual_wins").fill_null(0)),
            teams=teams.with_columns(pl.col("actual_wins").fill_null(0)),
            outside_field=int(outside["actual_wins"].sum()),
        )


def _hits(winners: np.ndarray, groups: np.ndarray, size: int) -> np.ndarray:
    """The share of the draws in which each group won at least one stage."""
    won = np.zeros((winners.shape[0], size), dtype=bool)
    won[np.arange(winners.shape[0])[:, None], groups[winners]] = True
    return won.mean(axis=0)


def simulate_race(
    card: RaceCard, scales: Scales, draws: int, seed: int, uncertainty: bool = False
) -> RaceSimulation:
    """The stage wins of a stage race: each stage is drawn alone, a stage winner being the largest
    Gumbel score, an exact draw of the model.

    With `uncertainty`, a draw takes one error of the rating of each rider, shared by every stage,
    and one error of the deviation of each class, shared by the stages of that class.
    """
    rng = np.random.default_rng(seed)
    riders = len(card.field)
    winners = np.empty((draws, len(card.stages)), dtype=int)
    rating_error = 0.0
    deviation_errors: dict[int, np.ndarray] = {}
    if uncertainty:
        rating_error = np.sqrt(card.rating_variance) * rng.standard_normal((draws, riders))
    for number, stage in enumerate(card.stages):
        scores = scales.win * stage.log_strengths + rng.gumbel(size=(draws, riders))
        if uncertainty:
            scores += scales.win * rating_error
            column = stage.class_index
            if column is not None:
                if column not in deviation_errors:
                    deviation_errors[column] = np.sqrt(
                        card.deviation_variance[:, column]
                    ) * rng.standard_normal((draws, riders))
                scores += scales.win * deviation_errors[column]
        winners[:, number] = scores.argmax(axis=1)

    exact = np.array(
        [winner_probabilities(scales.win * stage.log_strengths) for stage in card.stages]
    )
    labels = [stage.label for stage in card.stages]
    best = exact.argmax(axis=0)
    team_names = sorted(set(card.teams))
    team_of = np.array([team_names.index(team) for team in card.teams])
    rider_table = pl.DataFrame(
        {
            "rider_id": list(card.field),
            "team": list(card.teams),
            "stage_wins": np.bincount(winners.ravel(), minlength=riders) / draws,
            "stage_wins_exact": exact.sum(axis=0),
            "at_least_one": _hits(winners, np.arange(riders), riders),
            "best_stage": [labels[number] for number in best],
            "best_stage_p": exact.max(axis=0),
        }
    )
    team_table = pl.DataFrame(
        {
            "team": team_names,
            "stage_wins": np.bincount(team_of[winners.ravel()], minlength=len(team_names)) / draws,
            "stage_wins_exact": np.bincount(
                team_of, weights=exact.sum(axis=0), minlength=len(team_names)
            ),
            "at_least_one": _hits(winners, team_of, len(team_names)),
        }
    )
    return RaceSimulation(rider_table, team_table, seed, draws, uncertainty)


def simulate_places(
    card: RaceCard,
    stage: int,
    scales: Scales,
    draws: int,
    seed: int,
    uncertainty: bool = False,
) -> pl.DataFrame:
    """The places of a finish: the chance of winning is exact, at the scale of the winner; the
    podium, the top 10 and the place come from draws at the scale of the top 10."""
    rng = np.random.default_rng(seed)
    found = card.stages[stage]
    sd = None
    if uncertainty:
        variance = card.rating_variance.copy()
        if found.class_index is not None:
            variance += card.deviation_variance[:, found.class_index]
        sd = scales.top10 * np.sqrt(variance)
    orders = draw_orders(scales.top10 * found.log_strengths, draws, rng, sd)
    places = np.argsort(orders, axis=1) + 1

    def percentile(share: float) -> np.ndarray:
        return np.percentile(places, share, axis=0, method="nearest")

    return pl.DataFrame(
        {
            "rider_id": list(card.field),
            "team": list(card.teams),
            "p_win": winner_probabilities(scales.win * found.log_strengths),
            "p_podium": (places <= PODIUM).mean(axis=0),
            "p_top10": (places <= TOP).mean(axis=0),
            "median_place": np.median(places, axis=0),
            "place_10": percentile(10),
            "place_90": percentile(90),
        }
    )


@dataclass(frozen=True)
class ActualWins:
    riders: pl.DataFrame
    teams: pl.DataFrame


def actual_stage_wins(tables: Tables, edition_id: str) -> ActualWins:
    """The stages of an edition won, by rider and by team, from its results."""
    finishes = tables.finishes.filter(pl.col("edition_id") == edition_id)["finish_id"]
    won = tables.results.filter(
        pl.col("finish_id").is_in(finishes.implode()) & (pl.col("rank") == 1)
    )
    teams = (
        won["team"].fill_null(NO_TEAM)
        if "team" in won.columns
        else pl.Series([NO_TEAM] * won.height)
    )
    return ActualWins(
        riders=won.group_by("rider_id").agg(actual_wins=pl.len()).sort("rider_id"),
        teams=won.with_columns(team=teams).group_by("team").agg(actual_wins=pl.len()).sort("team"),
    )


def _show(found: RaceSimulation, riders: pl.DataFrame, top: int) -> str:
    named = found.riders.join(riders.select("rider_id", "name"), on="rider_id", how="left")
    columns = ["name", "team", "stage_wins", "at_least_one", "actual_wins", "best_stage"]
    best = named.sort("stage_wins", descending=True).head(top).select(columns)
    teams = found.teams.sort("stage_wins", descending=True).head(top)
    with pl.Config(tbl_rows=top + 5, tbl_width_chars=160, fmt_str_lengths=40):
        head = f"seed {found.seed}, {found.draws} draws, uncertainty {found.uncertainty}"
        note = (
            f"\nactual wins outside the field: {found.outside_field}" if found.outside_field else ""
        )
        return f"{head}\n{best}\n{teams}{note}"


def main() -> None:
    import argparse

    from cycling_ratings.eval_report import read_tables
    from cycling_ratings.splits import SPLIT_SEASONS
    from cycling_ratings.staging.__main__ import TABLES_PATH

    parser = argparse.ArgumentParser(description="Replay a stage race of 2012-2020.")
    parser.add_argument("edition_id")
    parser.add_argument("--draws", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--uncertainty", action="store_true")
    parser.add_argument("--top", type=int, default=15)
    arguments = parser.parse_args()
    last = SPLIT_SEASONS["buffer"].stop - 1
    tables = read_tables(TABLES_PATH, last)
    card = race_card(
        tables, lambda: SpreadPlackettLuce(PLACKETT_LUCE_SETTING), arguments.edition_id
    )
    found = simulate_race(
        card, Scales.from_frozen(), arguments.draws, arguments.seed, arguments.uncertainty
    ).with_actual(actual_stage_wins(tables, arguments.edition_id))
    riders = pl.read_parquet(TABLES_PATH / "riders.parquet")
    print(_show(found, riders, arguments.top))


if __name__ == "__main__":
    main()
