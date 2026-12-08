import polars as pl
import pytest

from cycling_ratings.riders import clean_name, identify_riders, names_match, read_aliases


@pytest.mark.parametrize(
    ("file_name", "page_name", "same"),
    [
        ("Alejandro VALVERDE BELMONTE", "Alejandro Valverde", True),
        ("Simon Philip YATES", "Simon Yates", True),
        ("Primoz ROGLIC", "Primož Roglič", True),
        ("Michael MORKOV", "Michael Mørkøv", True),
        ("Adam YATES", "Simon Yates", False),
        ("Luis SANCHEZ", "Sánchez", False),
    ],
)
def test_names_match_on_their_words(file_name, page_name, same):
    assert names_match(file_name, page_name) is same


@pytest.mark.parametrize(
    ("written", "read"),
    [
        (r"Juan Jos\xe9 HAEDO", "Juan José HAEDO"),
        (r"Kristijan \x8aKOBERNE", "Kristijan ŠKOBERNE"),
        ("Rico Dene ROGERS*", "Rico Dene ROGERS"),
        ("Jonathan (Patrick) MCCARTY", "Jonathan MCCARTY"),
    ],
)
def test_escaped_letters_and_notes_are_removed_from_names(written, read):
    assert clean_name(written) == read


def rows(*values):
    return pl.DataFrame(
        values,
        schema={"fullname": pl.String, "country": pl.String, "age": pl.String},
        orient="row",
    )


def ids(frame, aliases=None):
    return identify_riders(frame, aliases or {})[0]["rider_id"].to_list()


def test_the_spellings_of_a_name_are_one_rider():
    found = ids(
        rows(
            (r"S\xe9bastien MINARD", "FRA", "30"),
            ("MINARD Sebastien", "FRA", "30"),
            ("Sébastien Minard", "FRA", "30"),
        )
    )

    assert len(set(found)) == 1


def test_a_name_in_two_countries_is_two_riders():
    found = ids(rows(("Ben KING", "USA", "30"), ("Ben KING", "AUS", "30")))

    assert len(set(found)) == 2


def test_ages_more_than_a_year_apart_are_two_riders():
    found = ids(
        rows(
            ("Jacob MADSEN", "DEN", "21"),
            ("Jacob MADSEN", "DEN", "22"),
            ("Jacob MADSEN", "DEN", "32"),
        )
    )

    assert found[0] == found[1] != found[2]


def test_a_row_without_an_age_joins_the_only_rider_of_its_name():
    found = ids(rows(("Ann ALPHA", "FRA", "30"), ("Ann ALPHA", "FRA", "NA")))

    assert found[0] == found[1]


def test_a_row_without_an_age_stays_unknown_between_two_riders():
    found = ids(
        rows(("Ann ALPHA", "FRA", "21"), ("Ann ALPHA", "FRA", "32"), ("Ann ALPHA", "FRA", "NA"))
    )

    assert found[2] is None


def test_an_alias_joins_two_names_in_its_country_only(tmp_path):
    table = tmp_path / "aliases.csv"
    table.write_text("country,variant,name\nDEN,Chris JUUL JENSEN,Chris JENSEN\n", encoding="utf-8")

    found = ids(
        rows(
            ("Chris JENSEN", "DEN", "30"),
            ("Chris JUUL JENSEN", "DEN", "30"),
            ("Chris JUUL JENSEN", "NOR", "30"),
        ),
        read_aliases(table),
    )

    assert found[0] == found[1] != found[2]


def test_each_rider_gets_a_name_a_country_and_a_birth_year():
    riders = identify_riders(
        rows(
            (r"Jos\xe9 HAEDO", "ARG", "40"),
            (r"Jos\xe9 HAEDO", "ARG", "40"),
            ("Jose HAEDO", "ARG", "41"),
        ),
        {},
    )[1]

    assert riders.to_dicts() == [
        {"rider_id": "haedo-jose-arg", "name": "José HAEDO", "country": "ARG", "birth_year": 1981}
    ]


def test_the_aliases_of_the_project_never_point_to_another_alias():
    aliases = read_aliases()

    assert aliases
    assert not {(country, name) for (country, _), name in aliases.items()} & set(aliases)
