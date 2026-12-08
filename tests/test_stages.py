import pytest

from cycling_ratings.stages import Match, identify_stages, is_running_total, match_stages

STAGE_RACE = "2.UWT - Stages - UCI WorldTour"


def block(winner, result="4:00:00", points="NA", riders=10, discipline="Individual Road Race"):
    """A standing of `riders` rows, the winner first."""
    first = {"rank": "1", "fullname": winner, "result": result, "points": points}
    others = [
        {"rank": str(rank), "fullname": f"{winner} {rank}", "result": result, "points": "NA"}
        for rank in range(2, riders + 1)
    ]
    return [{**row, "discipline": discipline} for row in [first, *others]]


@pytest.fixture
def stages_of(make_results):
    def run(*blocks, **overrides):
        rows = [row for standing in blocks for row in standing]
        frame = make_results(*rows, **{"classification": STAGE_RACE, **overrides})
        found = identify_stages(frame.with_row_index("row").with_columns(tier=None)).collect()
        return found["winner"].to_list()

    return run


def test_the_standings_worth_the_stage_points_are_the_stages(stages_of):
    winners = stages_of(
        block("Ann", points="60,00"),
        block("General after 1", points="10,00"),
        block("Ben", points="60,00"),
        block("General after 2", points="10,00"),
        block("Final general", points="500,00"),
        block("Points", result="25"),
    )

    assert winners == ["Ann", "Ben"]


def test_stages_come_in_the_order_of_the_file_across_disciplines(stages_of):
    winners = stages_of(
        block("Ann", points="60,00", discipline="Individual Time Trial"),
        block("Ben", points="60,00"),
    )

    assert winners == ["Ann", "Ben"]


@pytest.mark.parametrize("time", ["04h48'31''", "'5:15:37", "48:46", "0.18516203703703704"])
def test_every_way_of_writing_a_time_counts(stages_of, time):
    winners = stages_of(block("Ann", time, "60,00"), block("Ben", time, "60,00"))

    assert winners == ["Ann", "Ben"]


def test_a_standing_without_a_time_or_with_few_riders_is_not_a_stage(stages_of):
    winners = stages_of(
        block("Ann", points="60,00"),
        block("Ben", points="60,00"),
        block("Mountains", result="60", points="60,00"),
        block("Short", points="60,00", riders=9),
    )

    assert winners == ["Ann", "Ben"]


def test_one_day_races_have_no_stages(stages_of):
    winners = stages_of(
        block("Ann", points="60,00"),
        block("Ben", points="60,00"),
        classification="1.UWT - 1 day - UCI WorldTour",
    )

    assert winners == []


def test_stages_won_by_the_same_name_are_matched_in_order():
    assert match_stages(["Ann Alpha", "Ben Beta"], ["Ann ALPHA", "Ben BETA"]) == [
        Match(0, 0, "name"),
        Match(1, 1, "name"),
    ]


@pytest.mark.parametrize(
    ("listed", "found"),
    [
        ("Chris Froome", "Christopher FROOME"),
        ("Alexander Vinokourov", "Alexandr VINOKUROV"),
    ],
)
def test_a_winner_written_otherwise_is_matched_by_its_place(listed, found):
    matches = match_stages(["Ann Alpha", listed, "Ben Beta"], ["Ann ALPHA", found, "Ben BETA"])

    assert matches[1] == Match(1, 1, "position")


def test_another_rider_at_the_same_place_is_not_matched():
    matches = match_stages(
        ["Ann Alpha", "Alberto Contador", "Ben Beta"],
        ["Ann ALPHA", "Michele SCARPONI", "Ben BETA"],
    )

    assert [match.found for match in matches] == [0, 2]


def test_places_do_not_count_when_a_stage_is_missing_between_two_matches():
    matches = match_stages(
        ["Ann Alpha", "Chris Froome", "Carl Gamma", "Ben Beta"],
        ["Ann ALPHA", "Christopher FROOME", "Ben BETA"],
    )

    assert [match.found for match in matches] == [0, 2]


def test_a_stage_that_could_be_either_of_two_keeps_no_listed_stage():
    assert match_stages(["Ann Alpha", "Ann Alpha"], ["Ann ALPHA"]) == [Match(None, 0, "name")]


def test_of_two_standings_that_could_be_one_stage_the_first_is_the_stage():
    matches = match_stages(["Ann Alpha", "Ben Beta"], ["Ann ALPHA", "Ann ALPHA", "Ben BETA"])

    assert matches == [Match(0, 0, "name"), Match(1, 2, "name")]


@pytest.mark.parametrize(
    ("time", "total"),
    [
        ("10:48:27", True),
        ("08h02'44''", True),
        ("0.5112", False),
        ("0.511203703", True),
        ("7:27:14", False),
        ("16:04.00", False),
        ("48:46", False),
        ("00.03.05", False),
        ("'5:15:37", False),
    ],
)
def test_a_time_too_long_for_a_stage_is_a_running_total(time, total):
    assert is_running_total(time) is total
