from datetime import date

import pytest

from cycling_ratings.ingest.wikitext import (
    date_range,
    infobox_dates,
    season_rows,
    stage_list,
    stage_number,
    stage_results,
    tables,
)


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("27 March 2010", date(2010, 3, 27), date(2010, 3, 27)),
        ("26–30 May 2010", date(2010, 5, 26), date(2010, 5, 30)),
        ("5–10 April", date(2015, 4, 5), date(2015, 4, 10)),
        ("April 18", date(2015, 4, 18), date(2015, 4, 18)),
        ("May 16–23, 2010", date(2010, 5, 16), date(2010, 5, 23)),
        ("30 March–1 April 2010", date(2010, 3, 30), date(2010, 4, 1)),
        ("24 August&nbsp;– 15 September", date(2015, 8, 24), date(2015, 9, 15)),
        ("7&ndash;14 March 2010", date(2010, 3, 7), date(2010, 3, 14)),
        ("July 31–August 6, 2017", date(2017, 7, 31), date(2017, 8, 6)),
        ("28 May 2019 - 2 June 2019", date(2019, 5, 28), date(2019, 6, 2)),
        ("{{Start date|2013|03|24|df=yes}}", date(2013, 3, 24), date(2013, 3, 24)),
        (
            "{{start date|2016|04|19}}–{{end date|2016|04|22}}",
            date(2016, 4, 19),
            date(2016, 4, 22),
        ),
        ("3 May 2015<ref>Seen 4 June 2016</ref>", date(2015, 5, 3), date(2015, 5, 3)),
    ],
)
def test_the_start_and_end_of_a_race_are_read(text, start, end):
    assert date_range(text, 2015) == (start, end)


@pytest.mark.parametrize("text", ["", "March 2019", "cancelled", "31 June"])
def test_a_text_without_a_full_day_gives_no_date(text):
    assert date_range(text, 2015) is None


def test_the_dates_of_a_page_come_from_its_infobox_only():
    page = """{{more citations needed|date=February 2022}}
{{Infobox cycling race report
| name = 2015 Race
| date = 5–10 April
}}"""

    assert infobox_dates(page, 2015) == (date(2015, 4, 5), date(2015, 4, 10))


def test_a_table_repeats_the_cells_that_span_rows_or_columns():
    page = """{| class="wikitable"
|+ Caption
|-
! A !! colspan="2" | B
|-
| rowspan=2 | x || [[Page|y]] || {{convert|5|km}}
|-
| style="a" | z
| w
|}"""

    assert tables(page) == [
        [
            ["A", "B", "B"],
            ["x", "[[Page|y]]", "{{convert|5|km}}"],
            ["x", "z", "w"],
        ]
    ]


STAGES = """{| class="wikitable"
|+ Stage characteristics and winners
|-
! Stage !! Date !! Course !! colspan="2" | Stage type !! Winner
|-
! scope="row" | P
| 6 July || A town
| [[File:Time Trial.svg|20px]] || [[Individual time trial]]
| {{Flag athlete|[[Ann Alpha]]|FRA}}
|-
! scope="row" | [[Race, Stage 1|1]]
| 7 July || A to B
| [[File:Plainstage.svg|20px]] || Flat stage
| {{flagicon|COL}} [[Ben Beta (cyclist)|Ben Beta]]
|-
! scope="row" | 2
| 8 July || B to C
| [[File:Mediummountainstage.svg|20px]] ||
| {{flagathlete|Carl Gamma|ITA}}
|-
! scope="row" | 3
| 9 July || C
| [[File:Team Time Trial Stage.svg|20px]] || [[Team time trial]]
| [[Some Cycling Team]]
|-
! scope="row" | 4
| 10 July || C to D
| [[File:Mountainstage.svg|20px]] || Mountain stage
| {{sortname|Dan|Delta}}
|-
! scope="row" | 5
| 11 July || D to E
| || Stage cancelled
| —
|-
! scope="row" | 6
| 12 July || E to F
| || Transition
| {{flagathlete|[[Eve Epsilon]]|ESP}}
|-
| colspan="6" | Total
|}"""


def test_the_stage_table_gives_each_winner_and_type():
    stages = [(stage.winner, stage.terrain) for stage in stage_list(STAGES)]

    assert stages == [
        ("Ann Alpha", "itt"),
        ("Ben Beta", "flat"),
        ("Carl Gamma", "hilly"),
        ("Dan Delta", "mountain"),
        ("Eve Epsilon", None),
    ]


LEADERS = """{| class="wikitable"
! Stage !! Winner !! General classification
|-
! 1
| [[Ann Alpha]] || [[Ann Alpha]]
|-
! 2
| [[Ben Beta]] || [[Ann Alpha]]
|-
! Final
| colspan="2" | [[Ann Alpha]]
|}"""


def test_the_leaders_table_is_read_when_there_is_no_stage_table():
    assert [stage.winner for stage in stage_list(LEADERS)] == ["Ann Alpha", "Ben Beta"]


def test_the_stage_table_is_preferred_to_the_leaders_table():
    assert len(stage_list(LEADERS + "\n" + STAGES)) == 5


def test_a_season_page_dates_each_race_it_links():
    page = """{| class="wikitable"
! Date !! Race name !! Winner
|-
| 29 January || {{flagicon|ESP}} [[Vuelta a Mallorca|Trofeo Santanyí]] || [[Ann Alpha]]
|-
| 28 April – 2 May || [[2015 Tour of Somewhere|Tour of Somewhere]] || [[Ben Beta]]
|}
{| class="wikitable"
! Race !! Date
|-
! scope="row" | {{flagicon|AUS}} [[2015 Down Under|Down Under]]
| 15–20 January
|}"""

    rows = season_rows(page, "2015 UCI Europe Tour")

    assert [(row.names, row.start, row.end) for row in rows] == [
        (("Vuelta a Mallorca", "Trofeo Santanyí"), date(2015, 1, 29), date(2015, 1, 29)),
        (("2015 Tour of Somewhere", "Tour of Somewhere"), date(2015, 4, 28), date(2015, 5, 2)),
        (("2015 Down Under", "Down Under"), date(2015, 1, 15), date(2015, 1, 20)),
    ]


def test_autumn_races_of_a_season_over_two_years_belong_to_the_first_year():
    page = """{| class="wikitable"
! Date !! Race name
|-
| 21 October || [[Japan Cup]]
|-
| 5 March || [[Tour of Taiwan]]
|}"""

    rows = season_rows(page, "2012–13 UCI Asia Tour")

    assert [row.start for row in rows] == [date(2012, 10, 21), date(2013, 3, 5)]


def stage_table(*rows):
    lines = ['{| class="wikitable"', "! Stage !! Date !! Type !! Winner"]
    for number, (kind, winner) in enumerate(rows, start=1):
        lines += ["|-", f"| {number} || 1 May || {kind} || {winner}"]
    return chr(10).join([*lines, "|}"])


def test_the_written_type_wins_over_a_wrong_icon():
    kind = "[[File:Team Time Trial Stage.svg|20px|Team Time Trial Stage]] Individual time trial"

    assert [stage.terrain for stage in stage_list(stage_table((kind, "[[Ann Alpha]]")))] == ["itt"]


@pytest.mark.parametrize(
    "note",
    ["Stage cancelled", "cancelled due to snow", "Stage neutralised", "no winner", "Not Awarded"],
)
def test_a_stage_without_a_winner_is_left_out(note):
    page = stage_table(("Flat stage", note), ("Flat stage", "[[Ann Alpha]]"))

    assert [stage.winner for stage in stage_list(page)] == ["Ann Alpha"]


def test_a_winner_whose_name_looks_like_a_note_is_kept():
    page = stage_table(("Flat stage", "[[Fabian Cancellara]]"))

    assert [stage.winner for stage in stage_list(page)] == ["Fabian Cancellara"]


def test_struck_out_text_is_ignored():
    kind = "<s>[[Team time trial]]</s><br />[[Individual time trial]]"

    assert [stage.terrain for stage in stage_list(stage_table((kind, "[[Ann Alpha]]")))] == ["itt"]


RESULT_TABLES = """{{cyclingresult start|title=Result of Stage 1}}
{{cyclingresult|1|[[Ann Alpha]]|FRA|team|4h 00' 00"}}
{{cyclingresult|2|[[Ben Beta (cyclist)|Ben Beta]]|FRA|team|s.t.}}
{{cyclingresult end}}
{{cyclingresult start|title=General classification after Stage 1}}
{{cyclingresult|1|[[Carl Gamma]]|FRA|team|4h 00' 00"}}
{{cyclingresult end}}
{{Cyclingresult start|title=Stage 2a Result}}
{{Cyclingresult|1|{{flagathlete|[[Dan Delta]]|FRA}}|team|1h}}
{{Cyclingresult end}}
{{cyclingresult start|title=Prologue result}}
{{cyclingresult|1|[[Eve Epsilon]]|FRA|team|5' 00"}}
{{cyclingresult end}}"""


def test_the_result_table_of_each_stage_is_read_and_classifications_are_not():
    assert stage_results(RESULT_TABLES) == {
        "1": {1: "Ann Alpha", 2: "Ben Beta"},
        "2a": {1: "Dan Delta"},
        "p": {1: "Eve Epsilon"},
    }


@pytest.mark.parametrize(
    ("label", "number"),
    [("1", "1"), ("Stage 2a", "2a"), ("Result of Stage 12", "12"), ("P", "p"), ("Prologue", "p")],
)
def test_a_stage_is_known_by_its_number(label, number):
    assert stage_number(label) == number
