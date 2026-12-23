"""The game: a rider, a scenario of the model, and the real finish beside it."""

import re
import secrets

import streamlit as st
from game_component import last_kilometre
from shared import stages_listed, tables

from cycling_ratings.catalogue import said

LARGEST_SEED = 999_999

# `?seed=` replays a game; without it each visit draws its own
given = st.query_params.get("seed", "")
if re.fullmatch(r"[0-9]{1,6}", given) and int(given):
    seed = int(given)
else:
    if "game_seed" not in st.session_state:
        st.session_state["game_seed"] = 1 + secrets.randbelow(LARGEST_SEED)
    seed = st.session_state["game_seed"]

# read before the component is mounted: the run that answers it carries the race
asked = (st.session_state.get("game") or {}).get("asked")
finishes, riders, _ = tables()
sent = said(
    (finishes, riders),
    stages_listed(),
    seed,
    # `?lang=en` opens the game in English; the button of the game does the rest
    "en" if st.query_params.get("lang") == "en" else "fr",
    asked,
    st.query_params.get("stage", ""),
)
# the address then names the stage on screen, and can be shared
if asked is not None and sent["game"] is not None:
    st.query_params["stage"] = sent["game"]["finish_id"]
last_kilometre(sent)
