import polars as pl
from test_eval_report import make_tables

from cycling_ratings.eval_report import rankings_of, wanted_finishes
from cycling_ratings.ratings.elo import Setting
from cycling_ratings.terrain_checks import dealt_again, losses, relabelled, render


def finishes():
    return pl.DataFrame(
        {
            "finish_id": [f"f{number}" for number in range(8)],
            "terrain": ["flat", "hilly", "itt", None, "mountain", "cobbles", "flat", None],
        }
    )


def test_classes_are_dealt_again_inside_each_group_only():
    groups = ["a"] * 4 + ["b"] * 4

    dealt = dealt_again(finishes(), groups, seed=0)

    for start in (0, 4):
        before = finishes()["terrain"].to_list()[start : start + 4]
        after = dealt["terrain"].to_list()[start : start + 4]
        assert sorted(map(str, after)) == sorted(map(str, before))
    assert dealt["terrain"].to_list() != finishes()["terrain"].to_list()
    assert dealt.equals(dealt_again(finishes(), groups, seed=0))
    assert dealt["finish_id"].equals(finishes()["finish_id"])


def test_a_class_is_renamed_or_dropped():
    renamed = relabelled(finishes(), {"hilly": "flat", "itt": None})

    assert renamed["terrain"].to_list() == [
        "flat",
        "flat",
        None,
        None,
        "mountain",
        "cobbles",
        "flat",
        None,
    ]


def test_every_finish_that_is_fitted_on_has_a_loss():
    tables = make_tables()
    fitting = wanted_finishes(tables, range(2012, 2013))
    later = [finish for finish in fitting if not finish.endswith("-01")]

    found = losses(tables, Setting(step=4, rho=1), fitting, rankings_of(tables, fitting))

    assert sorted(found) == later
    assert all(loss > 0 for loss in found.values())


def test_the_report_gives_the_gain_of_each_variant_over_the_global_elo():
    means = {"one rating for all classes": 4.05, "classes as built": 3.82, "dealt again": 4.16}
    by_check = {"name": (1000, -0.25), "position": (60, -0.3)}

    report = render(means, by_check)

    assert "| classes as built | 3.820 | -0.230 |" in report
    assert "| dealt again | 4.160 | +0.110 |" in report
    assert "| position | 60 | -0.300 |" in report
