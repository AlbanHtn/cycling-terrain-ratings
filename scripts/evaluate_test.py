"""The run of the test season, made once. Every check of docs/decisions.md, "The run of the test
season, rehearsed on 2019" and "How the test season is read", runs before anything is scored; the
report is then written as it comes. `uv run python scripts/evaluate_test.py`"""

from cycling_ratings.eval_2021 import run_test_season
from cycling_ratings.splits import load_test_season
from cycling_ratings.test_season import REPORT_PATH

# Said in the report, as docs/decisions.md, "How the test season is read", requires.
RERUNS = (
    "A first run of this script stopped after the season was read, at the validation of the "
    "staging tables, which accepted no season after 2020. Nothing was scored and no report was "
    "written; the only output was the error message, which shows the value of `year`. The bound "
    "was widened to the test season, the correction is in `docs/decisions.md`, and the script was "
    "run again from the commit cited above.",
)


def main() -> None:
    found = run_test_season(load_test_season, RERUNS)
    with open(REPORT_PATH, "x", encoding="utf-8", newline="\n") as report:
        report.write(found.report)
    print(f"{REPORT_PATH.as_posix()} written")


if __name__ == "__main__":
    main()
