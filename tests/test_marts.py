from datetime import date
from functools import cache, partial

import numpy as np
import polars as pl
import pytest
from polars.testing import assert_frame_equal

from cycling_ratings.evaluate import top10_probabilities, winner_probabilities
from cycling_ratings.forecasts import Tables, forecasts, known_at
from cycling_ratings.frozen import PLACKETT_LUCE
from cycling_ratings.marts import build, serialise, write
from cycling_ratings.ratings.plackett_luce import PlackettLuce
from cycling_ratings.simulate_race import Scales, SpreadPlackettLuce, race_cards

RIDERS = [f"r{number:02d}" for number in range(14)]
NAMES = pl.DataFrame({"rider_id": RIDERS, "name": [rider.upper() for rider in RIDERS]})
SCALES = Scales.from_frozen()
DRAWS = 2000


# edition: season, start, end, finishes as (finish_id, terrain, riders in the order of the ranks)
EDITIONS = {
    "2011-a": (2011, date(2011, 3, 1), date(2011, 3, 1), [("2011-a", "flat", RIDERS[:12])]),
    "2012-b": (
        2012,
        date(2012, 3, 4),
        date(2012, 3, 6),
        [
            ("2012-b-01", "flat", RIDERS[:12]),
            # r00 leaves the race and r12 was not in the first stage
            ("2012-b-02", "hilly", [*RIDERS[11:0:-1], "r12"]),
        ],
    ),
    "2019-c": (2019, date(2019, 5, 1), date(2019, 5, 1), [("2019-c", None, RIDERS[2:14])]),
    "2021-d": (2021, date(2021, 5, 1), date(2021, 5, 1), [("2021-d", "flat", RIDERS[:12])]),
}


def make_tables():
    races, finishes, results = [], [], []
    for edition, (season, start, end, own) in EDITIONS.items():
        staged = len(own) > 1
        races.append(
            {
                "edition_id": edition,
                "year": season,
                "competition": f"Race {edition[-1].upper()}",
                "tier": "first",
                "kind": "stages" if staged else "one_day",
                "start_date": start,
                "end_date": end,
            }
        )
        for number, (finish, terrain, order) in enumerate(own, start=1):
            finishes.append(
                {
                    "finish_id": finish,
                    "edition_id": edition,
                    "stage_order": number if staged else None,
                    "stage_label": f"Stage {number} (ITT)" if staged else None,
                    "listed_index": number - 1 if staged else None,
                    "terrain": terrain,
                    "terrain_source": "none" if terrain is None else "stage list",
                }
            )
            results += [
                {
                    "finish_id": finish,
                    "rider_id": rider,
                    "rank": rank,
                    "restored": False,
                    "team": f"team of {rider} at {finish}",
                    "result": "4:00:00" if rank == 1 else f"+{rank * 2}",
                }
                for rank, rider in enumerate(order, start=1)
            ]
    return Tables(
        pl.DataFrame(races),
        pl.DataFrame(finishes, schema_overrides={"stage_order": pl.Int64}),
        pl.DataFrame(results),
    )


@cache
def marts():
    return build(make_tables(), NAMES, SCALES, DRAWS)


def rows(finish_id, table=None):
    table = marts().riders if table is None else table
    return table.filter(pl.col("finish_id") == finish_id)


def row(finish_id, rider):
    return rows(finish_id).row(by_predicate=pl.col("rider_id") == rider, named=True)


def test_the_tables_hold_the_seasons_shown_and_neither_warm_up_nor_test():
    expected = ["2012-b-01", "2012-b-02", "2019-c"]

    assert marts().finishes["finish_id"].to_list() == expected
    assert marts().wikipedia["finish_id"].to_list() == expected
    assert marts().riders["finish_id"].unique().sort().to_list() == expected


def test_a_finish_says_its_split_group_and_field():
    found = marts().finishes.select("finish_id", "season", "split", "group", "field_size", "gaps")

    assert found.rows() == [
        ("2012-b-01", 2012, "dev", "conditional", 12, "usable"),
        ("2012-b-02", 2012, "dev", "later_stage", 12, "usable"),
        ("2019-c", 2019, "tune", "conditional", 12, "usable"),
    ]


def test_what_comes_from_wikipedia_is_only_in_its_table():
    assert marts().wikipedia.columns == [
        "finish_id",
        "start_date",
        "end_date",
        "stage",
        "terrain",
        "terrain_source",
        "listed_index",
    ]
    others = set(marts().finishes.columns) | set(marts().riders.columns)
    assert others & set(marts().wikipedia.columns) == {"finish_id"}
    labels = set(make_tables().finishes["stage_label"].drop_nulls())
    for table in (marts().finishes, marts().riders):
        for values in table.select(pl.col(pl.String)):
            assert labels.isdisjoint(values.drop_nulls())


def test_the_chances_of_winning_are_those_of_the_evaluation_and_sum_to_one():
    found = forecasts(make_tables(), lambda: PlackettLuce(PLACKETT_LUCE), ["2012-b-02"])[
        "2012-b-02"
    ]

    field = rows("2012-b-02").filter(pl.col("p_win").is_not_null()).sort("rider_id")

    assert field["rider_id"].to_list() == list(found.target.field)
    assert field["p_win"].to_numpy() == pytest.approx(
        winner_probabilities(SCALES.win * found.log_strengths), abs=1e-6
    )
    assert field["p_top10"].to_numpy() == pytest.approx(
        top10_probabilities(SCALES.top10 * found.log_strengths, "2012-b-02", DRAWS), abs=1e-6
    )
    for finish_id in marts().finishes["finish_id"]:
        assert rows(finish_id)["p_win"].sum() == pytest.approx(1, abs=1e-5)


def test_a_likely_top_10_goes_with_a_median_place_in_the_top_10():
    field = marts().riders.filter(pl.col("p_win").is_not_null())

    likely = field.filter(pl.col("p_top10") > 0.5)

    assert likely.height > 0
    assert likely["median_place"].max() <= 10
    assert field["median_place"].min() >= 1


def test_a_classified_rider_outside_the_field_is_listed_with_no_forecast():
    found = row("2012-b-02", "r12")

    assert (found["p_win"], found["p_top10"], found["median_place"]) == (None, None, None)
    assert (found["place"], found["gap_seconds"], found["gap_status"]) == (12, 24, "ok")


def test_a_rider_of_the_field_not_classified_has_a_forecast_and_no_place():
    found = row("2012-b-02", "r00")

    assert found["p_win"] > 0
    assert (found["place"], found["gap_seconds"], found["gap_status"]) == (None, None, None)


def test_the_team_is_the_one_known_before_the_start():
    for rider in ("r00", "r01", "r11"):
        assert row("2012-b-02", rider)["team"] == f"team of {rider} at 2012-b-01"
    # outside the field, only the result names a team
    assert row("2012-b-02", "r12")["team"] == "team of r12 at 2012-b-02"


def test_the_rows_of_a_finish_do_not_follow_the_result():
    for finish_id in marts().finishes["finish_id"]:
        assert rows(finish_id)["rider_id"].is_sorted()


@pytest.mark.parametrize("finish_id", ["2012-b-01", "2012-b-02", "2019-c"])
def test_cutting_the_tables_to_what_was_known_leaves_what_is_shown_before_unchanged(finish_id):
    cut = build(known_at(make_tables(), finish_id), NAMES, SCALES, DRAWS)
    before = ["rider_id", "name", "team", "p_win", "p_top10", "median_place"]

    def of(table):
        known = rows(finish_id, table).filter(pl.col("p_win").is_not_null())
        return known.select(before)

    assert_frame_equal(of(cut.riders), of(marts().riders))


def test_the_same_tables_are_written_to_the_byte():
    again = build(make_tables(), NAMES, SCALES, DRAWS)

    assert serialise(again) == serialise(marts())
    assert sorted(serialise(again)) == [
        "cards.parquet",
        "finishes.parquet",
        "riders.parquet",
        "wikipedia.parquet",
    ]


def test_the_cards_hold_the_stages_of_the_stage_races_with_the_field_of_their_first_stage():
    cards = marts().cards

    assert cards.columns == ["finish_id", "rider_id", "log_strength"]
    assert cards["finish_id"].unique().sort().to_list() == ["2012-b-01", "2012-b-02"]
    for finish_id in ("2012-b-01", "2012-b-02"):
        assert cards.filter(pl.col("finish_id") == finish_id)["rider_id"].to_list() == RIDERS[:12]
    assert cards.equals(cards.sort("finish_id", "rider_id"))


def test_the_strengths_of_the_cards_are_those_of_the_simulator_at_the_start_of_the_race():
    card = race_cards(make_tables(), partial(SpreadPlackettLuce, PLACKETT_LUCE), ["2012-b"])[
        "2012-b"
    ]

    for stage in card.stages:
        found = marts().cards.filter(pl.col("finish_id") == stage.finish_id)
        assert found["log_strength"].to_numpy().tolist() == stage.log_strengths.tolist()


def test_what_was_not_known_at_the_start_of_a_race_does_not_change_its_cards():
    tables = make_tables()
    unknown = pl.col("finish_id").str.starts_with("2012-b") | pl.col("finish_id").str.starts_with(
        "2019-c"
    )
    results = tables.results.with_columns(
        rank=pl.when(unknown).then(1000 - pl.col("rank")).otherwise(pl.col("rank"))
    )

    again = build(Tables(tables.races, tables.finishes, results), NAMES, SCALES, DRAWS)

    assert again.cards.equals(marts().cards)


def test_floats_of_the_riders_table_are_finite():
    values = marts().riders.select("p_win", "p_top10", "median_place").drop_nulls()

    assert np.isfinite(values.to_numpy()).all()
    assert np.isfinite(marts().cards["log_strength"].to_numpy()).all()


def test_tables_over_the_size_limit_are_not_written(tmp_path):
    with pytest.raises(ValueError, match="size"):
        write(marts(), tmp_path, limit=100)

    assert list(tmp_path.iterdir()) == []
