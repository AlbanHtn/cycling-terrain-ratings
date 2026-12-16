import polars as pl
import pytest

from cycling_ratings.course import (
    finish_label,
    gap_text,
    load,
    notices,
    percent,
    result_view,
    start_view,
    winner_summary,
)

RIDERS = pl.DataFrame(
    {
        "finish_id": ["f"] * 5,
        "rider_id": ["a", "b", "c", "d", "e"],
        "name": ["A", "B", "C", "D", "E"],
        "team": ["T1", "T1", "T2", None, "T3"],
        "p_win": [0.1, 0.5, 0.2, 0.2, None],
        "p_top10": [0.4, 0.9, 0.6, 0.6, None],
        "median_place": [3.0, 1.0, 2.0, 2.0, None],
        "place": [1, None, 3, 2, 4],
        "gap_seconds": [0, None, 3725, None, 65],
        "gap_status": ["ok", None, "ok", "contradicts_rank", "ok"],
        "restored": [False, None, True, False, False],
    }
)


def placed(*places):
    return RIDERS.with_columns(place=pl.Series(places))


def test_the_tables_are_loaded_with_what_wikipedia_holds_beside_each_finish(tmp_path):
    pl.DataFrame({"finish_id": ["f", "g"]}).write_parquet(tmp_path / "finishes.parquet")
    pl.DataFrame({"finish_id": ["f"], "terrain": ["flat"]}).write_parquet(
        tmp_path / "wikipedia.parquet"
    )
    RIDERS.write_parquet(tmp_path / "riders.parquet")

    finishes, riders = load(tmp_path)

    assert finishes.to_dict(as_series=False) == {
        "finish_id": ["f", "g"],
        "terrain": ["flat", None],
    }
    assert riders.equals(RIDERS)


def test_the_view_before_the_start_lists_the_field_only_by_chance_then_rider():
    view = start_view(RIDERS, "f")

    assert view["rider"].to_list() == ["B", "C", "D", "A"]
    assert view.columns == ["rider", "team", "p_win", "p_top10", "median_place"]


def test_the_result_view_keeps_every_rider_and_marks_those_apart():
    view = result_view(RIDERS, "f")

    assert view["rider"].to_list() == ["A", "D", "C", "E", "B"]
    assert view["gap"].to_list() == [
        "+0:00",
        "time contradicts the ranking",
        "+1:02:05",
        "+1:05",
        "no place in the file",
    ]
    assert view["note"].to_list() == ["", "", "row put back", "not in the forecast field", ""]
    assert view["forecast_rank"].to_list() == [4, 2, 2, None, 1]
    assert view.columns == [
        "place",
        "rider",
        "team",
        "gap",
        "forecast_rank",
        "p_win",
        "p_top10",
        "median_place",
        "note",
    ]


def test_a_gap_that_is_not_kept_is_said_not_given():
    assert gap_text(5, None, "unreadable") == "not given"


def test_a_row_put_back_outside_the_field_carries_both_notes():
    riders = RIDERS.with_columns(restored=pl.Series([False, None, True, False, True]))

    assert result_view(riders, "f")["note"].to_list()[3] == (
        "not in the forecast field, row put back"
    )


def test_a_conditional_finish_is_not_called_a_first_stage():
    finish = {"split": "dev", "group": "conditional", "gaps": "usable", "terrain": "flat"}

    assert "a stage with no earlier stage in the file" in notices(finish)[1]


@pytest.mark.parametrize(
    ("p", "text"), [(0.0005, "<0.1%"), (0.001, "0.1%"), (0.1, "10.0%"), (0.756, "75.6%")]
)
def test_a_small_chance_is_not_written_as_zero(p, text):
    assert percent(p) == text


def test_the_winner_is_given_with_the_rank_the_forecast_gave():
    assert winner_summary(RIDERS, "f", "later_stage") == (
        "Winner: A. Before the start, the forecast ranked them 4th of 4 and gave them 10.0% to win."
    )


def test_a_winner_outside_the_field_is_said_so():
    riders = placed(2, None, 3, 4, 1)

    assert winner_summary(riders, "f", "later_stage") == (
        "Winner: E, who was not in the field of the forecast."
    )


def test_riders_of_equal_chance_share_a_rank():
    riders = placed(2, None, 1, 3, 4)

    assert winner_summary(riders, "f", "conditional") == (
        "Winner: C. Among the riders who finished, the forecast ranked them joint 2nd of 4 "
        "and gave them 20.0% to win."
    )


@pytest.mark.parametrize(
    ("rank", "ordinal"), [(1, "1st"), (3, "3rd"), (11, "11th"), (13, "13th"), (22, "22nd")]
)
def test_the_rank_of_the_winner_is_written_as_an_ordinal(rank, ordinal):
    riders = pl.DataFrame(
        {
            "finish_id": ["f"] * 23,
            "rider_id": [str(i) for i in range(1, 24)],
            "name": [str(i) for i in range(1, 24)],
            "p_win": [(24 - i) / 1000 for i in range(1, 24)],
            "place": [1 if i == rank else i + 30 for i in range(1, 24)],
        }
    )

    assert f"ranked them {ordinal} of 23 " in winner_summary(riders, "f", "later_stage")


@pytest.mark.parametrize(
    ("stage_order", "stage", "terrain", "label"),
    [
        (None, None, "hilly", "One-day race · hilly"),
        (1, "P", "itt", "Prologue · time trial"),
        (2, "Stage 2", None, "Stage 2"),
        (2, "3a", "flat", "Stage 3a · flat"),
        (4, None, None, "Unlabelled stage (finish 4)"),
    ],
)
def test_a_finish_is_labelled_without_inventing_a_stage_number(stage_order, stage, terrain, label):
    finish = {"stage_order": stage_order, "stage": stage, "terrain": terrain}

    assert finish_label(finish) == label


def test_an_in_sample_conditional_finish_with_poor_gaps_says_all_of_it():
    said = notices(
        {"split": "dev", "group": "conditional", "gaps": "insufficient", "terrain": None}
    )

    assert [text.split()[0] for text in said] == ["In", "One-day", "Most", "No"]


def test_a_finish_with_nothing_to_warn_of_still_says_its_season_and_field():
    said = notices({"split": "tune", "group": "later_stage", "gaps": "usable", "terrain": "flat"})

    assert [text.split()[0] for text in said] == ["2019", "The"]
    assert "not a neutral test" in said[0]


@pytest.mark.parametrize(
    ("places", "empty"),
    [([1, 2, 3], False), ([1, 1, 3], False), ([3, 1, 4], True), ([2, 3, None], True)],
)
def test_a_place_the_file_gives_to_nobody_is_said(places, empty):
    finish = {"split": "tune", "group": "later_stage", "gaps": "usable", "terrain": "flat"}

    said = notices(finish, places)

    assert ("Some places of this finish have no rider in the results file." in said) is empty
