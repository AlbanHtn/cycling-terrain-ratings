from datetime import date

import polars as pl
import pytest

from cycling_ratings.ingest.revision_check import (
    agreement_today,
    compare,
    confirm,
    earlier_stages,
    judging_stages,
    render,
    render_2019,
    render_earlier,
    sample_stages,
    verdict,
)
from cycling_ratings.ingest.wikipedia import (
    TEST_SEASON_PAGES,
    Client,
    ForbiddenTitleError,
    Page,
    collect_before,
)
from cycling_ratings.ingest.wikitext import announced_types


def table(header, *rows):
    lines = ['{| class="wikitable"', header]
    for row in rows:
        lines += ["|-", row]
    return "\n".join([*lines, "|}"])


COURSE = "! Stage !! Date !! Course !! colspan=2 | Type !! Winner"


def test_the_types_of_a_course_without_winners_are_read():
    page = table(
        COURSE,
        "| P || 1 July || Utrecht || [[File:Time Trial Stage.svg]] || Individual time trial ||",
        "| 1 || 2 July || Antwerp || [[File:Plainstage.svg]] || Flat stage ||",
        "| 2a || 3 July || Huy || [[File:Mediummountainstage.svg]] || ||",
        "| || 4 July || colspan=4 | Rest day",
        "| 3 || 5 July || Pau || || ||",
        "| 4 || 6 July || Vannes || || Team time trial ||",
    )

    assert announced_types(page) == {"p": "itt", "1": "flat", "2a": "hilly", "4": "ttt"}


def test_a_table_without_a_type_column_gives_nothing():
    page = table("! Stage !! Winner !! General classification", "| 1 || [[Peter Sagan]] || x")

    assert announced_types(page) == {}


def test_of_two_tables_the_one_that_types_more_stages_is_taken():
    summary = table("! Stage type !! Stage !! Winner", "| Flat || 1 ||")
    course = table(COURSE, "| 1 || a || b || || Mountain stage ||", "| 2 || a || b || || Flat ||")

    assert announced_types(summary + "\n" + course) == {"1": "mountain", "2": "flat"}


class FakeHistory:
    """Answers the query for the last revision before a time."""

    def __init__(self, revisions):
        self.revisions = revisions
        self.sent = []

    def __call__(self, params):
        self.sent.append(params)
        found = self.revisions.get(params["titles"])
        page = {"title": params["titles"]}
        if found:
            page["revisions"] = [{"revid": found[0], "slots": {"main": {"content": found[1]}}}]
        # the API offers older revisions, which are not wanted
        return {"query": {"pages": [page]}, "continue": {"rvcontinue": "older"}}


def client(send):
    return Client(send, sleep=lambda seconds: None)


def test_the_last_revision_before_the_first_day_is_asked_once(tmp_path):
    wiki = FakeHistory({"2015 Tour de France": (7, "old")})
    wanted = [("2015 Tour de France", date(2015, 7, 4)), ("2015 Nowhere", date(2015, 7, 4))]

    pages = collect_before(wanted, client(wiki), tmp_path)

    assert pages[wanted[0]] == Page("2015 Tour de France", 7, "old")
    assert pages[wanted[1]] is None
    assert len(wiki.sent) == 2
    assert wiki.sent[0]["rvstart"] == "2015-07-03T23:59:59Z"
    assert (wiki.sent[0]["rvdir"], wiki.sent[0]["rvlimit"]) == ("older", 1)

    again = FakeHistory({})
    assert collect_before(wanted, client(again), tmp_path) == pages
    assert again.sent == []


def test_an_old_revision_of_a_later_season_is_never_asked(tmp_path):
    wiki = FakeHistory({})

    with pytest.raises(ForbiddenTitleError):
        collect_before([("2021 Tour de France", date(2021, 6, 26))], client(wiki), tmp_path)

    assert wiki.sent == []


def test_a_revision_of_the_test_season_is_asked_only_when_that_season_is_asked_for(tmp_path):
    wiki = FakeHistory({"2021 Tour de France": (9, "before")})
    wanted = [("2021 Tour de France", date(2021, 6, 26))]

    pages = collect_before(wanted, client(wiki), tmp_path, seasons=TEST_SEASON_PAGES)

    assert pages[wanted[0]].text == "before"
    with pytest.raises(ForbiddenTitleError):
        collect_before(
            [("2015 Tour de France", date(2015, 7, 4))],
            client(wiki),
            tmp_path,
            seasons=TEST_SEASON_PAGES,
        )


def races(**seasons_and_tiers):
    return pl.DataFrame(
        [
            {"edition_id": edition, "year": year, "tier": tier, "start_date": date(year, 7, 1)}
            for edition, (year, tier) in seasons_and_tiers.items()
        ]
    )


def types(editions, stages=40):
    return pl.DataFrame(
        [
            {
                "edition_id": edition,
                "listed_index": index,
                "stage_label": str(index + 1),
                "terrain": "flat",
                "page": f"page of {edition}",
                "revision": 1,
            }
            for edition in editions
            for index in range(stages)
        ]
    )


def test_the_sample_is_drawn_from_first_tier_stages_of_2015_to_2019():
    editions = races(
        a=(2015, "first"),
        b=(2019, "first"),
        c=(2014, "first"),
        d=(2016, "second"),
        e=(2020, "first"),
    )
    rows = types(["e", "d", "c", "b", "a"])

    sample = sample_stages(rows, editions)

    assert sample.height == 50
    assert set(sample["edition_id"]) == {"a", "b"}
    assert sample.select("edition_id", "listed_index").is_unique().all()
    assert sample.equals(sample.sort("edition_id", "listed_index"))
    assert sample.equals(sample_stages(rows.reverse(), editions))
    assert sample["start_date"].to_list()[0] == date(2015, 7, 1)


def test_each_stage_is_same_changed_or_counted_apart():
    sample = sample_stages(types(["a", "b"], stages=3), races(a=(2015, "first"), b=(2016, "first")))
    old = table(COURSE, "| 1 || a || b || || Flat ||", "| 2 || a || b || || Mountain ||")
    before = {("page of a", date(2015, 7, 1)): Page("page of a", 9, old)}

    compared = compare(sample, before | {("page of b", date(2016, 7, 1)): None})

    assert compared["outcome"].to_list() == [
        "same",
        "changed",
        "no type",
        "no revision",
        "no revision",
        "no revision",
    ]
    assert compared["before"].to_list()[:3] == ["flat", "mountain", None]
    assert compared["old_revision"].to_list()[:4] == [9, 9, 9, None]


@pytest.mark.parametrize(
    ("same", "changed", "found"),
    [
        (38, 2, "kept"),
        (47, 3, "back to scoping"),
        (28, 1, "too few compared"),
    ],
)
def test_the_verdict_needs_30_stages_and_at_most_5_percent_of_changes(same, changed, found):
    outcomes = ["same"] * same + ["changed"] * changed + ["no type"] * 4

    assert verdict(outcomes) == found


def test_the_report_counts_the_stages_and_names_those_that_changed():
    sample = sample_stages(types(["a"], stages=2), races(a=(2015, "first")))
    old = table(COURSE, "| 1 || a || b || || Flat ||", "| 2 || a || b || || Mountain ||")
    compared = compare(sample, {("page of a", date(2015, 7, 1)): Page("page of a", 9, old)})

    report = render(compared, agreeing=2, drawn_from=(40, 41))

    assert "2 stages compared, 1 changed (50.0%)" in report
    assert "| a | 2 | flat | mountain | 9 | 1 |" in report
    assert "CC BY-SA" in report
    assert "40 of the 41 stages the sample is drawn from" in report


def test_the_reader_is_checked_on_the_revisions_the_table_was_read_from(tmp_path):
    sample = sample_stages(types(["a"], stages=3), races(a=(2015, "first")))
    page = table(COURSE, "| 1 || a || b || || Flat || x", "| 2 || a || b || || Hilly || y")
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "1.wiki").write_text(page, encoding="utf-8")

    assert agreement_today(sample, tmp_path) == 1


def finishes(*rows):
    names = ("finish_id", "edition_id", "stage_order", "listed_index", "terrain", "terrain_source")
    return pl.DataFrame([dict(zip(names, row, strict=True)) for row in rows])


def stages_of_2019():
    editions = races(a=(2019, "first"), b=(2019, "second"), c=(2018, "first"))
    ran = finishes(
        ("a-01", "a", 1, 0, "flat", "stage list"),
        ("a-02", "a", 2, 1, "flat", "stage list"),
        ("a-03", "a", 3, 2, "flat", "stage list"),
        ("b-02", "b", 2, None, "itt", "discipline"),
        ("b-03", "b", 3, None, None, "none"),
        ("c-02", "c", 2, 1, "flat", "stage list"),
    )
    return judging_stages(ran, editions, types(["a", "c"], stages=3))


def test_the_stages_that_judge_are_the_classed_later_stages_of_2019():
    stages = stages_of_2019()

    assert stages["finish_id"].to_list() == ["a-02", "a-03", "b-02"]
    assert stages["tier"].to_list() == ["first", "first", "second"]
    assert stages["page"].to_list() == ["page of a", "page of a", None]


def test_a_type_is_confirmed_by_the_old_revision_or_comes_from_the_file():
    old = table(COURSE, "| 2 || a || b || || Flat ||", "| 3 || a || b || || Hilly ||")

    found = confirm(stages_of_2019(), {("page of a", date(2019, 7, 1)): Page("page of a", 9, old)})

    assert found["finish_id"].to_list() == ["a-02", "a-03", "b-02"]
    assert found["outcome"].to_list() == ["same", "changed", "from the file"]
    assert found["confirmed"].to_list() == [True, False, True]


def test_the_report_of_2019_counts_each_tier():
    old = table(COURSE, "| 2 || a || b || || Flat ||", "| 3 || a || b || || Hilly ||")
    found = confirm(stages_of_2019(), {("page of a", date(2019, 7, 1)): Page("page of a", 9, old)})

    report = render_2019(found)

    assert "| first | 2 | 1 | 0 | 1 | 0 | 0 |" in report
    assert "| second | 1 | 1 | 1 | 0 | 0 | 0 |" in report
    assert "| a-03 | flat | hilly | 9 |" in report
    assert "CC BY-SA" in report


def stages_before_2019():
    editions = races(a=(2010, "first"), b=(2018, "second"), c=(2019, "first"), d=(2012, "first"))
    editions = editions.with_columns(
        start_date=pl.when(pl.col("edition_id") != "d").then("start_date")
    )
    ran = finishes(
        ("a-01", "a", 1, 0, "flat", "stage list"),
        ("a-02", "a", 2, 1, "flat", "stage list"),
        ("b-01", "b", 1, None, "itt", "discipline"),
        ("b-02", "b", 2, 1, "flat", "stage list"),
        ("c-01", "c", 1, 0, "flat", "stage list"),
        ("d-01", "d", 1, 0, "flat", "stage list"),
    )
    return earlier_stages(ran, editions, types(["a", "b", "c", "d"], stages=3))


def test_every_listed_stage_of_a_dated_edition_of_2010_to_2018_is_compared():
    stages = stages_before_2019()

    assert stages["finish_id"].to_list() == ["a-01", "a-02", "b-02"]
    assert stages["start_date"].to_list()[0] == date(2010, 7, 1)
    assert stages["page"].to_list() == ["page of a", "page of a", "page of b"]


def test_the_report_of_the_earlier_seasons_counts_each_season():
    old = table(COURSE, "| 1 || a || b || || Flat ||", "| 2 || a || b || || Hilly ||")
    before = {
        ("page of a", date(2010, 7, 1)): Page("page of a", 9, old),
        ("page of b", date(2018, 7, 1)): None,
    }

    report = render_earlier(confirm(stages_before_2019(), before), agreeing=3)

    assert "| 2010 | first | 2 | 1 | 1 | 0 | 0 |" in report
    assert "| 2018 | second | 1 | 0 | 0 | 0 | 1 |" in report
    assert "1 of the 2 stages compared changed (50.0%)" in report
    assert "3 of the 3 stages" in report
    assert "CC BY-SA" in report
