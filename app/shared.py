"""What the pages of the app share: the tables, and the end of a page."""

from datetime import date
from pathlib import Path

import polars as pl
import streamlit as st

from cycling_ratings.catalogue import editions
from cycling_ratings.course import load
from cycling_ratings.places import read_places

APP = Path(__file__).resolve().parent
REPOSITORY = "https://github.com/AlbanHtn/cycling-terrain-ratings"


@st.cache_resource
def tables() -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """The finishes, the riders of each finish, and the strengths of the cards of stage races."""
    finishes, riders = load(APP / "data")
    return finishes, riders, pl.read_parquet(APP / "data" / "cards.parquet")


@st.cache_resource
def stages_listed() -> list[dict]:
    """Every stage of the grand tours, as the page of the game is told of them."""
    finishes, riders, _ = tables()
    return editions(finishes, riders, read_places(APP / "data" / "places.csv"))


@st.cache_resource
def reliability_table() -> pl.DataFrame:
    """The cells of the evaluation reports that the reliability page shows."""
    return pl.read_parquet(APP / "data" / "reliability.parquet")


def day(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def footer(limits: list[str], coverage: str | None = None) -> None:
    st.subheader("Coverage")
    st.markdown(
        coverage
        or (
            "2012 to 2020. 2021 is the frozen test season, scored once by "
            "`scripts/evaluate_test.py` and not shown here; see "
            f"[reports/eval_2021.md]({REPOSITORY}/blob/main/reports/eval_2021.md)."
        )
    )

    st.subheader("Limits")
    st.markdown(
        "\n".join(f"- {said}" for said in limits) + "\n\nThe model and its limits are described in "
        f"[model_card.md]({REPOSITORY}/blob/main/model_card.md)."
    )

    st.subheader("Sources")
    st.markdown(
        "- [UCI race results](https://doi.org/10.17632/mkzht8948x) by Jesse Korf, "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes made are listed in "
        f"[app/data/LICENSE.md]({REPOSITORY}/blob/main/app/data/LICENSE.md).\n"
        "- Race dates, stage labels and stage types: contributors of "
        "[English Wikipedia](https://en.wikipedia.org), "
        "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); the pages and revisions "
        f"are listed from [app/data/LICENSE.md]({REPOSITORY}/blob/main/app/data/LICENSE.md). The "
        "classes of one-day races come from a catalogue written by hand.\n"
        f"- [Code and decisions]({REPOSITORY})."
    )
