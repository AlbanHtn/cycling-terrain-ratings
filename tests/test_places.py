"""Where each stage starts and ends: what is read on a page, and the file published with the app."""

from datetime import date
from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.course import load
from cycling_ratings.game import GRAND_TOURS, SHOWCASE
from cycling_ratings.places import read_places, shown_names, stage_places

ROOT = Path(__file__).resolve().parents[1]
HEADER = "! Stage !! Date !! Course !! Distance"


def table(*rows, header=HEADER):
    lines = ['{| class="wikitable"', "|-", header]
    for row in rows:
        lines += ["|-", "| " + " || ".join(row)]
    return "\n".join([*lines, "|}"])


def read(course):
    _, start, finish = stage_places(table(("1", "4 July", course, "1 km")), 2019)["1"]
    return start, finish


@pytest.fixture(scope="module")
def places():
    return read_places(ROOT / "app/data/places.csv")


@pytest.mark.parametrize(
    ("course", "found"),
    [
        ("[[Nice]] to [[Gap, Hautes-Alpes|Gap]]", ("Nice", "Gap")),
        (
            "[[Saint-Girons]]&nbsp;– [[Bagnères-de-Bigorre]]",
            ("Saint-Girons", "Bagnères-de-Bigorre"),
        ),
        ("Arnhem (Netherlands) - Nijmegen", ("Arnhem (Netherlands)", "Nijmegen")),
        ("Liège– [[Longwy]]", ("Liège", "Longwy")),
        ("Modane to La Toussuire – Les Sybelles", ("Modane", "La Toussuire – Les Sybelles")),
        ("[[Marseille]]", ("Marseille", "Marseille")),
        ("Porto-Vecchio", ("Porto-Vecchio", "Porto-Vecchio")),
    ],
    ids=[
        "to",
        "dash",
        "hyphen",
        "dash after the start",
        "to before a dash",
        "one place",
        "hyphenated name",
    ],
)
def test_a_course_is_read_as_a_start_and_a_finish(course, found):
    assert read(course) == found


@pytest.mark.parametrize(
    ("template", "found"),
    [
        ("{{ill|Puerto de La Cubilla|es|lt=La Cubilla}}", "La Cubilla"),
        ("{{ill|Gredos|es|Plataforma de Gredos}}", "Gredos"),
        ("{{Interlanguage link|Gredos|es}}", "Gredos"),
    ],
)
def test_a_link_to_another_language_is_read_as_its_text(template, found):
    assert read(f"Ávila to {template}") == ("Ávila", found)


def test_the_stages_of_the_longest_table_are_read_by_their_number_and_day():
    short = table(("1", "1 May", "Here to There", ""))
    stages = table(
        ("[[#Stage 1|1]]", "4 July", "Nice to Gap", ""),
        ("", "5 July", "''Rest day''", ""),
        ("2a", "6 July", "Gap to Pau", ""),
        ("Total", "Total", "Total", ""),
        header=HEADER.replace("Course", "Route"),
    )

    assert stage_places(f"{short}\n{stages}", 2019) == {
        "1": (date(2019, 7, 4), "Nice", "Gap"),
        "2a": (date(2019, 7, 6), "Gap", "Pau"),
    }


def test_a_page_without_a_table_of_stages_is_refused():
    with pytest.raises(ValueError, match="stage table"):
        stage_places("Nothing here", 2019)


@pytest.mark.parametrize(
    ("found", "shown"),
    [
        ("Harrogate (United Kingdom)", ("Harrogate", "Harrogate")),
        ("Cumbres Verdes, La Zubia", ("Cumbres Verdes", "Cumbres Verdes")),
        ("Ortisei/St. Ulrich", ("Ortisei", "Ortisei")),
        ("Méribel (Col de la Loze)", ("Col de la Loze", "Col de la Loze")),
        ("London (United Kingdom)", ("London", "Londres")),
        ("Antwerp", ("Antwerp", "Anvers")),
        ("Brussels-Atomium (Belgium)", ("Brussels-Atomium", "Bruxelles-Atomium")),
        ("Valencia", ("Valencia", "Valencia")),
    ],
)
def test_a_place_is_shown_by_its_short_name_in_both_languages(found, shown):
    assert shown_names(found) == shown


def test_every_stage_of_the_grand_tours_shown_has_a_day_and_two_places(places):
    sizes = dict(places.group_by("edition_id").len().iter_rows())

    assert len(sizes) == 24
    assert sizes.pop("2020-la-vuelta-ciclista-a-espana") == 18
    assert set(sizes.values()) == {21}
    assert places.null_count().sum_horizontal().item() == 0
    assert places["day"].dt.year().max() == 2020


def test_every_finish_of_the_grand_tours_finds_its_places(places):
    finishes, _ = load(ROOT / "app/data")
    played = finishes.filter(pl.col("race").is_in(GRAND_TOURS), pl.col("season") >= 2013)
    found = played.join(places, on=["edition_id", "stage"], how="left")

    assert found.height == played.height
    assert found["day"].null_count() == 0
    assert found.filter(~pl.col("day").is_between("start_date", "end_date")).is_empty()


def test_the_three_stages_of_the_home_screen_are_where_the_game_says(places):
    finishes, _ = load(ROOT / "app/data")
    rows = (
        finishes.filter(pl.col("finish_id").is_in(list(SHOWCASE)))
        .join(places, on=["edition_id", "stage"])
        .sort("day", descending=True)
    )

    assert rows.select("day", "finish").rows() == [
        (date(2019, 7, 20), "Col du Tourmalet"),
        (date(2019, 7, 17), "Toulouse"),
        (date(2019, 7, 13), "Saint-Étienne"),
    ]


def test_no_name_shown_holds_more_than_a_name(places):
    names = pl.concat([places[column] for column in ("start", "start_fr", "finish", "finish_fr")])

    assert not names.filter(names.str.contains(r"[(\[{,/]") | (names.str.len_chars() == 0)).len()
