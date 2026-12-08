# What the gain of the ratings by terrain rests on

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). Stages with an earlier stage, 2012 to 2018, in sample. These figures decide nothing. Written by `uv run python -m cycling_ratings.terrain_checks`.

## Classes given to the model

The setting is that of the Elo by terrain, with a beta of its own for each line.

| Classes | Log loss of the winner | Against one rating |
| --- | --- | --- |
| one rating for all classes | 4.053 | +0.000 |
| classes as built | 3.820 | -0.233 |
| dealt again within each season, seed 0 | 4.164 | +0.111 |
| dealt again within each season, seed 1 | 4.165 | +0.113 |
| dealt again within each season, seed 2 | 4.148 | +0.096 |
| dealt again within each edition, seed 0 | 4.170 | +0.117 |
| dealt again within each edition, seed 1 | 4.158 | +0.105 |
| dealt again within each edition, seed 2 | 4.160 | +0.107 |
| flat and hilly merged | 3.906 | -0.147 |
| only itt and mountain | 3.910 | -0.143 |
| only itt | 4.006 | -0.047 |

## Gain by the way a stage was matched to its page

A stage takes its type from the listed stage its winner points to, by name or by place in the list; a standing without a list has none from a page.

| Stage matched by | Stages | Against one rating |
| --- | --- | --- |
| name | 1075 | -0.259 |
| position | 63 | -0.293 |
| unlisted | 127 | +0.021 |
