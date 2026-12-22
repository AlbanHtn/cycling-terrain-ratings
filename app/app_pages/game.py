"""The game: a rider, a scenario of the model, and the real finish beside it."""

import re
import secrets

import streamlit as st
from game_component import last_kilometre
from shared import tables

from cycling_ratings.game import SHOWCASE, game

LARGEST_SEED = 999_999

# `?seed=` replays a game; without it each visit draws its own
asked = st.query_params.get("seed", "")
if re.fullmatch(r"[0-9]{1,6}", asked) and int(asked):
    seed = int(asked)
else:
    if "game_seed" not in st.session_state:
        st.session_state["game_seed"] = 1 + secrets.randbelow(LARGEST_SEED)
    seed = st.session_state["game_seed"]

finishes, riders, _ = tables()
last_kilometre(
    {
        # `?lang=en` opens the game in English; the button of the game does the rest
        "language": "en" if st.query_params.get("lang") == "en" else "fr",
        "games": [game(finishes, riders, finish_id, seed) for finish_id in SHOWCASE],
    }
)
