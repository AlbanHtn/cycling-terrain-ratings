import pytest

from cycling_ratings.staging.restore import restored_rows


def standing(finish_id, riders, first_row, order=None, discipline="Individual Road Race"):
    """`riders` is a list of (rank, name, result, points). Returns the finish and its rows."""
    rows = [
        {
            "row": first_row + offset,
            "rank": rank,
            "fullname": name,
            "result": result,
            "points": points,
            "discipline": discipline,
        }
        for offset, (rank, name, result, points) in enumerate(riders)
    ]
    finish = {
        "finish_id": finish_id,
        "stage_order": order,
        "first_row": first_row,
        "riders": len(rows),
        "discipline": discipline,
    }
    return finish, rows


FIRST = [
    (1, "Ann", "4:00:00", "60"),
    (2, "Ben", "+00", "25"),
    (3, "Carl", "+00", "NA"),
    (4, "Dan", "+10", "NA"),
]
# the third place of the second stage is the row of Carl again, so it is missing
SECOND = [
    (1, "Eve", "5:00:00", "60"),
    (2, "Fay", "+00", "25"),
    (4, "Gil", "+00", "NA"),
]


def restore(*standings, stages=None):
    finishes = [finish for finish, _ in standings]
    rows = [row for _, block in standings for row in block]
    return restored_rows(rows, finishes if stages is None else [finishes[i] for i in stages])


def second(first=FIRST, later=SECOND, **options):
    return restore(
        standing("s1", first, 0, order=1), standing("s2", later, 100, order=2), **options
    )


def test_a_missing_place_takes_the_only_earlier_row_that_fits():
    assert second() == [("s2", 2)]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ((3, "Carl", "+05", "NA"), "a gap beyond the next place"),
        ((3, "Carl", "DNF", "NA"), "not classified"),
        ((3, "Carl", "00:00:00", "NA"), "a time where the stage writes gaps"),
        ((3, "Fay", "+00", "NA"), "a rider already listed in the stage"),
    ],
)
def test_a_row_that_cannot_be_the_missing_one_is_not_taken(change, reason):
    first = [*FIRST[:2], change, FIRST[3]]

    assert second(first) == [], reason


def test_a_row_with_other_points_than_the_stages_give_the_place_is_not_taken():
    classification = standing("gc", [(3, "Hal", "+00", "10")], 50)
    first = [*FIRST[:2], (3, "Carl", "+30", "NA"), (4, "Dan", "+40", "NA")]

    found = restore(
        standing("s1", first, 0, order=1),
        classification,
        standing("s2", SECOND, 100, order=2),
        stages=[0, 2],
    )

    assert found == []


def test_a_place_two_riders_could_take_stays_empty():
    classification = standing("gc", [(3, "Hal", "+00", "NA")], 50)

    found = restore(
        standing("s1", FIRST, 0, order=1),
        classification,
        standing("s2", SECOND, 100, order=2),
        stages=[0, 2],
    )

    assert found == []


def test_a_row_of_another_standing_of_the_race_can_be_the_source():
    classification = standing("gc", [(3, "Hal", "+00", "NA")], 50)
    first = [FIRST[0], FIRST[1], FIRST[3]]

    found = restore(
        standing("s1", first, 0, order=1),
        classification,
        standing("s2", SECOND, 100, order=2),
        stages=[0, 2],
    )

    assert found == [("s2", 50)]


def test_a_place_left_empty_by_a_tie_is_not_filled():
    tied = [SECOND[0], (2, "Fay", "+00", "25"), (2, "Ida", "+00", "25"), SECOND[2]]

    assert second(later=tied) == []


def test_the_discipline_has_to_be_the_same():
    found = restore(
        standing("s1", FIRST, 0, order=1, discipline="Individual Time Trial"),
        standing("s2", SECOND, 100, order=2),
    )

    assert found == []


def test_times_are_compared_with_times():
    first = [
        (1, "Ann", "4:00:00", "NA"),
        (2, "Ben", "4:00:00", "NA"),
        (3, "Carl", "5:00:00", "NA"),
    ]
    later = [
        (1, "Eve", "5:00:00", "NA"),
        (2, "Fay", "5:00:00", "NA"),
        (4, "Gil", "5:00:00", "NA"),
    ]

    assert second(first, later) == [("s2", 2)]


def test_later_standings_change_nothing():
    alone = second()
    third = standing("s3", [(3, "Hal", "+00", "NA"), (4, "Ida", "+00", "NA")], 200, order=3)

    with_later = restore(
        standing("s1", FIRST, 0, order=1), standing("s2", SECOND, 100, order=2), third
    )

    assert [found for found in with_later if found[0] == "s2"] == alone
