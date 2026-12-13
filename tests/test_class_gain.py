import pytest

from cycling_ratings.plotting.class_gain import (
    BETTER,
    NEUTRAL,
    REPORT_PATH,
    WORSE,
    bar_colour,
    class_gaps,
    draw,
)

HEADER = "| Group | Class | Finishes | Log loss, reference | Log loss, elo | "
HEADER += "Log loss, elo_terrain | Log loss, plackett_luce | Log loss, floor |"

REPORT = f"""# The test season

## By terrain class

{HEADER}
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stages with an earlier stage | flat | 40 | 3.50 | 3.40 | 3.30 | 3.20 | 5.00 |
| Stages with an earlier stage | hilly | 60 | 3.80 | 3.70 | 3.90 | 3.90 | 5.00 |
| One-day races and first stages | flat | 20 | 3.30 | 3.20 | 3.20 | 3.10 | 4.80 |

## Calibration of the top 10
"""


def test_the_gap_of_each_class_is_read_from_the_group_asked():
    gaps = class_gaps(REPORT, "Stages with an earlier stage")

    assert [gap.name for gap in gaps] == ["flat", "hilly"]
    assert [gap.stages for gap in gaps] == [40, 60]
    assert gaps[0].against_reference == pytest.approx(-0.30)
    assert gaps[0].against_elo_terrain == pytest.approx(-0.10)
    assert gaps[1].against_reference == pytest.approx(0.10)
    assert gaps[1].against_elo_terrain == pytest.approx(0.0)


def test_a_group_the_report_does_not_have_is_an_error():
    with pytest.raises(ValueError, match="no class"):
        class_gaps(REPORT, "Stages of another kind")


def test_a_report_without_the_models_is_an_error():
    report = REPORT.replace("plackett_luce", "another")

    with pytest.raises(ValueError, match="plackett_luce"):
        class_gaps(report, "Stages with an earlier stage")


def test_the_figure_is_written_as_a_png(tmp_path):
    path = tmp_path / "gain.png"

    draw(class_gaps(REPORT, "Stages with an earlier stage"), path)

    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_only_a_gap_of_more_than_five_hundredths_is_coloured():
    assert bar_colour(-0.30) == BETTER
    assert bar_colour(0.11) == WORSE
    assert bar_colour(-0.05) == NEUTRAL
    assert bar_colour(-0.01) == NEUTRAL
    assert bar_colour(0.04) == NEUTRAL


def test_the_report_is_found_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert REPORT_PATH.is_absolute()
    assert REPORT_PATH.exists()
