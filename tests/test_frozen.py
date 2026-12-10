import polars as pl
import pytest

from cycling_ratings import frozen
from cycling_ratings.frozen import NUMBERS, FrozenChoiceError, check_inputs, check_numbers
from cycling_ratings.ratings.elo import Setting
from cycling_ratings.ratings.plackett_luce import Setting as PlackettLuceSetting


def write_tables(path, classes, seasons=None):
    editions = [finish.rsplit("-", 1)[0] for finish in classes]
    seasons = seasons or {}
    pl.DataFrame(
        {
            "edition_id": sorted(set(editions)),
            "year": [seasons.get(edition, 2019) for edition in sorted(set(editions))],
        }
    ).write_parquet(path / "races.parquet")
    pl.DataFrame(
        {"finish_id": list(classes), "edition_id": editions, "terrain": list(classes.values())},
        schema={"finish_id": pl.String, "edition_id": pl.String, "terrain": pl.String},
    ).write_parquet(path / "finishes.parquet")


CLASSES = {"a-01": "flat", "a-02": None, "b-01": "itt"}


def digest(tmp_path, classes, seasons=None):
    write_tables(tmp_path, classes, seasons)
    return frozen.classes_digest(tmp_path)


def test_the_digest_follows_every_class_up_to_2019(tmp_path):
    first = digest(tmp_path, CLASSES)

    assert digest(tmp_path, dict(reversed(CLASSES.items()))) == first
    assert digest(tmp_path, CLASSES | {"a-02": "hilly"}) != first
    assert digest(tmp_path, CLASSES | {"b-01": None}) != first


def test_the_digest_ignores_the_seasons_after_2019(tmp_path):
    with_2020 = digest(tmp_path, CLASSES | {"c-01": "flat"}, seasons={"c": 2020})

    assert with_2020 == digest(tmp_path, CLASSES)


def test_a_run_stops_when_a_class_has_changed(tmp_path):
    expected = digest(tmp_path, CLASSES)
    check_inputs(tmp_path, expected)

    write_tables(tmp_path, CLASSES | {"a-01": "hilly"})

    with pytest.raises(FrozenChoiceError, match="class"):
        check_inputs(tmp_path, expected)


def test_a_run_stops_when_a_setting_of_an_elo_has_changed(tmp_path, monkeypatch):
    expected = digest(tmp_path, CLASSES)
    monkeypatch.setattr(frozen, "TERRAIN_SETTING", Setting(step=2, places=3, rho=1))

    with pytest.raises(FrozenChoiceError, match="setting"):
        check_inputs(tmp_path, expected)


def test_the_numbers_are_compared_to_three_decimals():
    check_numbers({name: (first + 0.0004, second) for name, (first, second) in NUMBERS.items()})

    with pytest.raises(FrozenChoiceError, match="elo_terrain"):
        check_numbers(NUMBERS | {"elo_terrain": (1.593, 0.806)})
    with pytest.raises(FrozenChoiceError, match="reference"):
        check_numbers({name: value for name, value in NUMBERS.items() if name != "reference"})


def test_a_run_stops_when_the_setting_of_plackett_luce_has_changed(tmp_path, monkeypatch):
    expected = digest(tmp_path, CLASSES)
    monkeypatch.setattr(frozen, "PLACKETT_LUCE", PlackettLuceSetting(prior=1, places=10, rho=0.25))

    with pytest.raises(FrozenChoiceError, match="Plackett-Luce"):
        check_inputs(tmp_path, expected)


def test_the_numbers_of_plackett_luce_are_checked_when_it_is_scored():
    elos = {name: value for name, value in NUMBERS.items() if name != "plackett_luce"}
    beta, second = NUMBERS["plackett_luce"]

    check_numbers(elos)
    with pytest.raises(FrozenChoiceError, match="plackett_luce"):
        check_numbers(elos | {"plackett_luce": (beta + 0.002, second)})


def test_a_model_scored_without_fixed_numbers_stops_the_run():
    with pytest.raises(FrozenChoiceError, match="not fixed"):
        check_numbers(NUMBERS | {"another": (1.0, 1.0)})
