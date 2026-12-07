import ast
from pathlib import Path

import polars as pl
import pytest

from cycling_ratings.splits import FrozenTestSeasonError, load_seasons, split_of

REPO_ROOT = Path(__file__).resolve().parents[1]
GATE = "load_test_season"
GATE_CALLER = Path("scripts/evaluate_test.py")
READER = "read_results"
# The reader returns every season. The audit masks 2021 itself; the rest goes through read_history.
READER_CALLERS = {
    Path("src/cycling_ratings/ingest/scope.py"),
    Path("src/cycling_ratings/ingest/report.py"),
    Path("tests/test_scope.py"),
}
UNVERSIONED_ROOT_DIRS = {"_work", "data"}


def references(root: Path, target: str, allowed: set[Path]) -> list[str]:
    found = []
    for directory, subdirectories, filenames in root.walk():
        subdirectories[:] = [
            name
            for name in subdirectories
            if not name.startswith(".")
            and not (directory == root and name in UNVERSIONED_ROOT_DIRS)
        ]
        for filename in filenames:
            path = directory / filename
            relative = path.relative_to(root)
            if path.suffix != ".py" or relative in allowed:
                continue
            for node in ast.walk(ast.parse(path.read_bytes())):
                match node:
                    case ast.Name(id=name) | ast.Attribute(attr=name) | ast.alias(name=name):
                        if name == target:
                            found.append(f"{relative.as_posix()}:{node.lineno}")
    return sorted(found)


@pytest.mark.parametrize(
    ("season", "split"),
    [
        (2010, "warmup"),
        (2011, "warmup"),
        (2012, "dev"),
        (2018, "dev"),
        (2019, "tune"),
        (2020, "buffer"),
        (2021, "test"),
    ],
)
def test_each_season_belongs_to_its_split(season, split):
    assert split_of(season) == split


@pytest.mark.parametrize("season", [2009, 2022])
def test_seasons_outside_the_scope_are_rejected(season):
    with pytest.raises(ValueError):
        split_of(season)


@pytest.fixture
def results():
    return pl.LazyFrame({"year": [2018, 2019, 2020, 2021], "rank": [1, 2, 3, 4]})


def test_loader_keeps_only_the_requested_seasons(results):
    loaded = load_seasons(results, [2018, 2020]).collect()

    assert loaded.to_dict(as_series=False) == {"year": [2018, 2020], "rank": [1, 3]}


@pytest.mark.parametrize("seasons", [[2021], range(2019, 2022), iter([2018, 2021])])
def test_loader_refuses_the_test_season(results, seasons):
    with pytest.raises(FrozenTestSeasonError):
        load_seasons(results, seasons)


def test_loader_rejects_seasons_outside_the_scope(results):
    with pytest.raises(ValueError):
        load_seasons(results, [2009])


def test_only_the_evaluation_script_reaches_the_test_season():
    assert references(REPO_ROOT, GATE, {GATE_CALLER}) == []


def test_only_the_audit_and_the_history_reader_see_every_season():
    assert references(REPO_ROOT, READER, READER_CALLERS) == []


def test_guard_reports_every_other_way_of_reaching_the_test_season(tmp_path):
    sources = {
        "scripts/evaluate_test.py": f"from cycling_ratings.splits import {GATE}\n{GATE}(None)\n",
        "scripts/peek.py": f"from cycling_ratings.splits import {GATE} as load\n",
        "app/page.py": f"from cycling_ratings import splits\n\nsplits.{GATE}(None)\n",
        "src/pkg/data/read.py": f"{GATE}(None)\n",
        ".venv/lib/vendored.py": f"{GATE}(None)\n",
        ".cache/scratch.py": f"{GATE}(None)\n",
    }
    for name, source in sources.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)

    assert references(tmp_path, GATE, {GATE_CALLER}) == [
        "app/page.py:3",
        "scripts/peek.py:1",
        "src/pkg/data/read.py:1",
    ]
