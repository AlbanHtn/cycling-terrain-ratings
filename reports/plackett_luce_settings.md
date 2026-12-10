# Settings of the Plackett-Luce rating

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "The Plackett-Luce rating". Written by `uv run python -m cycling_ratings.tuning_plackett_luce`.

## Synthetic peloton

36 settings on pelotons with deviations by class, seeds 100 to 104: their lowest Spearman correlation goes from 0.6685 to 0.9658. Without deviations the best is 0.6712. Chosen among those with deviations: prior = 0.5, rho = 1.

With it, on seeds 0 to 4, the lowest correlation of each peloton is 0.9658, 0.9622, 0.9668, 0.9709, 0.9588 (0.9 asked).

## Real races, 2012 to 2018

640 settings, on the stages with an earlier stage. The best one has a rho of 0.25, reads 10 places, with a prior of 4 and a half-life of 5840 days: log loss of the winner 3.7432, beta 1.064. On the same finishes the reference has 4.0944 and the floor 5.0044; the Elos with the settings they use have global Elo 4.0528, Elo by terrain 3.8200. A rho of 0 is the global model. These figures are in sample, and each line is the best of many settings: they do not say which model forecasts better.

With that setting the same pelotons give 0.7080, 0.7147, 0.8035, 0.7854, 0.7924: 5 of 5 under 0.9. This decides nothing.

## Best setting for each rho

| Rho | Places read | Prior | Half-life, days | Log loss | Beta |
| --- | --- | --- | --- | --- | --- |
| 0 | 3 | 4 | 2920 | 4.0327 | 0.925 |
| 0.25 | 10 | 4 | 5840 | 3.7432 | 1.064 |
| 1 | 3 | 1 | 2920 | 3.7483 | 1.099 |
| 4 | 10 | 1 | 2920 | 3.8033 | 0.970 |

## The 20 best settings

| Rho | Places read | Prior | Half-life, days | Log loss | Beta |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 10 | 4 | 5840 | 3.7432 | 1.064 |
| 0.25 | 10 | 4 | 2920 | 3.7446 | 1.041 |
| 1 | 3 | 1 | 2920 | 3.7483 | 1.099 |
| 0.25 | 10 | 4 | 11680 | 3.7510 | 1.080 |
| 1 | 10 | 1 | 2920 | 3.7514 | 1.166 |
| 1 | 3 | 1 | 5840 | 3.7518 | 1.077 |
| 1 | 10 | 1 | 5840 | 3.7553 | 1.168 |
| 1 | 3 | 1 | 1460 | 3.7558 | 1.124 |
| 1 | 10 | 1 | 1460 | 3.7585 | 1.163 |
| 1 | 3 | 1 | 11680 | 3.7587 | 1.061 |
| 0.25 | 10 | 4 | 1460 | 3.7603 | 1.011 |
| 0.25 | 3 | 4 | 5840 | 3.7646 | 0.928 |
| 1 | 10 | 1 | 11680 | 3.7649 | 1.168 |
| 0.25 | 3 | 4 | 2920 | 3.7653 | 0.929 |
| 0.25 | 3 | 4 | 11680 | 3.7722 | 0.925 |
| 1 | 3 | 1 | none | 3.7766 | 1.037 |
| 1 | 10 | 4 | 5840 | 3.7796 | 0.913 |
| 1 | 10 | 4 | 2920 | 3.7805 | 0.883 |
| 1 | 10 | 1 | 730 | 3.7825 | 1.160 |
| 0.25 | 3 | 4 | 1460 | 3.7827 | 0.923 |
