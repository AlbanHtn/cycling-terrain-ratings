"""The component of the game. Imported by the page, so that it is registered once."""

import re
from collections.abc import Sequence
from pathlib import Path

import streamlit as st

_SOURCES = Path(__file__).resolve().parent / "components/game"
# in the order of their dependencies
MODULES = (
    "motion.mjs",
    "story.mjs",
    "texts.mjs",
    "board.mjs",
    "scenery.mjs",
    "television.mjs",
    "helicopter.mjs",
    "map.mjs",
    "game.mjs",
)


def assembled(names: Sequence[str]) -> str:
    """The files as one module: Streamlit loads a script alone, where an import finds nothing."""
    script = "\n".join((_SOURCES / name).read_text(encoding="utf-8") for name in names)
    return re.sub(r"^import .*\n", "", script, flags=re.MULTILINE)


_GAME = st.components.v2.component(
    "last_kilometre",
    html=(_SOURCES / "game.html").read_text(encoding="utf-8"),
    css=(_SOURCES / "game.css").read_text(encoding="utf-8"),
    js=assembled(MODULES),
)


def last_kilometre(said: dict) -> None:
    _GAME(data=said, key="game")
