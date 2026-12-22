"""The game: a rider, a scenario of the model, and the real finish beside it."""

import re
import secrets

import streamlit as st
from game_component import last_kilometre
from shared import tables

from cycling_ratings.game import game

TOURMALET = "2019-tour-de-france-13"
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
last_kilometre(game(finishes, riders, TOURMALET, seed))
