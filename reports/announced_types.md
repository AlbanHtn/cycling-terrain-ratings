# The ratings by terrain with the types announced before the races

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). 1265 stages with an earlier stage, 2012 to 2018, in sample. The rule is in `docs/decisions.md`, "How the types announced before the races are measured on 2012 to 2018". Written by `uv run python -m cycling_ratings.announced_check`.

| Classes | Log loss of the winner | Against one rating | 95% interval |
| --- | --- | --- | --- |
| one rating for all classes | 4.053 | - | - |
| types read today, as built | 3.820 | -0.233 | -0.285 to -0.179 |
| types read today, where a type was announced | 3.908 | -0.145 | -0.198 to -0.090 |
| types announced before the start | 3.931 | -0.122 | -0.172 to -0.069 |

The intervals resample whole editions. Types announced before the start against types read today on the same stages, which is what the later edits are worth: +0.024 (+0.008 to +0.041).

Verdict: the gain holds.
