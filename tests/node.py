"""The JavaScript of the app, called from a test with Node."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
GAME = TESTS.parent / "app/components/game"


def answer(module: str | Path, calls: list[list]) -> list:
    """What `module` answers to each call, a name it exports followed by the arguments."""
    node = shutil.which("node")
    if node is None:
        if "CI" in os.environ:
            pytest.fail("Node is missing: the JavaScript of the app cannot be tested")
        pytest.skip("Node is missing")
    run = subprocess.run(
        [node, str(TESTS / "answer.mjs"), str(GAME / module)],
        input=json.dumps(calls),
        capture_output=True,
        encoding="utf-8",
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)
