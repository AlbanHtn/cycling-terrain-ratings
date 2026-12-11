"""What was fixed before 2019 is computed, and before 2021 is read: a run that would use anything
else stops.

The rules are in docs/decisions.md, "What is fixed before 2019 is computed" and "What is fixed
before 2021 is read".
"""

import hashlib
from collections.abc import Sequence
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
# the run of the test season: the retained model, the ablation and the reference
TESTED = (*ALWAYS, "plackett_luce")
# last season: classes of every finish from 2010 to it
CLASS_DIGESTS = {
    2019: "6baaabbb17ffe07b95bd9e2dcb0966e2742483a73e71bb3a6eff7359e9a2e9f4",
    2020: "feca0c27e72941c1bd6f02ff1bbcbffca5b0806b7691d4a1cc5f057a3ee8dbb9",
}
CODE_FILES = (
    "ratings/plackett_luce.py",
    "ratings/elo.py",
    "ratings/points.py",
    "forecasts.py",
    "evaluate.py",
    "ingest/wikitext.py",
)
CODE_SHA256 = "9a44a8a2e8d082179c6bf435fd96e58c2b9b31f8579836e96c32cc5c04a720c0"
# what is taken from Wikipedia for 2021 before the test: see "How the 2021 pages are taken"
PAGES_2021_FILES = (
    "terrain/editions_2021.csv",
    "terrain/stage_types_announced_2021.csv",
    "terrain/stage_types_before_start_2021.csv",
    "src/cycling_ratings/ingest/wikipedia_revisions_2021.csv",
    "src/cycling_ratings/ingest/wikipedia_revisions_before_start_2021.csv",
)
PAGES_2021_SHA256 = "75293115ede2815062314468a89e3968e8fa2def011d5f59277757ee7f20ab4b"


class FrozenChoiceError(Exception):
    """Something fixed before 2019 is no longer what it was."""


def classes_digest(path: Path, last_season: int) -> str:
    """SHA-256 of the terrain class of every finish of the editions up to a season."""
    seasons = range(SPLIT_SEASONS["warmup"].start, last_season + 1)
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


def code_digest(paths: Sequence[Path] | None = None) -> str:
    """SHA-256 of the code that forecasts and scores, whatever its line endings."""
    package = Path(__file__).parent
    paths = paths or [package / name for name in CODE_FILES]
    text = "".join(path.read_bytes().decode().replace("\r\n", "\n") for path in paths)
    return hashlib.sha256(text.encode()).hexdigest()


def check_inputs(
    path: Path,
    expected: dict[int, str] = CLASS_DIGESTS,
    code: str = CODE_SHA256,
    pages_2021: str = PAGES_2021_SHA256,
) -> None:
    if (SETTING, TERRAIN_SETTING) != SETTINGS:
        raise FrozenChoiceError(f"a setting of an Elo changed: {SETTING}, {TERRAIN_SETTING}")
    if plackett_luce.SETTING != PLACKETT_LUCE:
        raise FrozenChoiceError(f"the setting of Plackett-Luce changed: {plackett_luce.SETTING}")
    for last_season, digest in expected.items():
        found = classes_digest(path, last_season)
        if found != digest:
            raise FrozenChoiceError(f"a terrain class up to {last_season} changed: digest {found}")
    found = code_digest()
    if found != code:
        raise FrozenChoiceError(f"the code of the models changed: digest {found}")
    found = code_digest([Path(name) for name in PAGES_2021_FILES])
    if found != pages_2021:
        raise FrozenChoiceError(f"the pages or tables taken for 2021 changed: digest {found}")


def check_numbers(
    numbers: dict[str, tuple[float, float]], required: Sequence[str] = ALWAYS
) -> None:
    """The required models are always checked; another one when it is scored."""
    for name in numbers:
        if name not in NUMBERS:
            raise FrozenChoiceError(f"numbers of {name} are not fixed")
    for name, expected in NUMBERS.items():
        found = numbers.get(name)
        if found is None and name not in required:
            continue
        if found is None or tuple(round(value, 3) for value in found) != expected:
            raise FrozenChoiceError(f"numbers of {name}: {found}, fixed at {expected}")
