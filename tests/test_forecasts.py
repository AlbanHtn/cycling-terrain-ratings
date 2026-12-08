from datetime import date

import numpy as np
import polars as pl
import pytest

from cycling_ratings.forecasts import Forecast, Tables, forecasts, known_at, replay_differences

# edition: start, end, finishes. A and B run at the same time, C starts the day B ends.
EDITIONS = {
    "a": (date(2012, 3, 4), date(2012, 3, 11), ["a-01", "a-02", "a-03"]),
    "b": (date(2012, 3, 6), date(2012, 3, 12), ["b-01", "b-02"]),
    "c": (date(2012, 3, 12), date(2012, 3, 12), ["c"]),
    "d": (date(2012, 3, 20), date(2012, 3, 20), ["d"]),
    "undated": (None, None, ["undated"]),
}
EVERY = [finish for _, _, finishes in EDITIONS.values() for finish in finishes]


def make_tables(orders=None):
    """Each finish is won in the order given, by default riders w, x, y, z."""
    orders = orders or {}
    races, finishes, results = [], [], []
    for edition, (start, end, ids) in EDITIONS.items():
        staged = len(ids) > 1
        races.append(
            {
                "edition_id": edition,
                "year": 2012,
                "tier": "first",
                "kind": "stages" if staged else "one_day",
                "start_date": start,
                "end_date": end,
            }
        )
        for number, finish in enumerate(ids, start=1):
            finishes.append(
                {
                    "finish_id": finish,
                    "edition_id": edition,
                    "stage_order": number if staged else None,
                    "terrain": "flat",
                }
            )
            results += [
                {"finish_id": finish, "rider_id": rider, "rank": rank}
                for rank, rider in enumerate(orders.get(finish, "wxyz"), start=1)
            ]
    return Tables(
        pl.DataFrame(races),
        pl.DataFrame(finishes, schema_overrides={"stage_order": pl.Int64}),
        pl.DataFrame(results),
    )


class Wins:
    """The strength of a rider is the number of finishes they are known to have won."""

    def __init__(self, seen=(), log=None):
        self.seen = list(seen)
        self.log = [] if log is None else log

    def copy(self):
        return Wins(self.seen, self.log)

    def update(self, finish):
        self.seen.append(finish)

    def log_strengths(self, field, terrain, start):
        self.log.append([finish.finish_id for finish in self.seen])
        winners = [finish.ranking[0][0] for finish in self.seen]
        return np.array([float(winners.count(rider)) for rider in field])


def run(tables, wanted):
    return forecasts(tables, Wins, wanted)


def test_a_forecast_knows_editions_ended_before_its_own_and_its_earlier_stages():
    log = []

    found = forecasts(make_tables(), lambda: Wins(log=log), EVERY)

    assert dict(zip(found, log, strict=True)) == {
        "a-01": [],
        "a-02": ["a-01"],
        "a-03": ["a-01", "a-02"],
        "b-01": [],
        "b-02": ["b-01"],
        "c": ["a-01", "a-02", "a-03"],
        "d": ["a-01", "a-02", "a-03", "b-01", "b-02", "c"],
    }


def test_the_field_of_a_later_stage_is_who_was_classified_on_the_one_before():
    tables = make_tables({"a-01": "zyx", "a-02": "wz"})

    found = run(tables, ["a-02", "a-03"])

    assert found["a-02"].target.field == ("x", "y", "z")
    assert found["a-02"].target.group == "later_stage"
    assert found["a-03"].target.field == ("w", "z")


@pytest.mark.parametrize("finish", ["a-01", "c"])
def test_a_first_stage_or_a_one_day_race_takes_its_own_riders_in_no_telling_order(finish):
    found = run(make_tables({finish: "zxw"}), [finish])

    assert found[finish].target.field == ("w", "x", "z")
    assert found[finish].target.group == "conditional"


def test_an_undated_edition_is_not_forecast():
    assert "undated" not in run(make_tables(), EVERY)


def test_only_the_wanted_finishes_are_forecast():
    assert list(run(make_tables(), ["c"])) == ["c"]


def test_what_is_known_at_a_stage_leaves_out_what_came_after():
    cut = known_at(make_tables(), "a-02")

    assert sorted(cut.finishes["finish_id"]) == ["a-01", "a-02"]
    assert sorted(cut.results["finish_id"].unique()) == ["a-01"]


def test_the_result_of_a_race_whose_field_is_its_riders_is_changed():
    cut = known_at(make_tables(), "c")

    own = cut.results.filter(pl.col("finish_id") == "c").sort("rider_id")
    assert own["rank"].to_list() == [2, 3, 4, 1]
    assert sorted(cut.finishes["finish_id"]) == ["a-01", "a-02", "a-03", "c"]


def test_replaying_an_honest_model_changes_nothing():
    assert replay_differences(make_tables(), run, EVERY[:-1]) == []


def reads_later_finishes(tables, wanted):
    return {
        finish: Forecast(found.target, found.log_strengths + tables.results.height)
        for finish, found in run(tables, wanted).items()
    }


def reads_the_finish_itself(tables, wanted):
    ranks = {(finish, rider): rank for finish, rider, rank in tables.results.iter_rows()}
    return {
        finish: Forecast(
            found.target,
            np.array([-ranks.get((finish, rider), 0.0) for rider in found.target.field]),
        )
        for finish, found in run(tables, wanted).items()
    }


@pytest.mark.parametrize("leak", [reads_later_finishes, reads_the_finish_itself])
def test_replaying_shows_a_leak(leak):
    assert replay_differences(make_tables(), leak, ["a-02", "c"]) == ["a-02", "c"]
