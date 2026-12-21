"""The app: a page on one race, a page on a stage race and a page on what the model is worth."""

import sys
from pathlib import Path

import streamlit as st

APP = Path(__file__).resolve().parent
# the host is not known to install the project itself, nor every process to know this folder
sys.path[:0] = [str(APP.parent / "src"), str(APP)]

st.set_page_config(page_title="Cycling Terrain Ratings", layout="wide")
page = st.navigation(
    [
        st.Page(
            "app_pages/course.py",
            title="Race",
            icon=":material/flag:",
            default=True,
            help="One finish: the forecast before the start, one draw of it, and what happened.",
        ),
        st.Page(
            "app_pages/stage_race.py",
            title="Stage race",
            icon=":material/route:",
            help="A whole stage race: the stage wins expected from the ratings of its start, "
            "next to the real ones.",
        ),
        st.Page(
            "app_pages/reliability.py",
            title="Reliability",
            icon=":material/verified:",
            help="What the model is worth on the test season, and where it breaks.",
        ),
    ],
    position="top",
)
st.title("Cycling Terrain Ratings")
page.run()
