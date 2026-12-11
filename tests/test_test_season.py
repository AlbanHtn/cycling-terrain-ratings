import polars as pl
import pytest

from cycling_ratings.forecasts import Tables
from cycling_ratings.test_season import (
    Steps,
    StoppedRunError,
    prepare,
    refuse_written,
    renaming,
)


def tables(results, years=(2019, 2021)):
    races = pl.DataFrame({"edition_id": [f"{year}-race" for year in years], "year": list(years)})
    finishes = pl.DataFrame(
        {
            "finish_id": [f"{year}-race" for year in years],
            "edition_id": [f"{year}-race" for year in years],
        }
    )
    rows = pl.DataFrame(
        results,
        schema=["finish_id", "rider_id", "rank", "restored", "team"],
        orient="row",
    )
    return Tables(races, finishes, rows)


WRITTEN = [
    ("2019-race", "anna-x", 1, False, "A"),
    ("2019-race", "rice-aus", 2, False, "B"),
    ("2019-race", "bo-y", 2, False, "B"),
]


def cut(found):
    return Tables(
        found.races.filter(pl.col("year") <= 2019),
        found.finishes.filter(pl.col("edition_id").str.starts_with("2019")),
        found.results.filter(pl.col("finish_id").str.starts_with("2019")),
    )


def test_the_same_tables_need_no_renaming():
    built = tables([*WRITTEN, ("2021-race", "anna-x", 1, False, "A")])

    assert renaming(cut(tables(WRITTEN)), built, 2019) == {}


def test_a_rider_renamed_in_every_row_is_accepted():
    built = tables(
        [
            ("2019-race", "anna-x", 1, False, "A"),
            ("2019-race", "rice-aus-1979", 2, False, "B"),
            ("2019-race", "bo-y", 2, False, "B"),
            ("2021-race", "rice-aus-2001", 3, False, "C"),
        ]
    )

    assert renaming(cut(tables(WRITTEN)), built, 2019) == {"rice-aus": "rice-aus-1979"}


def test_two_riders_merged_into_one_stop_the_run():
    built = tables(
        [
            ("2019-race", "anna-x", 1, False, "A"),
            ("2019-race", "anna-x", 2, False, "B"),
            ("2019-race", "bo-y", 2, False, "B"),
        ]
    )

    with pytest.raises(StoppedRunError, match="results"):
        renaming(cut(tables(WRITTEN)), built, 2019)


def test_a_result_more_or_less_stops_the_run():
    with pytest.raises(StoppedRunError, match="results"):
        renaming(cut(tables(WRITTEN)), tables(WRITTEN[:2]), 2019)


def test_another_edition_stops_the_run():
    built = tables(WRITTEN, years=(2018, 2019, 2021))

    with pytest.raises(StoppedRunError, match="editions"):
        renaming(cut(tables(WRITTEN)), built, 2019)


class Recorder:
    """Fake steps that write down the order in which they run, and can be told to fail."""

    def __init__(self, failing=None):
        self.log, self.failing = [], failing

    def step(self, name, value=None):
        def run(*args):
            self.log.append(name)
            if name == self.failing:
                raise StoppedRunError(name)
            if name == "build":
                args[0](None)
            return value

        return run

    def steps(self):
        return Steps(
            refuse_written=self.step("refuse_written"),
            check_repository=self.step("check_repository"),
            check_inputs=self.step("check_inputs"),
            check_pages=self.step("check_pages"),
            fit_numbers=self.step("fit_numbers", {"plackett_luce": (1.0, 1.0)}),
            build=self.step("build", BUILT),
            written=self.step("written", cut(BUILT)),
        )

    def gate(self, frame):
        self.log.append("gate")
        return frame


BUILT = tables(WRITTEN)
CHECKS = ["refuse_written", "check_repository", "check_inputs", "check_pages", "fit_numbers"]


def test_every_check_runs_before_the_test_season_is_read():
    recorder = Recorder()

    prepared = prepare(recorder.gate, recorder.steps())

    assert recorder.log == [*CHECKS, "build", "gate", "written"]
    assert prepared.renamed == {}
    assert prepared.numbers == {"plackett_luce": (1.0, 1.0)}


@pytest.mark.parametrize("failing", CHECKS)
def test_a_check_that_fails_stops_the_run_before_the_test_season_is_read(failing):
    recorder = Recorder(failing)

    with pytest.raises(StoppedRunError, match=failing):
        prepare(recorder.gate, recorder.steps())

    assert "gate" not in recorder.log


def test_a_report_already_written_is_never_written_again(tmp_path):
    report = tmp_path / "eval_2021.md"
    refuse_written(report)
    report.write_text("written")

    with pytest.raises(StoppedRunError, match="once"):
        refuse_written(report)
