"""The stage race page. It reads the tables of app/data and nothing else."""

import polars as pl
import streamlit as st
from shared import day, footer, tables

from cycling_ratings.course import SHORT_SPLIT_NOTICES, SPLIT_NOTICES
from cycling_ratings.stage_race import (
    DRAWS,
    SEED,
    after_stage,
    card_of,
    rider_table,
    stage_races,
    stage_table,
    team_table,
)

DEFAULT_EDITION = "2019-tour-de-france"
TEAMS_SHOWN = 12
PERCENT = "%.3g%%"
COLUMNS = {
    "rider": st.column_config.TextColumn("Rider", width=125),
    "team": "Team",
    "expected": st.column_config.NumberColumn("Expected", format="%.2f", width=70),
    "real": st.column_config.NumberColumn("Real", width=45),
    "at_least_one": st.column_config.NumberColumn("At least one", format=PERCENT, width=90),
    "best_stage": "Best stage",
    "best_stage_chance": st.column_config.NumberColumn("Chance there", format=PERCENT),
    "stage": st.column_config.TextColumn("Stage", width=125),
    "winner": st.column_config.TextColumn("Real winner", width=125),
    "winner_chance": st.column_config.NumberColumn("Chance given", format=PERCENT, width=85),
    "favourite": "Favourite at the start",
    "favourite_chance": st.column_config.NumberColumn("Chance given", format=PERCENT),
    "note": "Note",
}


@st.cache_data(show_spinner=f"Drawing {DRAWS:,} races")
def simulation(edition_id: str, upto: int):
    finishes, riders, cards = tables()
    return after_stage(riders, card_of(finishes, riders, cards, edition_id), upto)


def table(view: pl.DataFrame, order: list[str], alt: str) -> None:
    view = view.with_columns(
        pl.col(name) * 100
        for name in view.columns
        if name.endswith("chance") or name == "at_least_one"
    )
    st.dataframe(
        view,
        column_config=COLUMNS,
        column_order=[name for name in order if name in view.columns],
        hide_index=True,
        placeholder="-",
        alt=alt,
    )


def teams_chart(teams: pl.DataFrame) -> None:
    shown = (
        teams.with_columns(biggest=pl.max_horizontal("expected", "real"))
        .sort(["biggest", "expected"], descending=True)
        .head(TEAMS_SHOWN)
        .select("team", "expected", "real")
    )
    st.echarts_chart(
        {
            "dataset": {"source": shown},
            "legend": {},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "grid": {"containLabel": True, "left": 8, "right": 16},
            "xAxis": {
                "type": "value",
                "name": "Stage wins",
                "nameLocation": "middle",
                "nameGap": 28,
                "minInterval": 1,
            },
            "yAxis": {
                "type": "category",
                "inverse": True,
                "axisLabel": {"width": 110, "overflow": "truncate"},
            },
            "series": [
                {"type": "bar", "name": "Expected", "encode": {"x": "expected", "y": "team"}},
                {
                    "type": "scatter",
                    "name": "Real",
                    "symbol": "diamond",
                    "symbolSize": 16,
                    "encode": {"x": "real", "y": "team"},
                },
            ],
        },
        height=100 + 22 * shown.height,
        alt="Stage wins expected from the ratings of the start and real stage wins, by team",
    )


finishes, riders, cards = tables()
staged = stage_races(finishes, cards)
default = staged.filter(pl.col("edition_id") == DEFAULT_EDITION).row(0, named=True)
names = dict(riders.select("rider_id", "name").unique().iter_rows())

seasons = sorted(staged["season"].unique(), reverse=True)
with st.container(horizontal=True, gap="small"):
    season = st.selectbox(
        "Season",
        seasons,
        index=seasons.index(default["season"]),
        key="stage_season",
        width=96,
        label_visibility="collapsed",
    )
    of_season = (
        staged.filter(pl.col("season") == season)
        .select("edition_id", "race")
        .unique()
        .sort("race", "edition_id")
    )
    races = dict(of_season.iter_rows())
    options = list(races)
    edition_id = st.selectbox(
        "Race",
        options,
        index=options.index(DEFAULT_EDITION) if DEFAULT_EDITION in options else 0,
        format_func=races.get,
        key="stage_race",
        width="stretch",
        label_visibility="collapsed",
    )

card = card_of(finishes, riders, cards, edition_id)
count = len(card.stages)
split = staged.filter(pl.col("finish_id") == card.stages[0].finish_id)["split"][0]
labels = [stage.label for stage in card.stages]
after = st.select_slider(
    f"After stage ({count} stages in the results file)",
    labels,
    value=labels[-1],
    key=f"stage_upto-{edition_id}",
)
upto = labels.index(after) + 1
scored = " The forecasts scored were those of the Race page, not these." if split == "tune" else ""
st.caption(
    f"{SHORT_SPLIT_NOTICES[split]}{scored} The ratings are those of the day before the start "
    "of the race. One race proves little."
)

found = simulation(edition_id, upto)
teams, of_riders = team_table(found), rider_table(found, names)
teams_chart(teams)
if found.outside_field:
    st.caption(
        f"{found.outside_field} stage(s) so far were won by a rider outside the field, who is "
        "in none of the tables."
    )

by_rider, by_stage, by_team = st.tabs(["Riders", "Stages", "Teams"])
with by_rider:
    table(
        of_riders,
        ["rider", "expected", "real", "at_least_one", "team", "best_stage", "best_stage_chance"],
        "Stage wins expected and real, by rider",
    )
with by_stage:
    table(
        stage_table(riders, card, upto, names),
        ["stage", "winner", "winner_chance", "favourite", "favourite_chance", "note"],
        "Real winner of each stage with the chance given, and the favourite",
    )
with by_team:
    table(
        teams, ["team", "expected", "real", "at_least_one"], "Stage wins expected and real, by team"
    )

with st.expander("About these figures"):
    start, end = card.start, staged.filter(pl.col("edition_id") == edition_id)["end_date"][0]
    st.markdown(
        f"{races[edition_id]}, {day(start)} to {day(end)}: {count} stages, "
        f"{len(card.field)} riders in the field.\n\n"
        "- Expected: the sum, over the stages so far, of the chance each rider had to win the "
        "stage, from the ratings of the day before the start. It is exact.\n"
        f"- At least one: the share of {DRAWS:,} drawn races (seed {SEED}) in which the rider, or "
        "the team, won a stage; it is known to about 0.5 points near 50%.\n"
        "- Real: the stages won, from the results.\n"
        f"- {SPLIT_NOTICES[split]}\n"
        "- From the second stage on, these chances are not those of the Race page: there, the "
        "ratings learn from every earlier stage of the race and the field is the riders "
        "classified on the previous stage."
    )

footer(
    [
        "Nothing is learnt during the race: a stage won by a rider does not make them a favourite "
        "of the next one.",
        "Each stage is drawn on its own: no withdrawal, fatigue, team tactics or general "
        "classification.",
        "The field is the riders classified in the first stage, for every stage: it is known "
        "only after that stage, and a rider who did not finish it has no chance in any stage. "
        "Stage wins of riders outside it are counted apart.",
        "The stage wins expected and the real ones of one race are not a test of the model.",
        "Stage types are read from Wikipedia as it is now; some were changed after the race.",
        "Team time trials are not covered.",
    ]
)
