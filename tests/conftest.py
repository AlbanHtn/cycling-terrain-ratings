import polars as pl
import pytest

DEFAULT_ROW = {
    "sport": "road",
    "discipline": "Individual Road Race",
    "classification": "1.UWT - 1 day - UCI WorldTour",
    "competition": "Race A",
    "location": "FRA",
    "jr_u23_elite_masters": "Elite",
    "year": 2018,
    "class_code": "1",
    "rank": "1",
    "fullname": "Anna SMITH",
    "last_name": "SMITH",
    "first_name": "Anna",
    "country": "FRA",
    "team": "TEAM A",
    "gender": "M",
    "age": "30",
    "result": "5:00:00",
    "points": "NA",
}


@pytest.fixture
def make_results():
    def build(*rows, **overrides):
        data = [{**DEFAULT_ROW, **overrides, **row} for row in rows]
        return pl.LazyFrame(
            data, schema={name: pl.Int64 if name == "year" else pl.String for name in DEFAULT_ROW}
        )

    return build


@pytest.fixture
def beyond_metadata():
    """A value for every column the audit may not read for 2021, chosen to show in a report."""
    return {
        "location": "2021-07-14",
        "rank": "-1",
        "fullname": "SECRET RIDER",
        "last_name": "SECRET",
        "first_name": "SECRET",
        "country": "SECRET",
        "team": "SECRET",
        "age": "99",
        "result": "LAP",
        "points": "SECRET",
    }
