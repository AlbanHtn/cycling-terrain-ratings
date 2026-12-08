import polars as pl

from cycling_ratings.announced_check import announced_classes, render, verdict


def finishes():
    return pl.DataFrame(
        {
            "finish_id": ["a", "b", "c", "d", "e", "f"],
            "terrain": ["flat", "hilly", "mountain", "flat", "itt", "cobbles"],
        }
    )


def found():
    return pl.DataFrame(
        {
            "finish_id": ["a", "b", "c", "d"],
            "before": ["flat", "mountain", "ttt", None],
            "outcome": ["same", "changed", "changed", "no type"],
        }
    )


def test_a_listed_stage_takes_the_announced_type_or_none():
    covered, announced = announced_classes(finishes(), found())

    assert covered["terrain"].to_list() == ["flat", "hilly", None, None, "itt", "cobbles"]
    assert announced["terrain"].to_list() == ["flat", "mountain", None, None, "itt", "cobbles"]
    assert announced["finish_id"].equals(finishes()["finish_id"])


def test_the_gain_holds_when_the_whole_interval_is_below_zero():
    assert verdict((-0.2, -0.3, -0.1)) == "the gain holds"
    assert verdict((-0.2, -0.4, 0.01)) == "back to scoping"
    assert verdict((0.2, 0.1, 0.3)) == "back to scoping"


def test_the_report_gives_each_variant_against_the_global_elo():
    means = {"one rating for all classes": 4.05, "types announced before the start": 3.9}
    gains = {"types announced before the start": (-0.15, -0.2, -0.1)}

    report = render(1265, means, gains, edits=(0.03, 0.01, 0.05))

    assert "| types announced before the start | 3.900 | -0.150 | -0.200 to -0.100 |" in report
    assert "| one rating for all classes | 4.050 | - | - |" in report
    assert "+0.030 (+0.010 to +0.050)" in report
    assert "the gain holds" in report
    assert "CC BY-SA" in report
