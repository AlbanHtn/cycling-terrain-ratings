"""The race page. It reads the tables of app/data and nothing else."""

import sys
from datetime import date
from pathlib import Path

import polars as pl
import streamlit as st

APP = Path(__file__).resolve().parent
# the host is not known to install the project itself, nor every process to know this folder
sys.path[:0] = [str(APP.parent / "src"), str(APP)]

from finish_line_component import finish_line  # noqa: E402

from cycling_ratings.course import (  # noqa: E402
    finish_label,
    load,
    notices,
    percent,
    result_view,
    short_notices,
    start_view,
)
from cycling_ratings.finish_line import apart, contradiction_share, road  # noqa: E402
from cycling_ratings.forecast_views import (  # noqa: E402
    DRAW_SEED,
    comparison,
    draw_view,
    field,
    field_view,
    figures,
    place_distribution,
)

# the first mountain stage of the 2019 Tour that was announced as one before its start, in a
# season on which no setting was chosen
DEFAULT_FINISH = "2019-tour-de-france-11"
REPOSITORY = "https://github.com/AlbanHtn/cycling-terrain-ratings"
VIEWS = ("Model", "Simulated", "Observed")
CONDITIONAL = "Chances are given among the riders who finished, a field known only after the start."
COLUMNS = {
    "place": st.column_config.NumberColumn("Place", width=55),
    "rider": st.column_config.TextColumn("Rider", width=165),
    "team": "Team",
    "gap": st.column_config.TextColumn("Gap", width="medium"),
    "forecast_rank": st.column_config.NumberColumn("Forecast rank"),
    "p_win": st.column_config.ProgressColumn(
        "Win", width=110, format="%.3g%%", min_value=0, max_value=100
    ),
    "p_top10": st.column_config.ProgressColumn(
        "Top 10", format="%.3g%%", min_value=0, max_value=100
    ),
    "median_place": st.column_config.NumberColumn("Median place"),
    "note": "Note",
}


@st.cache_resource
def tables() -> tuple[pl.DataFrame, pl.DataFrame]:
    return load(APP / "data")


# the chance to win comes right after the rider, so that a phone shows it; the team is left to
# the column menu
ORDER = (
    "place",
    "rider",
    "p_win",
    "gap",
    "p_top10",
    "forecast_rank",
    "median_place",
    "note",
)


def day(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def table(view: pl.DataFrame, alt: str) -> None:
    # in percent with three significant figures, so that no chance reads as zero
    view = view.with_columns(pl.col("p_win", "p_top10") * 100)
    st.dataframe(
        view,
        column_config=COLUMNS,
        column_order=[name for name in ORDER if name in view.columns],
        hide_index=True,
        placeholder="-",
        alt=alt,
    )


def key_figures(finish: dict, view: str) -> None:
    said = figures(riders, finish["finish_id"], view, st.session_state["seed"])
    (label, name), *numbers = said
    with st.container(horizontal=True, gap="xsmall", vertical_alignment="bottom"):
        # the name takes a row of its own on a phone and wraps: a metric would cut a long one
        with st.container(width=300, gap=None):
            st.markdown(f":small[{label}]")
            st.markdown(f"#### {name}", anchors=False)
        # a row of their own keeps the figures apart without adding height under the name
        with st.container(horizontal=True, gap="medium", width="content"):
            for figure, value in numbers:
                st.metric(figure, value, width="content")


def observed_finish(finish: dict) -> None:
    finish_id = finish["finish_id"]
    if finish["gaps"] == "insufficient":
        st.markdown("No road is drawn: most gaps of this finish are not available.")
        return
    drawn = road(riders, finish_id)
    finish_line(drawn, key="road")
    said = [
        "Distance on this road is time behind the winner, not metres.",
        "Riders of the same time are one group.",
        "A large group extends behind its mark on the axis.",
    ]
    # a broken road has a knot between its two ends
    if len(drawn["knots"]) > 2:
        said.append("Past two minutes, where the axis is broken, the scale is tighter.")
    said.append(
        "Colour is the rank the forecast gave the rider. Names are the winner and, where they are "
        "on the road, the riders the forecast ranked 1 to 3."
    )
    st.caption(" ".join(said))
    aside = apart(riders, finish_id)
    if aside.height:
        who = "rider of this finish is" if aside.height == 1 else "riders of this finish are"
        st.markdown(f"{aside.height} {who} listed apart, with no usable gap:")
        st.table(aside, hide_index=True)


def forecast_before(finish: dict) -> None:
    finish_line(field_view(riders, finish["finish_id"]), key="road")
    st.caption(
        "The riders of the field by chance to win, the most likely at the right. The axis is the "
        "order of the forecast, not a time; its scale opens the front of the field. Colour is the "
        "forecast rank, size the chance of the top 10."
    )


def new_draw() -> None:
    st.session_state["seed"] += 1


def one_draw(finish: dict) -> None:
    finish_id = finish["finish_id"]
    with st.container(horizontal=True, vertical_alignment="bottom"):
        seed = st.number_input("Seed", min_value=1, step=1, key="seed", width=160)
        st.button("New draw", on_click=new_draw, key="new_draw")
    finish_line(draw_view(riders, finish_id, seed), key="road")
    st.caption(
        "One order of arrival drawn from the model, with no time and no gap. It is not a race. "
        "Riders are drawn at the scale of the top 10 and of the places, not that of the Win "
        "column: the favourite comes first in fewer draws than that column says."
    )
    if st.toggle("Show the places over 10,000 draws", key="places"):
        places_of_the_draws(finish_id, seed)


def places_of_the_draws(finish_id: str, seed: int) -> None:
    names = dict(field(riders, finish_id).select("rider_id", "name").iter_rows())
    rider_id = st.selectbox("Rider", list(names), format_func=names.get, key=f"rider-{finish_id}")
    found = place_distribution(riders, finish_id, rider_id, seed)
    st.table(
        comparison(riders, finish_id, rider_id, found),
        hide_index=True,
        alt=f"Figures of {names[rider_id]} in the draws and in the tables",
    )
    st.caption(
        "The top 10 and the median place of the tables come from other draws: small "
        "differences between the two columns are chance."
    )
    st.markdown(
        f"At the scale of the draws, the exact chance of this rider to win is "
        f"{percent(found.chance)}."
    )
    st.bar_chart(
        found.places.with_columns(share=pl.col("draws") * 100 / found.places["draws"].sum()),
        x="place",
        y="share",
        x_label="Place in the draw",
        y_label="Share of the draws (%)",
        alt=f"Share of 10,000 draws in which {names[rider_id]} took each place",
    )


st.set_page_config(page_title="Cycling Terrain Ratings: a race", layout="wide")
finishes, riders = tables()
default = finishes.row(by_predicate=pl.col("finish_id") == DEFAULT_FINISH, named=True)

st.title("Cycling Terrain Ratings")

seasons = sorted(finishes["season"].unique(), reverse=True)
with st.container(horizontal=True, gap="small"):
    season = st.selectbox(
        "Season",
        seasons,
        index=seasons.index(default["season"]),
        key="season",
        width=96,
        label_visibility="collapsed",
    )
    of_season = finishes.filter(pl.col("season") == season)
    races = sorted(of_season["race"].unique())
    race = st.selectbox(
        "Race",
        races,
        index=races.index(default["race"]) if default["race"] in races else 0,
        key="race",
        width="stretch",
        label_visibility="collapsed",
    )
    of_race = {
        row["finish_id"]: row
        for row in of_season.filter(pl.col("race") == race)
        .sort("stage_order")
        .iter_rows(named=True)
    }
    options = list(of_race)
    finish_id = st.selectbox(
        "Finish",
        options,
        index=options.index(DEFAULT_FINISH) if DEFAULT_FINISH in options else 0,
        format_func=lambda option: finish_label(of_race[option]),
        key="finish",
        width="stretch",
        label_visibility="collapsed",
    )
finish = of_race[finish_id]
result = result_view(riders, finish_id)

# every finish starts at the first seed; a view that hides the field does not lose the seed
if st.session_state.get("seed_of") != finish_id:
    st.session_state.update(seed_of=finish_id, seed=DRAW_SEED)
else:
    st.session_state["seed"] = st.session_state["seed"]

# the figures stand above the views and depend on the one chosen below them
above = st.container()
view = st.segmented_control(
    "View", VIEWS, default="Observed", required=True, key="view", label_visibility="collapsed"
)
places = result["place"].to_list()
with above:
    key_figures(finish, view)
    # what the figures are worth is read with them, before the drawing
    conditional = [CONDITIONAL] if finish["group"] == "conditional" else []
    st.caption(" ".join(conditional + short_notices(finish, places)))
{"Model": forecast_before, "Simulated": one_draw, "Observed": observed_finish}[view](finish)

with st.expander("About these figures"):
    start, end = finish["start_date"], finish["end_date"]
    dates = day(start) if start == end else f"{day(start)} to {day(end)}"
    st.markdown(
        "What a model gave each rider for a race, and what happened.\n\n"
        f"{race}, {dates}. {finish['field_size']} riders in the field of the forecast."
    )
    st.markdown("\n".join(f"- {said}" for said in notices(finish, places)))

before, after = st.tabs(["Forecast (model)", "Forecast and result (model, observed)"])
with before:
    table(start_view(riders, finish_id), "Chances the model gave each rider of the field")
with after:
    table(result, "Result of the finish beside what the model gave")
    st.caption(
        "Row put back: the results file had lost the row of this rider, and it was restored. "
        "Not in the forecast field: classified, but not one of the riders the forecast was given "
        "for."
    )

st.subheader("Coverage")
st.markdown(
    "2012 to 2020. 2021 is the frozen test season, scored once by `scripts/evaluate_test.py` and "
    f"not shown here; see [reports/eval_2021.md]({REPOSITORY}/blob/main/reports/eval_2021.md)."
)

st.subheader("Limits")
st.markdown(
    "- Gaps are official times, not positions on the road.\n"
    f"- {contradiction_share(riders):.1%} of the times contradict the ranking: those riders "
    "are not placed on the road.\n"
    "- Favourites are over-estimated: riders given 0.7 or more for the top 10 finish there less "
    "often than said.\n"
    "- On hilly stages of 2021, the chance given to the winner was no better than a points "
    "ranking's.\n"
    "- Stage types are read from Wikipedia as it is now; some were changed after the race.\n"
    "- Nothing is claimed about one rider's strength on one terrain.\n"
    "- Team time trials are not covered.\n\n"
    "The model and its limits are described in "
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
