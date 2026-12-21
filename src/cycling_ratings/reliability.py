"""`python -m cycling_ratings.reliability`: the figures of the reliability page.

One row per cell of a written report. Only `reports/eval_2019.md` and `reports/eval_2021.md` are
read, as text: no result is read and nothing is recomputed. The rules are in docs/decisions.md,
"The reliability page".
"""

import io
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
REPORTS_PATH = ROOT / "reports"
RELIABILITY_PATH = ROOT / "app" / "data" / "reliability.parquet"
REPORTS = ("eval_2019.md", "eval_2021.md")

GROUP = "Stages with an earlier stage"
ONE_DAY = "One-day races and first stages"
SCHEMA = {
    "report": pl.String,
    "section": pl.String,
    "group": pl.String,
    "row": pl.String,
    "column": pl.String,
    "value": pl.Float64,
    "low": pl.Float64,
    "high": pl.Float64,
    "text": pl.String,
}
NUMBER = r"[+-]?\d+(?:\.\d+)?"
CELL = re.compile(rf"^({NUMBER})(?: \((?:95% interval )?({NUMBER}) to ({NUMBER})\))?$")
GAP = re.compile(
    rf"^- (?P<row>.+ minus .+): log loss (?P<loss>{NUMBER}) \(95% interval (?P<loss_low>{NUMBER}) "
    rf"to (?P<loss_high>{NUMBER})\), Brier (?P<brier>{NUMBER}) \(95% interval "
    rf"(?P<brier_low>{NUMBER}) to (?P<brier_high>{NUMBER})\)\.$",
    re.MULTILINE,
)
# the columns of the rules, which are words and not numbers
WORDS = ("Rule",)


@dataclass(frozen=True)
class Part:
    """Where to read in a report: the cells of a table, or the lines of differences below it."""

    report: str
    heading: str
    kind: Literal["table", "gaps"]
    keys: tuple[str, ...]  # table: the one or two columns that name a row
    columns: tuple[str, ...]  # table: the columns read; gaps: "Log loss" and "Brier"
    only: tuple[str, ...] = ()  # table: read only the rows with these names, if any


@dataclass(frozen=True)
class Cell:
    value: float | None
    low: float | None
    high: float | None
    text: str | None


def _calibration(report: str, model: str) -> Part:
    return Part(
        report,
        f"### Calibration of the top 10, {model}",
        "table",
        ("Group", "Probability"),
        ("Riders", "Mean probability", "Share observed"),
    )


PARTS = (
    Part(
        "eval_2021.md",
        "## Criteria",
        "table",
        ("Criterion", "What is read"),
        ("Stages", "Figure", "Rule"),
    ),
    Part(
        "eval_2021.md",
        f"## {GROUP}",
        "table",
        ("Model",),
        ("Finishes", "Log loss of the winner", "Brier, top 10", "Calibration slope"),
    ),
    Part("eval_2021.md", f"## {GROUP}", "gaps", (), ("Log loss", "Brier")),
    Part(
        "eval_2021.md",
        f"## {ONE_DAY}",
        "table",
        ("Model",),
        ("Finishes", "Log loss of the winner", "Brier, top 10", "Calibration slope"),
    ),
    Part("eval_2021.md", f"## {ONE_DAY}", "gaps", (), ("Log loss", "Brier")),
    Part(
        "eval_2021.md",
        "## Finishes",
        "table",
        ("Group",),
        ("Scored",),
    ),
    Part(
        "eval_2021.md",
        "## Tiers",
        "table",
        ("Tier",),
        ("Stages", "Against reference", "Against elo_terrain"),
    ),
    Part(
        "eval_2021.md",
        "## By terrain class",
        "table",
        ("Group", "Class"),
        ("Finishes", "Log loss, reference", "Log loss, plackett_luce"),
        only=("hilly",),
    ),
    Part(
        "eval_2021.md",
        "## Ablation and lines beside",
        "table",
        ("Stages read", "Comparison"),
        ("Log loss",),
        only=("plackett_luce minus elo_terrain",),
    ),
    _calibration("eval_2021.md", "reference"),
    _calibration("eval_2021.md", "plackett_luce"),
    Part(
        "eval_2019.md",
        "### Groups",
        "table",
        ("Group",),
        ("Finishes", "Log loss against elo_terrain"),
    ),
    _calibration("eval_2019.md", "plackett_luce"),
)


def _section(report: str, text: str, heading: str) -> str:
    start = f"\n{heading}\n"
    if start not in f"\n{text}":
        raise ValueError(f"No heading {heading!r} in {report}")
    return f"\n{text}".partition(start)[2].split("\n##")[0]


def _cell(content: str, words: bool) -> Cell | None:
    if content == "-":
        return None
    if words:
        return Cell(None, None, None, content)
    found = CELL.match(content)
    if found is None:
        raise ValueError(f"Not a number: {content!r}")
    value, low, high = (None if part is None else float(part) for part in found.groups())
    return Cell(value, low, high, None)


def _table(part: Part, content: str) -> list[tuple[str | None, str, str, Cell]]:
    lines = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in content.splitlines()
        if line.startswith("|")
    ]
    if len(lines) < 3:
        raise ValueError(f"No table under {part.heading!r} in {part.report}")
    header = lines[0]
    found = []
    for column in part.columns:
        matching = [name for name in header if name == column or name.startswith(f"{column} (")]
        if len(matching) != 1:
            raise ValueError(f"No column {column!r} in {part.report}, {part.heading!r}")
        index = header.index(matching[0])
        for line in lines[2:]:
            keys = [line[header.index(key)] for key in part.keys]
            if part.only and keys[-1] not in part.only:
                continue
            read = _cell(line[index], column in WORDS)
            if read is not None:
                group = keys[0] if len(keys) == 2 else None
                found.append((group, keys[-1], column, read))
    return found


def _gaps(part: Part, content: str) -> list[tuple[str | None, str, str, Cell]]:
    found = []
    for line in GAP.finditer(content):
        for column, name in zip(("loss", "brier"), part.columns, strict=True):
            found.append(
                (
                    None,
                    line["row"],
                    name,
                    Cell(
                        float(line[column]),
                        float(line[f"{column}_low"]),
                        float(line[f"{column}_high"]),
                        None,
                    ),
                )
            )
    if not found:
        raise ValueError(f"No lines of differences under {part.heading!r} in {part.report}")
    return found


def read(reports: Mapping[str, str], parts: tuple[Part, ...] = PARTS) -> pl.DataFrame:
    """The cells of the parts, in the order of the parts, from the text of the reports."""
    records = []
    for part in parts:
        content = _section(part.report, reports[part.report], part.heading)
        found = _table(part, content) if part.kind == "table" else _gaps(part, content)
        for group, row, column, cell in found:
            records.append(
                {
                    "report": part.report,
                    "section": part.heading.lstrip("# "),
                    "group": group,
                    "row": row,
                    "column": column,
                    "value": cell.value,
                    "low": cell.low,
                    "high": cell.high,
                    "text": cell.text,
                }
            )
    return pl.DataFrame(records, schema=SCHEMA)


def read_reports(directory: Path = REPORTS_PATH) -> pl.DataFrame:
    return read({name: (directory / name).read_text(encoding="utf-8") for name in REPORTS})


def serialise(table: pl.DataFrame) -> bytes:
    buffer = io.BytesIO()
    table.write_parquet(buffer, compression="zstd", compression_level=19)
    return buffer.getvalue()


def cell(
    table: pl.DataFrame,
    report: str,
    section: str,
    column: str,
    row: str | None = None,
    group: str | None = None,
) -> Cell:
    """The one cell asked for. A missing cell is an error, never an empty value."""
    found = table.filter(
        (pl.col("report") == report) & (pl.col("section") == section) & (pl.col("column") == column)
    )
    if row is not None:
        found = found.filter(pl.col("row") == row)
    if group is not None:
        found = found.filter(pl.col("group") == group)
    if found.height != 1:
        raise KeyError((report, section, column, row, group, found.height))
    line = found.row(0, named=True)
    return Cell(line["value"], line["low"], line["high"], line["text"])


def write(path: Path = RELIABILITY_PATH, directory: Path = REPORTS_PATH) -> int:
    content = serialise(read_reports(directory))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return len(content)


def main() -> None:
    size = write()
    print(f"{RELIABILITY_PATH.relative_to(ROOT).as_posix()}: {size / 1e3:.1f} kB")


if __name__ == "__main__":
    main()
