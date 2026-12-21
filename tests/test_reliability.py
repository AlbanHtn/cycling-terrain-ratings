"""The table of the reliability page: one row per cell of a written report, nothing recomputed."""

import re
from pathlib import Path

import polars as pl
import pytest
from report_cells import rows, section, text

from cycling_ratings import reliability
from cycling_ratings.reliability import Part, cell, read, serialise

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "app/data/reliability.parquet"

EXTRACT = """# A report

## Criteria

| Criterion | What is read | Stages | Figure (95% interval) | Rule |
| --- | --- | --- | --- | --- |
| C3 | a minus b, log loss | 184 | -0.3807 (-0.5544 to -0.1965) | below 0, interval excluding 0 |
| C4 | slope | 184 | 1.03 (0.97 to 1.10) | between 0.8 and 1.2 |

## Stages with an earlier stage

| Model | Finishes | Log loss of the winner | Calibration slope | Spearman, top 20 |
| --- | --- | --- | --- | --- |
| reference | 184 | 3.8776 | 1.21 (1.13 to 1.33) | 0.336 |
| floor | 184 | 4.9803 | 1.04 | - |

- plackett_luce minus reference: log loss -0.3807 (95% interval -0.5544 to -0.1965), Brier -0.0078 (95% interval -0.0090 to -0.0067).
- floor minus reference: log loss +1.1027 (95% interval +0.9299 to +1.3359), Brier +0.0055 (95% interval +0.0043 to +0.0071).

## Calibration of the top 10

### Calibration of the top 10, plackett_luce

| Group | Probability | Riders | Mean probability | Share observed |
| --- | --- | --- | --- | --- |
| Stages with an earlier stage | 0.50 to 0.70 | 281 | 0.577 | 0.601 |
| One-day races and first stages | 0.50 to 0.70 | 100 | 0.575 | 0.500 |

### Verdict

Nothing to read here.
"""  # noqa: E501

PARTS = (
    Part(
        "a.md", "## Criteria", "table", ("Criterion", "What is read"), ("Stages", "Figure", "Rule")
    ),
    Part(
        "a.md",
        "## Stages with an earlier stage",
        "table",
        ("Model",),
        ("Finishes", "Log loss of the winner", "Calibration slope", "Spearman, top 20"),
    ),
    Part("a.md", "## Stages with an earlier stage", "gaps", (), ("Log loss", "Brier")),
    Part(
        "a.md",
        "### Calibration of the top 10, plackett_luce",
        "table",
        ("Group", "Probability"),
        ("Riders", "Mean probability", "Share observed"),
    ),
)


@pytest.fixture(scope="module")
def extract():
    return read({"a.md": EXTRACT}, PARTS)


def one(table, **where):
    found = table.filter(**where)
    assert found.height == 1, where
    return found.row(0, named=True)


def test_a_cell_with_an_interval_gives_its_value_and_its_bounds(extract):
    found = one(extract, section="Criteria", group="C3", column="Figure")

    assert (found["value"], found["low"], found["high"]) == (-0.3807, -0.5544, -0.1965)
    assert found["row"] == "a minus b, log loss"


def test_a_number_alone_has_no_bounds_and_a_rule_keeps_its_words(extract):
    slope = one(
        extract, section="Stages with an earlier stage", row="floor", column="Calibration slope"
    )
    rule = one(extract, section="Criteria", group="C4", column="Rule")

    assert (slope["value"], slope["low"], slope["high"]) == (1.04, None, None)
    assert (rule["value"], rule["text"]) == (None, "between 0.8 and 1.2")


def test_a_dash_is_not_a_cell(extract):
    spearman = extract.filter(pl.col("column") == "Spearman, top 20")

    assert spearman["row"].to_list() == ["reference"]


def test_the_lines_of_differences_give_the_log_loss_and_the_brier_score(extract):
    found = one(
        extract,
        section="Stages with an earlier stage",
        row="floor minus reference",
        column="Brier",
    )

    assert (found["value"], found["low"], found["high"]) == (0.0055, 0.0043, 0.0071)


def test_a_calibration_table_keeps_its_group_and_its_band(extract):
    found = one(
        extract,
        section="Calibration of the top 10, plackett_luce",
        group="One-day races and first stages",
        row="0.50 to 0.70",
        column="Share observed",
    )

    assert found["value"] == 0.5
    assert found["report"] == "a.md"


def test_a_part_the_report_does_not_have_is_an_error_not_an_empty_table():
    with pytest.raises(ValueError, match="No heading"):
        read({"a.md": EXTRACT}, (Part("a.md", "## Missing heading", "table", ("Model",), ("X",)),))


def test_a_column_the_report_does_not_have_is_an_error():
    with pytest.raises(ValueError, match="No column"):
        read({"a.md": EXTRACT}, (Part("a.md", "## Criteria", "table", ("Criterion",), ("Nope",)),))


def test_cell_returns_the_one_cell_asked_for_and_fails_on_a_missing_one(extract):
    found = cell(extract, "a.md", "Criteria", "Figure", group="C3")

    assert found.value == -0.3807
    assert (found.low, found.high) == (-0.5544, -0.1965)
    with pytest.raises(KeyError):
        cell(extract, "a.md", "Criteria", "Figure", group="C9")


def test_the_same_reports_give_the_same_bytes(extract):
    assert serialise(read({"a.md": EXTRACT}, PARTS)) == serialise(extract)


def test_a_part_can_keep_only_the_rows_it_names():
    part = Part(
        "a.md",
        "## Stages with an earlier stage",
        "table",
        ("Model",),
        ("Finishes",),
        only=("floor",),
    )

    assert read({"a.md": EXTRACT}, (part,))["row"].to_list() == ["floor"]


def test_the_module_reads_the_reports_and_nothing_else():
    source = Path(reliability.__file__).read_text(encoding="utf-8")

    for forbidden in ("load_test_season", "read_history", "staging", "data/raw", "requests"):
        assert forbidden not in source


# The published table, against the committed reports, read here by other means.


def report_cell(report, found):
    """The cell of the report that a row stands for, as the text it holds."""
    part = ""
    for level in ("##", "###"):
        part = part or section(f"reports/{report}", f"{level} {found['section']}")
    assert part, found
    if found["group"] is None and found["column"] in ("Log loss", "Brier"):
        pattern = (
            rf"- {re.escape(found['row'])}: log loss (\S+) \(95% interval (\S+) to (\S+)\), "
            r"Brier (\S+) \(95% interval (\S+) to (\S+)\)"
        )
        values = re.search(pattern, part).groups()
        low, high = (values[:3], values[3:])[found["column"] == "Brier"][1:]
        return f"{(values[:3], values[3:])[found['column'] == 'Brier'][0]} ({low} to {high})"
    table = rows(part)
    header = table[0]
    keys = [found["group"], found["row"]] if found["group"] else [found["row"]]
    column = next(
        name
        for name in header
        if name == found["column"] or name.startswith(found["column"] + " (")
    )
    for line in table[2:]:
        if all(key in line for key in keys):
            return dict(zip(header, line, strict=True))[column]
    raise AssertionError(found)


def numbers(cell_text):
    return [float(number) for number in re.findall(r"[+-]?\d+(?:\.\d+)?", cell_text)]


def test_every_row_of_the_published_table_is_a_cell_of_its_report():
    table = pl.read_parquet(PUBLISHED)
    assert table.height > 100

    for found in table.iter_rows(named=True):
        in_report = report_cell(found["report"], found)
        if found["text"] is not None:
            assert in_report == found["text"], found
        else:
            given = [found["value"], found["low"], found["high"]]
            assert [x for x in given if x is not None] == numbers(in_report), found


def test_the_published_table_is_what_the_reports_give_to_the_byte():
    committed = PUBLISHED.read_bytes()

    reports = {name: text(f"reports/{name}") for name in reliability.REPORTS}

    assert committed == serialise(read(reports)), (
        "regenerate with `python -m cycling_ratings.reliability`"
    )


def test_a_calibration_table_of_a_report_is_in_the_table_row_for_row():
    table = pl.read_parquet(PUBLISHED)
    for report, model in (
        ("eval_2021.md", "reference"),
        ("eval_2021.md", "plackett_luce"),
        ("eval_2019.md", "plackett_luce"),
    ):
        heading = f"Calibration of the top 10, {model}"
        part = ""
        for level in ("##", "###"):
            part = part or section(f"reports/{report}", f"{level} {heading}")
        lines = rows(part)[2:]
        found = table.filter((pl.col("report") == report) & (pl.col("section") == heading))

        assert found.height == 3 * len(lines)


def test_the_table_has_no_row_of_a_class_but_the_hilly_one():
    table = pl.read_parquet(PUBLISHED)
    by_class = table.filter(pl.col("section") == "By terrain class")

    assert set(by_class["row"]) == {"hilly"}


def test_the_table_has_the_cells_the_page_quotes():
    table = pl.read_parquet(PUBLISHED)

    for report, section_name, column in [
        ("eval_2021.md", "Criteria", "Figure"),
        ("eval_2021.md", "Stages with an earlier stage", "Log loss of the winner"),
        ("eval_2021.md", "One-day races and first stages", "Brier"),
        ("eval_2021.md", "By terrain class", "Log loss, plackett_luce"),
        ("eval_2021.md", "Tiers", "Against elo_terrain"),
        ("eval_2021.md", "Calibration of the top 10, plackett_luce", "Share observed"),
        ("eval_2021.md", "Calibration of the top 10, reference", "Mean probability"),
        ("eval_2019.md", "Calibration of the top 10, plackett_luce", "Share observed"),
        ("eval_2019.md", "Groups", "Log loss against elo_terrain"),
    ]:
        found = table.filter(
            (pl.col("report") == report)
            & (pl.col("section") == section_name)
            & (pl.col("column") == column)
        )
        assert found.height > 0, (report, section_name, column)
