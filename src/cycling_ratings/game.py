"""The scenarios of the game: orders of finish drawn from the model, at the gaps of real finishes.

The rules are in docs/decisions.md, "The scenarios of the game" and "Gaps lent by the grand tours
only".
"""

from collections import Counter
from collections.abc import Sequence

import numpy as np
import polars as pl
from numpy.typing import ArrayLike

from cycling_ratings.evaluate import DRAWS, TOP
from cycling_ratings.finish_line import surname
from cycling_ratings.forecast_views import field
from cycling_ratings.frozen import NUMBERS

_, TOP10_MULTIPLE = NUMBERS["plackett_luce"]
# no time trial: its riders start one by one
TERRAINS = ("flat", "hilly", "mountain")
FEWEST_CLASSIFIED = 10
# the races played, and those that lend their gaps; the Vuelta has two names in the file
GRAND_TOURS = (
    "Tour de France",
    "Giro d'Italia",
    "Vuelta a España",
    "La Vuelta ciclista a España",
)
# where each stage ends, read on the Wikipedia page of the edition: the tables hold no place name
SHOWCASE = {
    "2019-tour-de-france-13": "Tourmalet",
    "2019-tour-de-france-10": "Toulouse",
    "2019-tour-de-france-07": "Saint-Étienne",
}
# riders the public knows by another name than the surname of the file
KNOWN_AS = {
    "Christopher JENSEN": "Juul-Jensen",
    "Magnus Cort NIELSEN": "Cort",
    "Michael Valgren HUNDAHL": "Valgren",
}
# surnames the file writes otherwise than the public: two where one is in use, a capital lost
USUAL_NAMES = {
    "ABERASTURI IZAGA": "Aberasturi",
    "ACEVEDO CALLE": "Acevedo",
    "AGUIRRE CAIPA": "Aguirre",
    "AMADOR BIKKAZAKOVA": "Amador",
    "AMEZQUETA MORENO": "Amezqueta",
    "ANACONA GOMEZ": "Anacona",
    "ANTON HERNANDEZ": "Anton",
    "ARAMENDIA LORENTE": "Aramendia",
    "ARANBURU DEBA": "Aranburu",
    "ARCAS PEÑA": "Arcas",
    "ARREDONDO MORENO": "Arredondo",
    "ARROYO DURAN": "Arroyo",
    "ASTARLOZA CHAURREAU": "Astarloza",
    "ATAPUMA HURTADO": "Atapuma",
    "AVILA VANEGAS": "Avila",
    "AZANZA SOTO": "Azanza",
    "BAGÜES KALPARSORO": "Bagües",
    "BAK YTTING": "Bak",
    "BARBERO CUESTA": "Barbero",
    "BARCELO ARAGON": "Barcelo",
    "BERNAL GOMEZ": "Bernal",
    "BETANCUR GOMEZ": "Betancur",
    "BILBAO LOPEZ DE ARMENTIA": "Bilbao",
    "BIZKARRA ETXEGIBEL": "Bizkarra",
    "BOASSON-HAGEN": "Boasson Hagen",
    "BOHORQUEZ SANCHEZ": "Bohorquez",
    "BRAVO OIARBIDE": "Bravo",
    "BUITRAGO SANCHEZ": "Buitrago",
    "CABEDO CARDA": "Cabedo",
    "CAICEDO CEPEDA": "Caicedo",
    "CAMAÑO ORTUZAR": "Camaño",
    "CARAPAZ MONTENEGRO": "Carapaz",
    "CARRETERO MILLA": "Carretero",
    "CASTROVIEJO NICOLAS": "Castroviejo",
    "CEPEDA HERNANDEZ": "Cepeda",
    "CEPEDA ORTIZ": "Cepeda",
    "CHALAPUD GOMEZ": "Chalapud",
    "CHAVES RUBIO": "Chaves",
    "COBO ACEBO": "Cobo",
    "CONTADOR VELASCO": "Contador",
    "CONTRERAS PINZON": "Contreras",
    "CUBERO GALVEZ": "Cubero",
    "DE LA CRUZ MELGAREJO": "De la Cruz",
    "DE LA PARTE GONZALEZ": "De la Parte",
    "DE MATTOS ANDRIATO": "Andriato",
    "DOS SANTOS SIMOES OLIVEIRA": "Oliveira",
    "DUARTE AREVALO": "Duarte",
    "ERVITI OLLO": "Erviti",
    "EZQUERRA MUELA": "Ezquerra",
    "FERNANDEZ ANDUJAR": "Fernandez",
    "FERRARI BARCELO": "Ferrari",
    "FLECHA GIANNONI": "Flecha",
    "FLOREZ LOPEZ": "Florez",
    "FRAILE MATARRANZ": "Fraile",
    "G CRADDOCK": "Craddock",
    "GARATE CEPA": "Garate",
    "GARCIA ETXEGIBEL": "Garcia",
    "GARCIA FERNANDEZ": "Garcia",
    "GARCIA SOSA": "Garcia",
    "GAVIRIA RENDON": "Gaviria",
    "GIL MARTINEZ": "Gil",
    "HENAO GOMEZ": "Henao",
    "HENAO MONTOYA": "Henao",
    "HERNANDEZ BLAZQUEZ": "Hernandez",
    "HERRADA LOPEZ": "Herrada",
    "HIGUITA GARCIA": "Higuita",
    "HODEG CHAGUI": "Hodeg",
    "INTXAUSTI ELORRIAGA": "Intxausti",
    "IRIZAR ARAMBURU": "Irizar",
    "ITURRIA SEGUROLA": "Iturria",
    "IZAGIRRE INSAUSTI": "Izagirre",
    "IZAGUIRRE INSAUSTI": "Izagirre",
    "J REIJNEN": "Reijnen",
    "LANDA MEANA": "Landa",
    "LASTRA MARTINEZ": "Lastra",
    "LASTRAS GARCIA": "Lastras",
    "LOBATO DEL VALLE": "Lobato",
    "LOPEZ GARCIA": "Lopez",
    "LOPEZ MORENO": "Lopez",
    "LOPEZ PEREZ": "Lopez",
    "LOSADA ALGUACIL": "Losada",
    "MADRAZO RUIZ": "Madrazo",
    "MARENTES TORRES": "Marentes",
    "MARTINEZ DE ESTEBAN": "Martinez",
    "MARTINEZ POVEDA": "Martinez",
    "MAS BONET": "Mas",
    "MAS NICOLAU": "Mas",
    "MATE MARDONES": "Mate",
    "MC CARTHY": "McCarthy",
    "MCLAY": "McLay",
    "MCNULTY": "McNulty",
    "MINGUEZ AYALA": "Minguez",
    "MOLANO BENAVIDES": "Molano",
    "MOLINA CANET": "Molina",
    "MORENO BAZAN": "Moreno",
    "MORENO FERNANDEZ": "Moreno",
    "NARVAEZ PRADO": "Narvaez",
    "NAVARRO GARCIA": "Navarro",
    "NIEVE ITURRALDE": "Nieve",
    "NOVAL GONZALEZ": "Noval",
    "ORJUELA GUTIERREZ": "Orjuela",
    "OSORIO ARBOLEDA": "Osorio",
    "PANTANO GOMEZ": "Pantano",
    "PARDILLA BELLON": "Pardilla",
    "PARET PEINTRE": "Paret-Peintre",
    "PEDRAZA MORALES": "Pedraza",
    "PEDRERO LOPEZ": "Pedrero",
    "PEREZ MORENO": "Perez",
    "PIEDRA PEREZ": "Piedra",
    "PLAZA MOLINA": "Plaza",
    "PRADES REVERTER": "Prades",
    "QUINTANA ROJAS": "Quintana",
    "QUINTERO NOREÑA": "Quintero",
    "RAMIREZ CHACON": "Ramirez",
    "RESTREPO VALENCIA": "Restrepo",
    "REYES ORTEGA": "Reyes",
    "REYNES MIMO": "Reynes",
    "RIVERA VARGAS": "Rivera",
    "RODRIGUEZ GARAICOECHEA": "Rodriguez",
    "RODRIGUEZ MARTIN": "Rodriguez",
    "RODRIGUEZ OLIVER": "Rodriguez",
    "RODRIGUEZ ORTIZ": "Rodriguez",
    "ROJAS GIL": "Rojas",
    "ROMERO CORREDOR": "Romero",
    "ROSON GARCIA": "Roson",
    "RUBIANO CHAVEZ": "Rubiano",
    "RUBIO HERNANDEZ": "Rubio",
    "RUBIO REYES": "Rubio",
    "S. FOSS": "Foss",
    "SAEZ BENITO": "Saez",
    "SAMITIER SAMITIER": "Samitier",
    "SANCHEZ GIL": "Sanchez",
    "SANCHEZ GONZALEZ": "Sanchez",
    "SARMIENTO TUNARROSA": "Sarmiento",
    "SERPA PEREZ": "Serpa",
    "SERRANO RODRIGUEZ": "Serrano",
    "SIMON CASULLERAS": "Simon",
    "SOLER GIMENEZ": "Soler",
    "SOSA CUERVO": "Sosa",
    "SOTO MARTINEZ": "Soto",
    "SUAZA ARANGO": "Suaza",
    "TEJADA CANACUE": "Tejada",
    "TORRES AGUDELO": "Torres",
    "TORRES BARCELO": "Torres",
    "TORRES MUIÑO": "Torres",
    "TXURRUKA ANSOLA": "Txurruka",
    "URAN URAN": "Uran",
    "URTASUN PEREZ": "Urtasun",
    "VALLS FERRI": "Valls",
    "VALVERDE BELMONTE": "Valverde",
    "VELASCO MURILLO": "Velasco",
    "VENTOSO ALBERDI": "Ventoso",
    "VERDUGO MARCOTEGUI": "Verdugo",
    "VERONA QUINTANILLA": "Verona",
    "VICIOSO ARCOS": "Vicioso",
    "ZANDIO ECHAIDE": "Zandio",
    "ZUBELDIA AGIRRE": "Zubeldia",
}


def scenario_orders(p_win: ArrayLike, draws: int, rng: np.random.Generator) -> np.ndarray:
    """One finishing order per row: the indices of the riders, winner first.

    The winner is drawn with `p_win`, the places behind at the scale of the top 10.
    """
    p_win = np.asarray(p_win, dtype=float)
    if p_win.ndim != 1 or not (np.isfinite(p_win) & (p_win > 0)).all():
        raise ValueError("p_win must be one positive number per rider")
    winners = rng.choice(p_win.size, size=draws, p=p_win / p_win.sum())
    scores = TOP10_MULTIPLE * np.log(p_win) + rng.gumbel(size=(draws, p_win.size))
    scores[np.arange(draws), winners] = np.inf
    return np.argsort(-scores, axis=1)


def complete_gaps(rows: pl.DataFrame) -> list[int] | None:
    """The gaps of one finish in the order of its ranking, or None if one is in doubt."""
    rows = rows.filter(pl.col("place").is_not_null()).sort("place", "rider_id")
    gaps = rows["gap_seconds"].to_list()
    if len(gaps) < FEWEST_CLASSIFIED or not (rows["gap_status"] == "ok").all():
        return None
    return gaps if gaps[0] == 0 and gaps == sorted(gaps) else None


def lending(finishes: pl.DataFrame) -> pl.DataFrame:
    """The finishes that may lend their gaps to a later stage of their terrain."""
    return finishes.filter(pl.col("race").is_in(GRAND_TOURS), pl.col("group") == "later_stage")


def donors(finishes: pl.DataFrame, riders: pl.DataFrame, finish_id: str) -> list[list[int]]:
    """The gaps of every finish that can lend them to `finish_id`, by finish."""
    played = finishes.row(by_predicate=pl.col("finish_id") == finish_id, named=True)
    if (
        played["race"] not in GRAND_TOURS
        or played["group"] != "later_stage"
        or played["terrain"] not in TERRAINS
    ):
        raise ValueError(
            f"{finish_id} is not a road stage of a grand tour with an earlier stage and a terrain"
        )
    earlier = lending(finishes).filter(
        pl.col("terrain") == played["terrain"], pl.col("end_date") < played["start_date"]
    )
    rows = riders.join(earlier, on="finish_id", how="semi").sort("finish_id")
    lent = (complete_gaps(finish) for finish in rows.partition_by("finish_id"))
    return [gaps for gaps in lent if gaps is not None]


def _title(name: str) -> str:
    # a capital stays when none stands before it, so "McNULTY" gives "McNulty"
    return "".join(
        letter.lower() if before.isupper() else letter
        for before, letter in zip(f" {name}", name, strict=False)
    )


def _told_apart(names: list[str]) -> list[str | None]:
    """The shortest start of each first name that tells these riders apart, if one does."""
    given = [
        " ".join(word for word in name.split() if word not in surname(name).split())
        for name in names
    ]
    for length in range(2, max(map(len, given)) + 1):
        starts = [first[:length] for first in given]
        if len(set(starts)) == len(names):
            return [
                first if start == first else f"{start}."
                for first, start in zip(given, starts, strict=True)
            ]
    return [None] * len(names)


def short_names(names: Sequence[str]) -> list[str]:
    """The surname of each rider, with as much of the first name as tells riders apart."""
    short = [
        KNOWN_AS.get(name) or USUAL_NAMES.get(surname(name)) or _title(surname(name))
        for name in names
    ]
    shared = Counter(short)
    said = [
        f"{name[0]}. {surname_said}" if shared[surname_said] > 1 else surname_said
        for name, surname_said in zip(names, short, strict=True)
    ]
    alike = Counter(said)
    for label in [label for label, count in alike.items() if count > 1]:
        riders = [i for i, other in enumerate(said) if other == label]
        for i, told in zip(riders, _told_apart([names[i] for i in riders]), strict=True):
            said[i] = names[i] if told is None else f"{told} {short[i]}"
    return said


def _stretch(gaps: list[int], count: int) -> list[int]:
    return (gaps + gaps[-1:] * count)[:count]


def _real(rows: pl.DataFrame, shorts: list[str], riders: pl.DataFrame, finish_id: str) -> dict:
    # the first ten come from the whole finish: some were not in the field of the forecast
    top = (
        riders.filter(pl.col("finish_id") == finish_id, pl.col("place").is_not_null())
        .sort("place", "rider_id")
        .head(TOP)
    )
    # rows of the finish that were missing from the file and were put back
    restored = int(top["restored"].sum())
    top = top.select(
        "name", "place", gap_seconds=pl.when(pl.col("gap_status") == "ok").then("gap_seconds")
    )
    names = rows["name"].to_list()
    absent = [name for name in top["name"] if name not in names]
    # a rider of the field keeps the name the scenarios give them
    known = dict(zip(absent, short_names(names + absent)[len(names) :], strict=True))
    known |= dict(zip(names, shorts, strict=True))
    top = top.with_columns(short=pl.col("name").replace_strict(known, return_dtype=pl.String))
    return {"places": rows["place"].to_list(), "top": top.to_dicts(), "restored": restored}


def game(
    finishes: pl.DataFrame,
    riders: pl.DataFrame,
    finish_id: str,
    seed: int,
    draws: int = DRAWS,
    shown: int = 200,
) -> dict:
    """What the game shows of a race, in plain values; only `real` reads its result.

    Riders are in the order of their chance to win, and an index is a place in that list. The
    scenarios are the first `shown` draws; podiums and top 10 are counted over all of them.
    """
    lent = donors(finishes, riders, finish_id)
    if not lent:
        raise ValueError(f"no earlier finish can lend its gaps to {finish_id}")
    terrain = finishes.filter(pl.col("finish_id") == finish_id)["terrain"].item()
    rows = field(riders, finish_id)
    rng = np.random.default_rng(seed)
    orders = scenario_orders(rows["p_win"], draws, rng)
    lenders = rng.integers(len(lent), size=shown)
    podium, top10 = (
        np.bincount(orders[:, :places].ravel(), minlength=rows.height).tolist()
        for places in (3, TOP)
    )
    shorts = short_names(rows["name"].to_list())
    said = zip(
        rows["name"],
        shorts,
        rows["team"],
        rows["p_win"],
        podium,
        top10,
        strict=True,
    )
    return {
        "finish_id": finish_id,
        "terrain": terrain,
        "seed": seed,
        "draws": draws,
        "riders": [
            {
                "name": name,
                "short": short,
                "team": team,
                "p_win": round(p_win, 5),
                "podium": on_podium,
                "top10": in_top10,
            }
            for name, short, team, p_win, on_podium, in_top10 in said
        ],
        "scenarios": [
            {"order": order.tolist(), "gaps": _stretch(lent[lender], rows.height)}
            for order, lender in zip(orders[:shown], lenders, strict=True)
        ],
        "real": _real(rows, shorts, riders, finish_id),
    }
