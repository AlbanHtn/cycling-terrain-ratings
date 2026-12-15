"""From the results file and the Wikipedia pages to the staging tables.

A finish is a one-day race or a stage. What is kept and what is left out is decided in
docs/decisions.md, "What the staging tables keep".
"""

from collections import Counter
from dataclasses import dataclass

import polars as pl

from cycling_ratings.ingest.audit import race_kind
from cycling_ratings.ingest.editions import dates_by_season_pages, edition_dates, edition_titles
from cycling_ratings.ingest.wikipedia import Page
from cycling_ratings.ingest.wikitext import Stage, stage_list, stage_number, stage_results
from cycling_ratings.riders import clean_name, folded_words, identify_riders, unescape
from cycling_ratings.stages import (
    EDITION,
    identify_stages,
    is_running_total,
    match_stages,
    standings,
)
from cycling_ratings.staging.restore import NOT_CLASSIFIED, restored_rows
from cycling_ratings.terrain import one_day_terrain, stage_terrain

RACES = {
    "edition_id": pl.String,
    "year": pl.Int64,
    "competition": pl.String,
    "tier": pl.String,
    "kind": pl.String,
    "start_date": pl.Date,
    "end_date": pl.Date,
    "date_source": pl.String,
}
FINISHES = {
    "finish_id": pl.String,
    "edition_id": pl.String,
    "stage_order": pl.Int64,
    "stage_label": pl.String,
    "listed_index": pl.Int64,
    "stage_check": pl.String,
    "discipline": pl.String,
    "terrain": pl.String,
    "terrain_source": pl.String,
    "riders": pl.Int64,
}
STAGE_TYPES = {
    "edition_id": pl.String,
    "listed_index": pl.Int64,
    "stage_label": pl.String,
    "terrain": pl.String,
    "page": pl.String,
    "revision": pl.Int64,
}
EXCLUDED = {"year": pl.Int64, "reason": pl.String, "count": pl.Int64}
PAGE_PLACES = {"finish_id": pl.String, "place": pl.Int64, "name": pl.String}


@dataclass(frozen=True)
class Staging:
    races: pl.DataFrame
    finishes: pl.DataFrame
    results: pl.DataFrame
    riders: pl.DataFrame
    # The types of the stage lists, which are published under the licence of Wikipedia.
    stage_types: pl.DataFrame
    excluded: pl.DataFrame
    # What Wikipedia gives as the first riders of a stage; a check, never an input.
    page_places: pl.DataFrame


def _slug(competition: str) -> str:
    return "-".join(folded_words(competition))


def _stages(found: list[dict], listed: list[Stage], excluded: Counter) -> list[dict]:
    """The identified stages of an edition that are kept, in order."""
    stages = [standing for standing in found if not is_running_total(standing["time"])]
    if len(found) > len(stages):
        excluded[found[0]["year"], "running total"] += len(found) - len(stages)
    if not listed:
        return [{**standing, "stage_check": "unlisted"} for standing in stages]
    winners = [clean_name(standing["winner"]) for standing in stages]
    kept = []
    for match in match_stages([stage.winner for stage in listed], winners):
        label = None if match.listed is None else listed[match.listed].label
        kept.append(
            {
                **stages[match.found],
                "stage_check": match.by,
                "stage_label": label,
                "listed_index": match.listed,
            }
        )
    if len(stages) > len(kept):
        excluded[found[0]["year"], "not in the stage list"] += len(stages) - len(kept)
    return kept


def _races_and_finishes(
    history: pl.DataFrame,
    table: dict[str, list[str]],
    pages: dict[str, Page | None],
    catalogue: dict[str, str],
    excluded: Counter,
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """One row per edition, one per kept finish with the standing it comes from, the places that
    the result tables of the pages give the stages, and the types of the stage lists."""
    lazy = history.lazy()
    editions = (
        lazy.group_by(EDITION)
        .agg(pl.col("tier").first(), race_kind().first().alias("kind"))
        .sort(EDITION)
        .collect()
    )
    titles = edition_titles(editions, table)
    seasons = dates_by_season_pages(pages)
    found = {
        key: group.sort("first_row").to_dicts()
        for key, group in identify_stages(lazy).collect().group_by(EDITION)
    }
    whole = {
        key: group.to_dicts()
        for key, group in standings(lazy)
        .filter(race_kind() == "one_day")
        .collect()
        .group_by(EDITION)
    }
    one_day = editions.filter(pl.col("kind") == "one_day")["competition"]
    classics = one_day_terrain([unescape(name) for name in one_day], catalogue)
    races, finishes, written, types = [], [], [], []
    for edition in editions.to_dicts():
        year, competition = key = edition["year"], edition["competition"]
        candidates = [pages[title] for title in titles[key] if pages.get(title)]
        start, end, source = edition_dates(
            candidates, [competition, *table[competition]], year, seasons
        )
        edition_id = f"{year}-{_slug(unescape(competition))}"
        races.append(
            {
                **edition,
                "edition_id": edition_id,
                "competition": unescape(competition),
                "start_date": start,
                "end_date": end,
                "date_source": source,
            }
        )
        if edition["kind"] == "one_day":
            for standing in whole.get(key, []):
                finishes.append(
                    {
                        **standing,
                        "finish_id": edition_id,
                        "edition_id": edition_id,
                        "terrain": classics[unescape(competition)],
                        "terrain_source": "catalogue",
                    }
                )
            continue
        page, listed = next(
            ((page, stages) for page in candidates if (stages := stage_list(page.text))), (None, [])
        )
        types += [
            {
                "edition_id": edition_id,
                "listed_index": index,
                "stage_label": stage.label,
                "terrain": stage.terrain,
                "page": page.title,
                "revision": page.revid,
            }
            for index, stage in enumerate(listed)
            if stage.terrain
        ]
        tables = next(filter(None, (stage_results(page.text) for page in candidates)), {})
        for order, standing in enumerate(_stages(found.get(key, []), listed, excluded), start=1):
            label = standing.get("stage_label")
            written += [
                {"finish_id": f"{edition_id}-{order:02d}", "place": place, "name": name}
                for place, name in tables.get(stage_number(label) if label else None, {}).items()
            ]
            index = standing.get("listed_index")
            terrain, source = stage_terrain(
                None if index is None else listed[index].terrain, standing["discipline"]
            )
            finishes.append(
                {
                    **standing,
                    "finish_id": f"{edition_id}-{order:02d}",
                    "edition_id": edition_id,
                    "stage_order": order,
                    "terrain": terrain,
                    "terrain_source": source,
                }
            )
    return races, finishes, written, types


def _restored(history: pl.DataFrame, finishes: list[dict]) -> pl.DataFrame:
    """The rows of the file to repeat in the stages that lack them, with the stage of each."""
    stages: dict[tuple, list[dict]] = {}
    for finish in finishes:
        if finish.get("stage_order"):
            stages.setdefault((finish["year"], finish["competition"]), []).append(finish)
    columns = ["row", "rank", "fullname", "result", "points", "discipline"]
    pairs = []
    for key, group in history.group_by(EDITION):
        if key in stages:
            rows = group.select(columns).with_columns(pl.col("rank").cast(pl.Int64, strict=False))
            pairs += restored_rows(rows.to_dicts(), stages[key])
    wanted = pl.DataFrame(
        pairs, schema={"finish_id": pl.String, "row": history.schema["row"]}, orient="row"
    )
    return wanted.join(history, on="row")


def _drop(rows: pl.DataFrame, unwanted: pl.Expr, reason: str, excluded: Counter) -> pl.DataFrame:
    for (year,), group in rows.filter(unwanted).group_by("year"):
        excluded[year, reason] += group.height
    return rows.filter(~unwanted)


def build(
    history: pl.DataFrame,
    table: dict[str, list[str]],
    pages: dict[str, Page | None],
    aliases: dict[tuple[str, str], str],
    catalogue: dict[str, str],
) -> Staging:
    """`history` is the scope of past seasons as `read_history` gives it."""
    excluded: Counter = Counter()
    races, finishes, written, types = _races_and_finishes(
        history, table, pages, catalogue, excluded
    )

    every = standings(history.lazy()).select("standing", "first_row", "riders").collect()
    kept = pl.DataFrame(
        [{"standing": f["standing"], "finish_id": f["finish_id"]} for f in finishes],
        schema={"standing": pl.Int64, "finish_id": pl.String},
    )
    spans = every.join(kept, on="standing").sort("first_row")
    rows = (
        history.sort("row")
        .join_asof(spans, left_on="row", right_on="first_row", strategy="backward")
        .filter(pl.col("row") < pl.col("first_row") + pl.col("riders"))
        .with_columns(restored=pl.lit(False))
    )
    restored = _restored(history, finishes).with_columns(restored=pl.lit(True))
    rows = pl.concat([rows, restored], how="diagonal").with_columns(
        pl.col("rank").cast(pl.Int64, strict=False)
    )
    rows = _drop(rows, pl.col("result").is_in(NOT_CLASSIFIED), "did not finish", excluded)
    position = pl.col("rank").is_between(1, 1000).fill_null(False)
    rows = _drop(rows, ~position, "rank is not a position", excluded)
    rows, riders = identify_riders(rows, aliases)
    rows = _drop(rows, pl.col("rider_id").is_null(), "rider unknown", excluded)
    # A restored row that is another spelling of a listed rider goes, not the listed one.
    twice = pl.struct("finish_id", "rider_id").is_duplicated()
    rows = rows.filter(~(pl.col("restored") & twice))
    rows = _drop(rows, twice, "listed twice", excluded)

    teams = {team: unescape(team) for team in rows["team"].unique() if team not in (None, "NA")}
    results = rows.select(
        "finish_id",
        "rider_id",
        "rank",
        "restored",
        pl.col("team").replace_strict(teams, default=None, return_dtype=pl.String),
        "result",
    ).sort("finish_id", "rank", "rider_id")
    counts = dict(results.group_by("finish_id").len().iter_rows())
    return Staging(
        races=pl.DataFrame(races, schema=RACES).sort("edition_id"),
        finishes=pl.DataFrame(
            [{**finish, "riders": counts.get(finish["finish_id"], 0)} for finish in finishes],
            schema=FINISHES,
        ).sort("finish_id"),
        results=results,
        riders=riders.filter(pl.col("rider_id").is_in(results["rider_id"].unique().implode())).sort(
            "rider_id"
        ),
        stage_types=pl.DataFrame(types, schema=STAGE_TYPES).sort("edition_id", "listed_index"),
        excluded=pl.DataFrame(
            [
                {"year": year, "reason": reason, "count": count}
                for (year, reason), count in sorted(excluded.items())
            ],
            schema=EXCLUDED,
        ),
        page_places=pl.DataFrame(written, schema=PAGE_PLACES),
    )
