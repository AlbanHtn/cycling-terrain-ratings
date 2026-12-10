"""What was fixed before 2019 is computed: a run that would use anything else stops.

The rules are in docs/decisions.md, "What is fixed before 2019 is computed".
"""

import hashlib
from pathlib import Path

import polars as pl

from cycling_ratings.ratings import plackett_luce
from cycling_ratings.ratings.elo import SETTING, TERRAIN_SETTING, Setting
from cycling_ratings.splits import SPLIT_SEASONS, load_seasons

SETTINGS = (
    Setting(step=2, places=3, half_life=730),
    Setting(step=2, places=10, half_life=1460, rho=1),
)
PLACKETT_LUCE = plackett_luce.Setting(prior=4, places=10, half_life=5840, rho=0.25)
# theta or beta, then the number of the top 10
NUMBERS = {
    "reference": (0.939, 0.634),
    "elo": (1.836, 0.638),
    "elo_terrain": (1.591, 0.806),
    "plackett_luce": (1.064, 0.801),
}
# fitted before Plackett-Luce existed, and in every run since
ALWAYS = ("reference", "elo", "elo_terrain")
CLASSES_SHA256 = "6baaabbb17ffe07b95bd9e2dcb0966e2742483a73e71bb3a6eff7359e9a2e9f4"


class FrozenChoiceError(Exception):
    """Something fixed before 2019 is no longer what it was."""


def classes_digest(path: Path) -> str:
    """SHA-256 of the terrain class of every finish of the editions up to 2019."""
    seasons = range(SPLIT_SEASONS["warmup"].start, SPLIT_SEASONS["tune"].stop)
    editions = (
        load_seasons(pl.scan_parquet(path / "races.parquet"), seasons)
        .select("edition_id")
        .collect()
    )
    finishes = (
        pl.read_parquet(path / "finishes.parquet", columns=["finish_id", "edition_id", "terrain"])
        .join(editions, on="edition_id", how="semi")
        .sort("finish_id")
    )
    lines = [
        f"{finish_id},{terrain or ''}\n"
        for finish_id, terrain in finishes.select("finish_id", "terrain").iter_rows()
    ]
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def check_inputs(path: Path, expected: str = CLASSES_SHA256) -> None:
    if (SETTING, TERRAIN_SETTING) != SETTINGS:
        raise FrozenChoiceError(f"a setting of an Elo changed: {SETTING}, {TERRAIN_SETTING}")
    if plackett_luce.SETTING != PLACKETT_LUCE:
        raise FrozenChoiceError(f"the setting of Plackett-Luce changed: {plackett_luce.SETTING}")
    found = classes_digest(path)
    if found != expected:
        raise FrozenChoiceError(f"a terrain class up to 2019 changed: digest {found}")


def check_numbers(numbers: dict[str, tuple[float, float]]) -> None:
    """Plackett-Luce is checked when it is scored; the other models always are."""
    for name in numbers:
        if name not in NUMBERS:
            raise FrozenChoiceError(f"numbers of {name} are not fixed")
    for name, expected in NUMBERS.items():
        found = numbers.get(name)
        if found is None and name not in ALWAYS:
            continue
        if found is None or tuple(round(value, 3) for value in found) != expected:
            raise FrozenChoiceError(f"numbers of {name}: {found}, fixed at {expected}")
