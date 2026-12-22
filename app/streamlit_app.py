"""The app: a game, a page on one race, one on a stage race and one on what the model is worth."""

import sys
import threading
from pathlib import Path

import streamlit as st

APP = Path(__file__).resolve().parent
# the host is not known to install the project itself, nor every process to know this folder
sys.path[:0] = [str(APP.parent / "src"), str(APP)]


def _hold_polars(loaded: threading.Event) -> None:
    try:
        import polars  # noqa: F401
    finally:
        loaded.set()
    threading.Event().wait()


# polars 2.2.0 on Windows stops the server when a thread gets the address of the one that loaded it
# (pola-rs/polars#31525). Streamlit runs a page in a thread that ends, so another one loads polars
if "polars" not in sys.modules:
    _loaded = threading.Event()
    threading.Thread(target=_hold_polars, args=(_loaded,), daemon=True).start()
    _loaded.wait()

st.set_page_config(page_title="Cycling Terrain Ratings", layout="wide")
game = st.Page(
    "app_pages/game.py",
    title="Le Dernier Kilomètre",
    icon=":material/sports_score:",
    default=True,
    help="Choisis un coureur et vis un final simulé, puis compare-le à la vraie course.",
)
page = st.navigation(
    [
        game,
        st.Page(
            "app_pages/course.py",
            title="Race",
            icon=":material/flag:",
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
if page is not game:
    st.title("Cycling Terrain Ratings")
page.run()
