"""What the reliability page shows, from the table of `reliability.py`: figures and sentences.

Every figure is a cell of a written report, written as the report writes it. The rules are in
docs/decisions.md, "The reliability page".
"""

import polars as pl

from cycling_ratings.reliability import GROUP, ONE_DAY, Cell, cell

R2021 = "eval_2021.md"
R2019 = "eval_2019.md"
MODELS = {
    "floor": "Uniform floor",
    "reference": "Points ranking",
    "elo": "Elo",
    "elo_terrain": "Elo by terrain",
    "plackett_luce": "Plackett-Luce",
}
DRAWN = ("plackett_luce", "reference")
TOP_BAND = "0.70 to 1.00"


def plain(value: float | None, decimals: int) -> str:
    return f"{value:.{decimals}f}"


def signed(found: Cell, decimals: int = 4) -> str:
    """A difference with its interval, as the report writes it: -0.3807 (-0.5544 to -0.1965)."""
    low, high = found.low, found.high
    return f"{found.value:+.{decimals}f} ({low:+.{decimals}f} to {high:+.{decimals}f})"


def with_interval(found: Cell, decimals: int = 2) -> str:
    """A figure with its interval: 1.03 (0.97 to 1.10)."""
    return f"{found.value:.{decimals}f} ({found.low:.{decimals}f} to {found.high:.{decimals}f})"


def share(value: float) -> str:
    return f"{value:.1%}"


def _scored(table: pl.DataFrame, group: str) -> int:
    return int(cell(table, R2021, "Finishes", "Scored", row=group).value)


def comparison(table: pl.DataFrame) -> pl.DataFrame:
    """The models on the stages with an earlier stage of 2021, one row each."""

    def of(column: str, key: str) -> float:
        return cell(table, R2021, GROUP, column, row=key).value

    return pl.DataFrame(
        {
            "model": list(MODELS.values()),
            "log_loss": [of("Log loss of the winner", key) for key in MODELS],
            "brier": [of("Brier, top 10", key) for key in MODELS],
            "slope": [of("Calibration slope", key) for key in MODELS],
        }
    )


def calibration(table: pl.DataFrame) -> pl.DataFrame:
    """The bands of the top 10 of the drawn models, 2021, stages with an earlier stage."""
    frames = []
    for key in DRAWN:
        part = table.filter(
            (pl.col("report") == R2021)
            & (pl.col("section") == f"Calibration of the top 10, {key}")
            & (pl.col("group") == GROUP)
        )
        wide = part.pivot(on="column", index="row", values="value", maintain_order=True)
        frames.append(
            wide.select(
                pl.lit(MODELS[key]).alias("model"),
                pl.col("row").alias("band"),
                pl.col("Riders").cast(pl.Int64).alias("riders"),
                pl.col("Mean probability").alias("mean"),
                pl.col("Share observed").alias("observed"),
            )
        )
    return pl.concat(frames)


def favourites(table: pl.DataFrame, report: str, group: str) -> tuple[int, str, str]:
    """Riders given 0.70 or more for the top 10 by Plackett-Luce: how many, mean, share seen."""
    section = "Calibration of the top 10, plackett_luce"
    riders = cell(table, report, section, "Riders", row=TOP_BAND, group=group).value
    mean = cell(table, report, section, "Mean probability", row=TOP_BAND, group=group).value
    seen = cell(table, report, section, "Share observed", row=TOP_BAND, group=group).value
    return int(riders), plain(mean, 3), share(seen)


def limits(table: pl.DataFrame) -> str:
    """The four limits visible at the top of the page, as a Markdown list."""
    stages, one_day = _scored(table, GROUP), _scored(table, ONE_DAY)
    by_class = "By terrain class"
    hilly = {
        column: cell(table, R2021, by_class, column, row="hilly", group=GROUP)
        for column in ("Finishes", "Log loss, plackett_luce", "Log loss, reference")
    }
    count, mean, seen = favourites(table, R2021, GROUP)
    _, one_day_mean, one_day_seen = favourites(table, R2021, ONE_DAY)
    _, tuned_mean, tuned_seen = favourites(table, R2019, GROUP)
    loss = cell(table, R2021, ONE_DAY, "Log loss", row="plackett_luce minus reference")
    brier = cell(table, R2021, ONE_DAY, "Brier", row="plackett_luce minus reference")
    return (
        "- **One season, and a partial one.** 2021 alone: "
        f"{stages} stages with an earlier stage and {one_day} one-day races and first stages, "
        "its results public before the choices were fixed. The file ends on 21 September 2021: "
        "Paris-Roubaix has no row, for a reason not established; Il Lombardia came after the "
        "extraction.\n"
        "- **On hilly stages, no better than the points ranking.** Log "
        f"loss of the winner on the {int(hilly['Finishes'].value)} hilly stages: "
        f"{plain(hilly['Log loss, plackett_luce'].value, 4)} for Plackett-Luce, "
        f"{plain(hilly['Log loss, reference'].value, 4)} for the points ranking (lower is "
        "better), with no interval.\n"
        "- **Favourites are over-estimated.** Riders given 0.70 or more for the top 10 finish "
        f"there {seen} of the time for a mean of {mean} ({count} riders, 2021), {one_day_seen} "
        f"for {one_day_mean} among the one-day races and first stages, and {tuned_seen} for "
        f"{tuned_mean} in 2019. These shares have no interval.\n"
        "- **One-day races are not judged.** Their field is the riders who finished, known "
        f"only after the start; first stages too. Scored apart, these {one_day} finishes give "
        f"{signed(loss)} on the log loss, which holds 0, and {signed(brier)} on the Brier score, "
        "which does not: on a field known before the start they neither show nor refute the "
        "model."
    )


def more_limits(table: pl.DataFrame) -> str:
    """The other limits, folded under the four."""
    elo = cell(table, R2021, GROUP, "Log loss", row="elo_terrain minus reference")
    full = cell(table, R2021, GROUP, "Log loss", row="plackett_luce minus reference")
    second = cell(table, R2021, "Tiers", "Against elo_terrain", row="second")
    whole = cell(
        table,
        R2021,
        "Ablation and lines beside",
        "Log loss",
        row="plackett_luce minus elo_terrain",
        group="all finishes",
    )
    stages = int(cell(table, R2021, "Tiers", "Stages", row="second").value)
    return (
        "- **Nothing is claimed on one rider on one terrain.** A synthetic peloton gives the "
        "strengths of the setting kept back with a correlation below the one asked for.\n"
        "- **Most of the gain is already in the Elo by terrain.** Against the points ranking it "
        f"holds {plain(elo.value, 4)} of the {plain(full.value, 4)} on the log loss. Against the "
        f"Elo by terrain, the gain of Plackett-Luce is {signed(whole)} on all the stages, "
        "mostly in the time trials, and "
        f"{signed(second)} on the {stages} stages of the second tier, an interval that holds 0.\n"
        "- **Stage types come from pages written later**, and results are as amended since: "
        "some fields, ratings and outcomes use decisions taken after a race.\n"
        "- **The reference is weak.** It is a points ranking over 12 months, not an expert's or a "
        "market's forecast, and nothing here says how the model compares with them.\n"
        "- **The race simulator knows no team tactics**, breakaway, fatigue or withdrawal."
    )


def criteria(table: pl.DataFrame) -> str:
    """C3 and C4 with their figures and bounds, as a Markdown list."""
    loss = cell(table, R2021, GROUP, "Log loss", row="plackett_luce minus reference")
    brier = cell(table, R2021, GROUP, "Brier", row="plackett_luce minus reference")
    slope = cell(table, R2021, "Criteria", "Figure", group="C4")
    rule = cell(table, R2021, "Criteria", "Rule", group="C4")
    return (
        f"- **C3 met.** Plackett-Luce minus the points ranking: log loss of the winner "
        f"{signed(loss)}, Brier score of the top 10 {signed(brier)}. Both intervals exclude 0, "
        "as the rule asks.\n"
        f"- **C4 met.** Calibration slope of the top 10 of Plackett-Luce: {with_interval(slope)}, "
        f"where the rule is {rule.text}."
    )


def slopes(table: pl.DataFrame) -> str:
    """The interval of the slope of the models that have one, under the table."""
    drawn = [
        f"{MODELS[key]} {with_interval(cell(table, R2021, GROUP, 'Calibration slope', row=key))}"
        for key in ("reference", "elo", "elo_terrain", "plackett_luce")
    ]
    return "Calibration slope with its 95% interval: " + "; ".join(drawn) + "."


def tuned(table: pl.DataFrame) -> str:
    """How Plackett-Luce was kept in 2019."""
    gap = cell(table, R2019, "Groups", "Log loss against elo_terrain", row=GROUP)
    return (
        "In 2019 Plackett-Luce was kept over the Elo by terrain, by a rule written before the "
        f"score, on the sign of a difference of {signed(gap)} on the log loss: an interval that "
        "holds 0."
    )
