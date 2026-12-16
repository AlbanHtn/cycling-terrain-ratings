"""The finish line component. Imported by the page, so that it is registered once."""

from pathlib import Path

import streamlit as st

_SOURCES = Path(__file__).resolve().parent / "components"
_ROAD = st.components.v2.component(
    "finish_line",
    **{
        kind: (_SOURCES / f"finish_line.{kind}").read_text(encoding="utf-8")
        for kind in ("html", "css", "js")
    },
)


def finish_line(road: dict, key: str) -> None:
    _ROAD(data=road, key=key)
