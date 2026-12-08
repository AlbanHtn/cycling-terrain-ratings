"""Who is who: the names the results file and Wikipedia write, and the riders behind them.

The file has no rider identifier. A rider is a name and a country; two ages more than a year apart
under the same name are two riders.
"""

import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

import polars as pl

ALIASES_PATH = Path(__file__).with_name("rider_aliases.csv")
UNFOLDED = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ł": "l"})
# `age` is the age at the extraction of the file, not at the race.
EXTRACTION_YEAR = 2021


def unescape(text: str) -> str:
    """Some letters of the file are written as their code, like \\xe9."""
    return re.sub(
        r"\\x([0-9a-fA-F]{2})", lambda code: bytes([int(code[1], 16)]).decode("cp1252"), text
    )


def clean_name(name: str) -> str:
    return " ".join(re.sub(r"\([^)]*\)|\*", " ", unescape(name)).split())


def folded_words(name: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", name)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    return re.findall(r"[^\W\d_]+", folded.translate(UNFOLDED))


def name_words(name: str) -> frozenset[str]:
    return frozenset(folded_words(name))


def names_match(one: str, other: str) -> bool:
    shorter, longer = sorted((name_words(one), name_words(other)), key=len)
    return shorter == longer or (len(shorter) >= 2 and shorter <= longer)


def _key(name: str) -> str:
    return " ".join(sorted(name_words(clean_name(name))))


def read_aliases(path: Path = ALIASES_PATH) -> dict[tuple[str, str], str]:
    """Names to read as another one, each in one country."""
    with path.open(encoding="utf-8", newline="") as stream:
        return {
            (row["country"], _key(row["variant"])): _key(row["name"])
            for row in csv.DictReader(stream)
        }


def _age_groups(ages: set[int]) -> list[range]:
    groups: list[range] = []
    for age in sorted(ages):
        if not groups or age not in groups[-1]:
            groups.append(range(age, age + 2))
    return groups


def _most_common(values: list):
    counts = Counter(values)
    return min(counts, key=lambda value: (-counts[value], value))


def identify_riders(
    rows: pl.DataFrame, aliases: dict[tuple[str, str], str]
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The rows with a `rider_id`, null where no rider can be chosen, and one row per rider."""
    names = rows["fullname"].to_list()
    countries = rows["country"].to_list()
    ages = rows["age"].cast(pl.Int64, strict=False).to_list()
    keys = {name: _key(name) for name in set(names)}

    members: dict[tuple[str, str], list[int]] = {}
    for index, (name, country) in enumerate(zip(names, countries, strict=True)):
        key = aliases.get((country, keys[name]), keys[name])
        members.setdefault((country, key), []).append(index)

    ids: list[str | None] = [None] * rows.height
    riders = []
    for (country, key), indexes in sorted(members.items()):
        groups = _age_groups({ages[i] for i in indexes if ages[i] is not None}) or [None]
        for group in groups:
            own = [i for i in indexes if len(groups) == 1 or ages[i] in group]
            known = [ages[i] for i in own if ages[i] is not None]
            birth_year = EXTRACTION_YEAR - _most_common(known) if known else None
            parts = [*key.split(), country.lower()]
            if len(groups) > 1:
                parts.append(str(birth_year))
            rider_id = "-".join(parts)
            for i in own:
                ids[i] = rider_id
            riders.append(
                {
                    "rider_id": rider_id,
                    "name": _most_common([clean_name(names[i]) for i in own]),
                    "country": country,
                    "birth_year": birth_year,
                }
            )
    return (
        rows.with_columns(pl.Series("rider_id", ids, dtype=pl.String)),
        pl.DataFrame(
            riders,
            schema={
                "rider_id": pl.String,
                "name": pl.String,
                "country": pl.String,
                "birth_year": pl.Int64,
            },
        ),
    )
