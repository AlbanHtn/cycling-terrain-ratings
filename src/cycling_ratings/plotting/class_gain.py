"""The log loss of Plackett-Luce against two comparisons, by terrain class, from a written report.

The figure is drawn from the table "By terrain class" of the report of the test season, not from
the results: the test season is read once.
"""

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
REPORT_PATH = ROOT / "reports" / "eval_2021.md"
FIGURE_PATH = ROOT / "docs" / "figures" / "gain_by_class.png"
GROUP = "Stages with an earlier stage"
TITLES = {"itt": "individual time trial"}
BETTER, WORSE, NEUTRAL, INK, GRID = "#1f6f8b", "#c4572f", "#9a9a9a", "#222222", "#dddddd"
CLEAR = 0.05


def bar_colour(value: float) -> str:
    if value < -CLEAR:
        return BETTER
    if value > CLEAR:
        return WORSE
    return NEUTRAL


@dataclass(frozen=True)
class ClassGap:
    name: str
    stages: int
    # log loss of plackett_luce minus that of the comparison; below 0 favours plackett_luce
    against_reference: float
    against_elo_terrain: float


def class_gaps(report: str, group: str) -> list[ClassGap]:
    lines = report.split("## By terrain class", 1)[-1].split("\n## ", 1)[0].splitlines()
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines if "|" in line]
    header = next((row for row in rows if row[0] == "Group"), None)
    if header is None:
        raise ValueError("the report has no table by terrain class")
    columns = {}
    for model in ("reference", "elo_terrain", "plackett_luce"):
        name = f"Log loss, {model}"
        if name not in header:
            raise ValueError(f"the table by class has no column for {model}")
        columns[model] = header.index(name)
    found = [
        ClassGap(
            name=row[1],
            stages=int(row[header.index("Finishes")]),
            against_reference=float(row[columns["plackett_luce"]])
            - float(row[columns["reference"]]),
            against_elo_terrain=float(row[columns["plackett_luce"]])
            - float(row[columns["elo_terrain"]]),
        )
        for row in rows
        if row[0] == group
    ]
    if not found:
        raise ValueError(f"no class in the group {group!r}")
    return found


def draw(gaps: list[ClassGap], path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True, sharex=True, dpi=150)
    labels = [f"{TITLES.get(gap.name, gap.name)}\n{gap.stages} stages" for gap in gaps]
    panels = (
        ("against the reference", [gap.against_reference for gap in gaps]),
        ("against the Elo by terrain", [gap.against_elo_terrain for gap in gaps]),
    )
    low = min(value for _, values in panels for value in values)
    high = max(value for _, values in panels for value in values)
    margin = 0.35 * (high - low)
    for axis, (title, values) in zip(axes, panels, strict=True):
        positions = range(len(gaps))
        axis.barh(
            positions,
            values,
            height=0.5,
            color=[bar_colour(value) for value in values],
        )
        for position, value in zip(positions, values, strict=True):
            axis.text(
                value + (0.02 if value >= 0 else -0.02) * (high - low),
                position,
                f"{value:+.2f}",
                va="center",
                ha="left" if value >= 0 else "right",
                fontsize=8,
                color=INK,
            )
        axis.axvline(0, color=INK, linewidth=0.8)
        axis.set_yticks(list(positions), labels, fontsize=8, color=INK)
        axis.set_xlim(min(low, 0) - margin, max(high, 0) + margin)
        axis.set_title(f"Plackett-Luce {title}", fontsize=9, color=INK, loc="left")
        axis.grid(axis="x", color=GRID, linewidth=0.6)
        axis.set_axisbelow(True)
        axis.tick_params(axis="x", labelsize=8, colors=INK, length=0)
        axis.tick_params(axis="y", length=0)
        for side in ("top", "right", "left"):
            axis.spines[side].set_visible(False)
        axis.spines["bottom"].set_color(GRID)
    axes[0].invert_yaxis()
    fig.supxlabel(
        "Log loss of the winner, minus the comparison's (below 0: Plackett-Luce is better). "
        "Grey: within 0.05 of 0. Test season 2021, stages with an earlier stage.\n"
        "Means over classes of unequal size, no interval by class.",
        fontsize=7.5,
        color=INK,
    )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    gaps = class_gaps(REPORT_PATH.read_text(encoding="utf-8"), GROUP)
    draw(gaps, FIGURE_PATH)
    print(f"{FIGURE_PATH.relative_to(ROOT).as_posix()} written")


if __name__ == "__main__":
    main()
