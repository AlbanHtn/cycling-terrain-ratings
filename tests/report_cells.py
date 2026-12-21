"""The reports as the tests read them: sections, table rows, prose. No result is read."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def prose(name):
    """A document on one line, so that a sentence is found wherever its lines are cut."""
    return " ".join(text(name).split())


def section(report, heading):
    return text(report).partition(f"\n{heading}\n")[2].split("\n##")[0]


def rows(part):
    return [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in part.splitlines()
        if line.startswith("|")
    ]
