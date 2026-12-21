"""The reliability page. It reads the tables of app/data and nothing else."""

import streamlit as st
from shared import REPOSITORY, footer, reliability_table

from cycling_ratings.reliability_views import (
    DRAWN,
    MODELS,
    calibration,
    comparison,
    criteria,
    limits,
    more_limits,
    slopes,
    tuned,
)

REPORT = f"{REPOSITORY}/blob/main/reports/eval_2021.md"
DIAGONAL = "Given = observed"
LABELS = {
    "model": st.column_config.TextColumn("Model", width=105),
    "log_loss": st.column_config.NumberColumn("Log loss", format="%.4f", width=70),
    "brier": st.column_config.NumberColumn("Brier", format="%.4f", width=65),
    "slope": st.column_config.NumberColumn("Slope", format="%.2f", width=55),
}
# the sum of the widths stays under 340 px, the width of a phone
BANDS = {
    "model": st.column_config.TextColumn("Model", width=92),
    "band": st.column_config.TextColumn("Band", width=78),
    "riders": st.column_config.NumberColumn("Riders", format="%d", width=48),
    "mean": st.column_config.NumberColumn("Given", format="%.3f", width=48),
    "observed": st.column_config.NumberColumn("Observed", format="%.3f", width=62),
}

figures = reliability_table()

st.markdown(limits(figures))
with st.expander("More limits"):
    st.markdown(more_limits(figures))

st.subheader("How the models compare")
st.caption(
    "2021 is the test season, scored once. The stages with an earlier stage, whose field is known "
    "before the start. Lower is better for the log loss of the winner and the Brier score of the "
    "top 10. The reference is a points ranking over 12 months, not an expert or a market."
)
st.dataframe(
    comparison(figures),
    column_config=LABELS,
    hide_index=True,
    alt="Log loss, Brier score and calibration slope of five models on the 2021 stages",
)
st.caption(slopes(figures))
st.markdown(criteria(figures))
st.caption(tuned(figures))

st.subheader("Calibration of the top 10")
bands = calibration(figures)
chart, table = st.tabs(["Chart", "Table"])
with chart:
    st.echarts_chart(
        {
            "dataset": [{"source": bands}]
            + [
                {"transform": {"type": "filter", "config": {"dimension": "model", "=": name}}}
                for name in (MODELS[key] for key in DRAWN)
            ],
            "legend": {},
            "tooltip": {"trigger": "item"},
            "grid": {"containLabel": True, "left": 24, "right": 16},
            "xAxis": {
                "type": "value",
                "min": 0,
                "max": 1,
                "name": "Probability given, mean of the band",
                "nameLocation": "middle",
                "nameGap": 28,
            },
            "yAxis": {
                "type": "value",
                "min": 0,
                "max": 1,
                "name": "Share observed",
                "nameLocation": "middle",
                "nameGap": 36,
            },
            "series": [
                {
                    "type": "line",
                    "name": MODELS[key],
                    "datasetIndex": index + 1,
                    "symbolSize": 8,
                    "encode": {
                        "x": "mean",
                        "y": "observed",
                        "tooltip": ["band", "riders", "mean", "observed"],
                    },
                }
                for index, key in enumerate(DRAWN)
            ]
            + [
                {
                    "type": "line",
                    "name": DIAGONAL,
                    "data": [[0, 0], [1, 1]],
                    "symbol": "none",
                    "lineStyle": {"type": "dashed", "color": "#8a94a3"},
                    "itemStyle": {"color": "#8a94a3"},
                    "tooltip": {"show": False},
                }
            ],
        },
        height=340,
        alt="Share of riders observed in the top 10 against the probability given, by band, for "
        "Plackett-Luce and the points ranking on the 2021 stages: the top band of each lies "
        "below the diagonal",
    )
    st.caption(
        "2021, the stages with an earlier stage, bands of probability without an interval. The "
        "number of riders of each band is in the table."
    )
with table:
    st.dataframe(
        bands,
        column_config=BANDS,
        hide_index=True,
        height="content",
        alt="Riders, mean probability given and share observed in the top 10, by band and model",
    )

with st.expander("How it was checked"):
    st.markdown(
        "- **Seasons have one role each.** 2012 to 2018 chooses every setting and number, 2019 "
        "scores each model once and decides which is kept, 2020 only updates the ratings, and 2021 "
        "is read by a single script, `scripts/evaluate_test.py`, which refuses to write its "
        "report twice.\n"
        "- **No forecast reads a result dated after its start.** Before each score, a sample of "
        "finishes is replayed on tables cut at its date, and the run stops if a forecast "
        "changes. Two things do come from after a race: stage types are read from pages written "
        "later, and disqualifications are retroactive.\n"
        "- **Every figure has something to beat.** The reference, the uniform floor, and an "
        "interval that resamples whole editions.\n"
        "- **Choices are written before they are used.** The setting and numbers kept are fixed "
        "in `src/cycling_ratings/frozen.py`; the decisions, dead ends included, are in "
        f"[docs/decisions.md]({REPOSITORY}/blob/main/docs/decisions.md)."
    )
with st.expander("Why 2021 is not on the race pages"):
    st.markdown(
        "2021 is the test season. `scripts/evaluate_test.py` is the only reader of its results, "
        "and it wrote its report once. Showing a race of 2021 on the race pages would need a "
        "second reader of that season, which the rules forbid. The figures on this page are "
        f"those of that report, [reports/eval_2021.md]({REPORT}), and of "
        f"[reports/eval_2019.md]({REPOSITORY}/blob/main/reports/eval_2019.md) for 2019."
    )

footer(
    [
        "The figures are those of two reports: the page recomputes nothing.",
    ],
    coverage="2012 to 2020 on the race pages. 2021 is the frozen test season, scored once by "
    "`scripts/evaluate_test.py`: this page quotes the report written then, "
    f"[reports/eval_2021.md]({REPORT}), and shows no race of it.",
)
