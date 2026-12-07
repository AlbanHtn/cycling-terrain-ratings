import polars as pl
import pytest

from cycling_ratings.ingest.audit import age_reading, normalise_name, rider_matching


@pytest.mark.parametrize(
    ("raw", "normalised"),
    [
        ("José MARTÍN", "jose martin"),
        ("Jose  Martin", "jose martin"),
        ("MARTIN José", "jose martin"),
        ("Søren KRAGH ANDERSEN", "andersen kragh soren"),
        ("Jean-Pierre D'HOORE", "d hoore jean pierre"),
    ],
)
def test_names_are_compared_without_accents_case_punctuation_or_order(raw, normalised):
    frame = pl.DataFrame({"fullname": [raw]})

    assert frame.select(normalise_name()).item() == normalised


def riders(make_results):
    def row(fullname, country, year, age):
        return {"fullname": fullname, "country": country, "year": year, "age": age}

    return make_results(
        row("Anna SMITH", "FRA", 2018, "30"),
        row("Anna SMITH", "FRA", 2019, "31"),
        row("Anna Smith", "FRA", 2018, "30"),
        row("Bob JONES", "FRA", 2018, "25"),
        row("Bob JONES", "GBR", 2018, "40"),
        row("Carl KING", "ESP", 2018, "20"),
        row("Carl KING", "ESP", 2019, "30"),
        row("Dan ROE", "FRA", 2018, "NA"),
        row("José MARTÍN", "ESP", 2018, "28"),
        row("Jose MARTIN", "ESP", 2018, "28"),
    )


def test_rows_without_an_age_cannot_be_matched(make_results):
    matching = rider_matching(riders(make_results))

    assert (matching.rows, matching.usable_rows) == (10, 9)


def test_a_name_in_two_countries_is_ambiguous(make_results):
    matching = rider_matching(riders(make_results))

    assert matching.names == 4
    assert matching.names_in_several_countries == 1


def test_ages_that_cannot_be_the_same_rider_are_ambiguous(make_results):
    matching = rider_matching(riders(make_results))

    assert matching.riders == 5
    assert matching.riders_with_age_spread == 1


def test_ambiguity_is_the_share_of_usable_rows_that_cannot_be_attributed(make_results):
    matching = rider_matching(riders(make_results))

    assert matching.ambiguous_rows == 4
    assert matching.ambiguity_rate == pytest.approx(4 / 9)


def test_spellings_that_normalisation_merges_are_counted(make_results):
    assert rider_matching(riders(make_results)).names_with_variants == 2


def test_the_age_is_read_as_constant_when_it_does_not_follow_the_season(make_results):
    def seasons(name, ages):
        return [
            {"fullname": name, "country": "FRA", "year": 2015 + index, "age": str(age)}
            for index, age in enumerate(ages)
        ]

    frame = make_results(
        *seasons("Anna SMITH", [30, 30, 30]),
        *seasons("Bob JONES", [25, 26, 27]),
        *seasons("Carl KING", [40, 40]),
    )

    reading = age_reading(frame)

    assert reading.pairs == 2
    assert reading.age_constant_share == pytest.approx(0.5)
    assert reading.year_minus_age_constant_share == pytest.approx(0.5)
