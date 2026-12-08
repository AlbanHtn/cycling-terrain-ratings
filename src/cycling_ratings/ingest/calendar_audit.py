"""Gate of phase 3: can dates, stages and stage types be rebuilt (points A1, A2 and A8).

The definitions are in docs/decisions.md, "How A1, A2 and A8 are measured".
"""

import re
import unicodedata
from datetime import date
from pathlib import Path

import polars as pl

from cycling_ratings.ingest.audit import race_kind
from cycling_ratings.ingest.editions import (
    collect_pages,
    edition_titles,
    read_titles,
    season_titles,
)
from cycling_ratings.ingest.scope import read_history
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.ingest.wikipedia import SEASONS, Page
from cycling_ratings.ingest.wikitext import infobox_dates, season_rows, stage_list
from cycling_ratings.stages import EDITION, identify_stages

REPORT_PATH = Path("reports/calendar_audit.md")
THRESHOLDS = {"A1": 0.95, "A2": 0.90, "A8": 0.90}
LABELS = {
    "A1": "One-day editions and identified stages with start and end dates",
    "A2": "First-tier listed stages matched to an identified stage",
    "A8": "First-tier listed stages with a type",
}
UNFOLDED = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ł": "l"})


def _words(name: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", name)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    return frozenset(re.findall(r"[^\W\d_]+", folded.translate(UNFOLDED)))


def names_match(one: str, other: str) -> bool:
    shorter, longer = sorted((_words(one), _words(other)), key=len)
    return shorter == longer or (len(shorter) >= 2 and shorter <= longer)


def match_count(listed: list[str], found: list[str]) -> int:
    """The most winners that can be paired one to one without crossing."""
    previous = [0] * (len(found) + 1)
    for wanted in listed:
        current = [0]
        for column, candidate in enumerate(found, start=1):
            paired = previous[column - 1] + 1 if names_match(candidate, wanted) else 0
            current.append(max(previous[column], current[column - 1], paired))
        previous = current
    return previous[-1]


def _race_key(name: str) -> frozenset[str]:
    return _words(re.sub(r"^\d{4}\s+", "", name))


def _season_dates(pages: dict[str, Page | None]) -> dict[tuple[int, frozenset], tuple]:
    """Start and end of each race linked by a season page, by year and name."""
    found = {}
    for title in season_titles():
        page = pages.get(title)
        for row in season_rows(page.text, title) if page else []:
            for name in row.names:
                found.setdefault((row.start.year, _race_key(name)), (row.start, row.end))
    return found


def _edition_dates(
    candidates: list[Page], names: list[str], year: int, seasons: dict
) -> tuple[date | None, date | None, str | None]:
    for page in candidates:
        span = infobox_dates(page.text, year)
        if span and span[0].year == year:
            return (*span, "edition page")
    for name in names:
        if span := seasons.get((year, _race_key(name))):
            return (*span, "season page")
    return None, None, None


def measure(
    editions: pl.DataFrame,
    stages: pl.DataFrame,
    table: dict[str, list[str]],
    pages: dict[str, Page | None],
) -> pl.DataFrame:
    """One row per edition: its dates, and how many stages the file and Wikipedia show."""
    titles = edition_titles(editions, table)
    seasons = _season_dates(pages)
    winners = {
        key: group.sort("first_row")["winner"].to_list() for key, group in stages.group_by(EDITION)
    }
    rows = []
    for edition in editions.sort(EDITION).to_dicts():
        year, competition = edition["year"], edition["competition"]
        candidates = [pages[title] for title in titles[year, competition] if pages.get(title)]
        start, end, source = _edition_dates(
            candidates, [competition, *table[competition]], year, seasons
        )
        listed = []
        if edition["kind"] == "stages":
            listed = next(filter(None, (stage_list(page.text) for page in candidates)), [])
        found = winners.get((year, competition), [])
        rows.append(
            {
                **edition,
                "page": bool(candidates),
                "start": start,
                "end": end,
                "dates_from": source,
                "identified": len(found),
                "listed": len(listed),
                "matched": match_count([stage.winner for stage in listed], found),
                "typed": sum(stage.terrain is not None for stage in listed),
            }
        )
    return pl.DataFrame(
        rows,
        schema_overrides={"start": pl.Date, "end": pl.Date, "dates_from": pl.String},
        infer_schema_length=None,
    )


def share(editions: pl.DataFrame, point: str) -> tuple[int, int]:
    if point == "A1":
        items = pl.when(pl.col("kind") == "one_day").then(1).otherwise(pl.col("identified"))
        counted = editions.select(
            items.filter(pl.col("start").is_not_null()).sum().alias("dated"),
            items.sum().alias("all"),
        )
    else:
        column = {"A2": "matched", "A8": "typed"}[point]
        counted = editions.select(pl.col(column).sum(), pl.col("listed").sum())
    return counted.row(0)


def verdict(point: str, counts: tuple[int, int]) -> str:
    part, whole = counts
    return "GO" if whole and part / whole >= THRESHOLDS[point] else "NO-GO"


def _percent(counts: tuple[int, int]) -> str:
    part, whole = counts
    if not whole:
        return "none to count"
    return f"{part / whole:.1%} ({part} of {whole})"


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines]


def render(editions: pl.DataFrame) -> str:
    first = editions.filter(pl.col("tier") == "first")
    second = editions.filter(pl.col("tier") == "second")
    main_counts = {"A1": share(editions, "A1"), "A2": share(first, "A2"), "A8": share(first, "A8")}
    verdicts = {point: verdict(point, counts) for point, counts in main_counts.items()}
    overall = "GO" if set(verdicts.values()) == {"GO"} else "NO-GO"

    lines = [
        "# Calendar and stage audit",
        "",
        f"Seasons {SEASONS[0]} to {SEASONS[-1]}. Sources: UCI race results (Jesse Korf, CC BY 4.0) "
        "and English Wikipedia (CC BY-SA 4.0), at the revisions listed in "
        "`src/cycling_ratings/ingest/wikipedia_revisions.csv`. Definitions and thresholds are in "
        '`docs/decisions.md`, "How A1, A2 and A8 are measured". Written by `make audit`.',
        "",
        f"## Verdict: {overall}",
        "",
        *_table(
            ["Point", "What is counted", "Result", "Threshold", "Verdict"],
            [
                [
                    point,
                    LABELS[point],
                    _percent(counts),
                    f"{THRESHOLDS[point]:.0%}",
                    verdicts[point],
                ]
                for point, counts in main_counts.items()
            ],
        ),
        "",
        "## By tier",
        "",
        "The second tier has no threshold.",
        "",
        *_table(
            ["Point", "First tier", "Second tier"],
            [
                [point, _percent(share(first, point)), _percent(share(second, point))]
                for point in THRESHOLDS
            ],
        ),
        "",
        "## By season",
        "",
        *_table(
            ["Season", "A1, all", "A2, first tier", "A8, first tier"],
            [
                [
                    year,
                    _percent(share(editions.filter(pl.col("year") == year), "A1")),
                    _percent(share(first.filter(pl.col("year") == year), "A2")),
                    _percent(share(first.filter(pl.col("year") == year), "A8")),
                ]
                for year in sorted(set(editions["year"]))
            ],
        ),
        "",
        "## What is left out",
        "",
        *_coverage(editions),
    ]
    return "\n".join(lines) + "\n"


def _coverage(editions: pl.DataFrame) -> list[str]:
    rows = []
    for tier in ("first", "second"):
        subset = editions.filter(pl.col("tier") == tier)
        stage_races = subset.filter(pl.col("kind") == "stages")
        with_list = stage_races.filter(pl.col("listed") > 0)
        rows.append(
            [
                tier,
                subset.height,
                subset.filter(~pl.col("page")).height,
                subset.filter(pl.col("dates_from") == "season page").height,
                subset.filter(pl.col("start").is_null()).height,
                stage_races.height,
                stage_races.height - with_list.height,
                stage_races.filter(pl.col("identified") == 0).height,
                _percent((with_list["matched"].sum(), with_list["identified"].sum())),
            ]
        )
    undated = editions.filter(pl.col("start").is_null()).sort(EDITION)
    listless = editions.filter(
        (pl.col("tier") == "first") & (pl.col("kind") == "stages") & (pl.col("listed") == 0)
    ).sort(EDITION)
    untyped = editions.filter(
        (pl.col("tier") == "first") & (pl.col("typed") < pl.col("listed"))
    ).sort(EDITION)
    return [
        *_table(
            [
                "Tier",
                "Editions",
                "Without a page",
                "Dated by a season page",
                "Undated",
                "Stage races",
                "Without a stage list",
                "Where the rule finds no stage",
                "Identified stages confirmed by the list",
            ],
            rows,
        ),
        "",
        "First-tier stage races without a stage list, outside A2 and A8: "
        + (", ".join(f"{r['competition']} {r['year']}" for r in listless.to_dicts()) or "none")
        + ".",
        "",
        "Undated editions: "
        + (", ".join(f"{r['competition']} {r['year']}" for r in undated.to_dicts()) or "none")
        + ".",
        "",
        "First-tier editions with listed stages that have no type: "
        + (
            ", ".join(
                f"{r['competition']} {r['year']} ({r['listed'] - r['typed']} of {r['listed']})"
                for r in untyped.to_dicts()
            )
            or "none"
        )
        + ".",
    ]


def main(raw_path: Path = RAW_PATH, report_path: Path = REPORT_PATH) -> None:
    verify(raw_path, SHA256)
    history = read_history(raw_path, SEASONS)
    editions = (
        history.group_by(EDITION)
        .agg(pl.col("tier").first(), race_kind().first().alias("kind"))
        .sort(EDITION)
        .collect(engine="streaming")
    )
    stages = identify_stages(history).collect(engine="streaming")
    table = read_titles()
    titles = season_titles() + [
        title for names in edition_titles(editions, table).values() for title in names
    ]
    report = render(measure(editions, stages, table, collect_pages(titles)))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8", newline="\n")
    print(f"{report_path.as_posix()} written")


if __name__ == "__main__":
    main()
