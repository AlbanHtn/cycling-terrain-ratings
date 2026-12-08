"""Names of riders and races, as the results file and Wikipedia write them."""

import re
import unicodedata

UNFOLDED = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ł": "l"})


def name_words(name: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", name)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    return frozenset(re.findall(r"[^\W\d_]+", folded.translate(UNFOLDED)))


def names_match(one: str, other: str) -> bool:
    shorter, longer = sorted((name_words(one), name_words(other)), key=len)
    return shorter == longer or (len(shorter) >= 2 and shorter <= longer)
