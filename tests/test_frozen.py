from pathlib import Path

import polars as pl
import pytest

from cycling_ratings import frozen
from cycling_ratings.frozen import (
    NUMBERS,
    TESTED,
    FrozenChoiceError,
    check_inputs,
    check_numbers,
    code_digest,
)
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


def digest(tmp_path, classes, seasons=None, last_season=2019):
    write_tables(tmp_path, classes, seasons)
    return frozen.classes_digest(tmp_path, last_season)


def digests(tmp_path, classes, seasons=None):
    return {season: digest(tmp_path, classes, seasons, season) for season in (2019, 2020)}


def test_the_digest_follows_every_class_up_to_2019(tmp_path):
    first = digest(tmp_path, CLASSES)

    assert digest(tmp_path, dict(reversed(CLASSES.items()))) == first
    assert digest(tmp_path, CLASSES | {"a-02": "hilly"}) != first
    assert digest(tmp_path, CLASSES | {"b-01": None}) != first


def test_the_digest_ignores_the_seasons_after_2019(tmp_path):
    with_2020 = digest(tmp_path, CLASSES | {"c-01": "flat"}, seasons={"c": 2020})

    assert with_2020 == digest(tmp_path, CLASSES)


def test_the_digest_of_2020_follows_its_classes_too(tmp_path):
    seasons = {"c": 2020}
    first = digest(tmp_path, CLASSES | {"c-01": "flat"}, seasons, last_season=2020)

    assert digest(tmp_path, CLASSES | {"c-01": "hilly"}, seasons, last_season=2020) != first
    assert digest(tmp_path, CLASSES | {"c-01": "flat"}, {"c": 2021}, last_season=2020) == digest(
        tmp_path, CLASSES, last_season=2020
    )


def test_a_run_stops_when_a_class_of_2020_has_changed(tmp_path):
    seasons = {"c": 2020}
    expected = digests(tmp_path, CLASSES | {"c-01": "flat"}, seasons)
    check_inputs(tmp_path, expected)

    write_tables(tmp_path, CLASSES | {"c-01": "mountain"}, seasons)

    with pytest.raises(FrozenChoiceError, match="up to 2020"):
        check_inputs(tmp_path, expected)


def test_a_run_stops_when_a_class_has_changed(tmp_path):
    expected = digests(tmp_path, CLASSES)
    check_inputs(tmp_path, expected)

    write_tables(tmp_path, CLASSES | {"a-01": "hilly"})

    with pytest.raises(FrozenChoiceError, match="class"):
        check_inputs(tmp_path, expected)


def test_a_run_stops_when_a_setting_of_an_elo_has_changed(tmp_path, monkeypatch):
    expected = digests(tmp_path, CLASSES)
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
    expected = digests(tmp_path, CLASSES)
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


def test_the_test_season_requires_the_retained_model_and_the_others():
    check_numbers(NUMBERS, required=TESTED)

    without = {name: value for name, value in NUMBERS.items() if name != "plackett_luce"}
    with pytest.raises(FrozenChoiceError, match="plackett_luce"):
        check_numbers(without, required=TESTED)
    with pytest.raises(FrozenChoiceError, match="not fixed"):
        check_numbers(without | {"plackett": NUMBERS["plackett_luce"]}, required=TESTED)


def test_the_code_of_the_models_is_the_one_fixed():
    assert code_digest() == frozen.CODE_SHA256


def test_the_digest_of_the_code_ignores_line_endings_and_follows_its_text(tmp_path):
    unix, windows = tmp_path / "unix.py", tmp_path / "windows.py"
    unix.write_bytes(b"a = 1\nb = 2\n")
    windows.write_bytes(b"a = 1\r\nb = 2\r\n")

    assert code_digest([unix]) == code_digest([windows])
    windows.write_bytes(b"a = 1\r\nb = 3\r\n")
    assert code_digest([unix]) != code_digest([windows])


def test_a_run_stops_when_the_code_of_a_model_has_changed(tmp_path):
    expected = digests(tmp_path, CLASSES)

    with pytest.raises(FrozenChoiceError, match="code"):
        check_inputs(tmp_path, expected, code="0" * 64)


def test_the_2021_pages_read_are_the_ones_fixed():
    assert code_digest([Path(name) for name in frozen.PAGES_2021_FILES]) == frozen.PAGES_2021_SHA256


def test_a_run_stops_when_a_2021_page_or_table_has_changed(tmp_path):
    expected = digests(tmp_path, CLASSES)

    with pytest.raises(FrozenChoiceError, match="2021"):
        check_inputs(tmp_path, expected, pages_2021="0" * 64)
