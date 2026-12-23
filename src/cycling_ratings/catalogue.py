"""The stages the game can offer, and what its page is sent: their list, then one race.

The rules are in docs/decisions.md, "Every stage of the grand tours". They choose what is shown; a
result is read only to tell whether it is whole and its winner had a forecast.
"""

from bisect import bisect_left

import polars as pl

from cycling_ratings.evaluate import DRAWS, TOP
from cycling_ratings.game import SHOWCASE, TERRAINS, complete_gaps, game, lending

# the only finishes of 2012 that pass the other rules are five stages of one Vuelta
FIRST_SEASON = 2013
FEWEST_LENDERS = 10
# "la-vuelta-ciclista-a-espana" holds "vuelta" too
TOURS = {"tour-de-france": "tour", "giro-d-italia": "giro", "vuelta": "vuelta"}


def _lender_ends(road: pl.DataFrame, riders: pl.DataFrame) -> dict[str, list]:
    """By terrain, the day each finish that can lend its gaps was over."""
    rows = riders.join(road, on="finish_id", how="semi").sort("finish_id")
    whole = [
        finish["finish_id"][0]
        for finish in rows.partition_by("finish_id")
        if complete_gaps(finish) is not None
    ]
    lent = road.filter(pl.col("finish_id").is_in(whole)).sort("end_date")
    return {
        terrain: part["end_date"].to_list()
        for (terrain,), part in lent.partition_by("terrain", as_dict=True).items()
    }


def _whole_results(riders: pl.DataFrame) -> set[str]:
    """The finishes whose first ten are all there, with their gaps, behind a forecast winner."""
    top = (
        riders.filter(pl.col("place").is_not_null())
        .sort("finish_id", "place", "rider_id")
        .group_by("finish_id", maintain_order=True)
        .head(TOP)
        .group_by("finish_id")
        .agg("place", read=(pl.col("gap_status") == "ok").all(), winner=pl.col("p_win").first())
    )
    return {
        row["finish_id"]
        for row in top.iter_rows(named=True)
        if row["place"] == list(range(1, TOP + 1)) and row["read"] and row["winner"] is not None
    }


def playable(finishes: pl.DataFrame, riders: pl.DataFrame) -> list[str]:
    """The finishes the game can offer, in the order of their races."""
    road = lending(finishes).filter(pl.col("terrain").is_in(TERRAINS))
    ends = _lender_ends(road, riders)
    whole = _whole_results(riders)
    raced = road.filter(pl.col("season") >= FIRST_SEASON).sort(
        "start_date", "edition_id", "stage_order"
    )
    return [
        row["finish_id"]
        for row in raced.iter_rows(named=True)
        if row["finish_id"] in whole
        and bisect_left(ends.get(row["terrain"], []), row["start_date"]) >= FEWEST_LENDERS
    ]


def editions(finishes: pl.DataFrame, riders: pl.DataFrame, places: pl.DataFrame) -> list[dict]:
    """Every stage of each grand tour, the oldest first; a stage that can be played has an `id`."""
    offered = finishes.filter(pl.col("finish_id").is_in(playable(finishes, riders))).select(
        "edition_id", "stage", "finish_id", "terrain", "field_size"
    )
    rows = places.join(offered, on=["edition_id", "stage"], how="left").sort(
        "day", "edition_id", "stage"
    )
    said = []
    for part in rows.partition_by("edition_id", maintain_order=True):
        edition_id = part["edition_id"][0]
        stages = []
        for row in part.iter_rows(named=True):
            stage = {
                "stage": row["stage"],
                "day": row["day"].isoformat(),
                "start": [row["start"], row["start_fr"]],
                "finish": [row["finish"], row["finish_fr"]],
            }
            if row["finish_id"] is not None:
                stage |= {
                    "id": row["finish_id"],
                    "terrain": row["terrain"],
                    "riders": row["field_size"],
                }
            stages.append(stage)
        tour = next(kind for name, kind in TOURS.items() if name in edition_id)
        said.append({"tour": tour, "season": int(edition_id[:4]), "stages": stages})
    return said


def _request(asked: object) -> tuple[int, str | None]:
    """The turn and the stage of a request of the page, as far as they can be read."""
    match asked:
        case {"turn": int(turn), "stage": str(stage)}:
            return turn, stage
        case {"turn": int(turn)}:
            return turn, None
        case _:
            return 0, None


def said(
    tables: tuple[pl.DataFrame, pl.DataFrame],
    editions: list[dict],
    seed: int,
    language: str,
    asked: object,
    address: str,
) -> dict:
    """What the page of the game is sent: the stages, and the race it asks for, if any.

    `asked` is the request of the page, `address` the stage named in the address of the visit,
    read when the page asks for nothing. No result leaves the server before its race does.
    """
    turn, stage = (0, address) if asked is None else _request(asked)
    offered = any(stage == listed.get("id") for part in editions for listed in part["stages"])
    return {
        "language": language,
        "seed": seed,
        "draws": DRAWS,
        "editions": editions,
        "showcase": list(SHOWCASE),
        "turn": turn,
        "game": game(*tables, stage, seed) if stage and offered else None,
    }
