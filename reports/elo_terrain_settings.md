# Settings of the Elo by terrain

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "The Elo by terrain" and "The grids of the Elo by terrain". Written by `make ratings`.

## Synthetic peloton

44 settings on pelotons with deviations by class, seeds 100 to 104: their lowest Spearman correlation goes from 0.6833 to 0.9569. Chosen: step = 0.5, rho = 4.

With it, on seeds 0 to 4, the lowest correlation of each peloton is 0.9554, 0.9479, 0.9580, 0.9614, 0.9561 (0.9 asked).

That check hands the model the whole finishing order, and so does not cover the setting chosen on real races below. With that setting the same pelotons give 0.7078, 0.7263, 0.8105, 0.7902, 0.7905: 5 of 5 under 0.9.

## Real races, 2012 to 2018

600 settings, on the stages with an earlier stage. The best one has a rho of 1, reads 10 places, with a step of 2 and a half-life of 1460 days: log loss of the winner 3.8200, beta 1.591. On the same finishes the reference has 4.0944 and the floor 5.0044. A rho of 0 is the global Elo. These figures are in sample, and each line is the best of many settings: they do not say which model forecasts better.

## Best setting for each rho

| Rho | Places read | Step | Half-life, days | Log loss | Beta |
| --- | --- | --- | --- | --- | --- |
| 0 | 3 | 2 | 730 | 4.0528 | 1.836 |
| 0.25 | 10 | 8 | 2920 | 3.8206 | 1.374 |
| 1 | 10 | 2 | 1460 | 3.8200 | 1.591 |
| 4 | 10 | 2 | 2920 | 3.8470 | 1.312 |

## The 20 best settings

| Rho | Places read | Step | Half-life, days | Log loss | Beta |
| --- | --- | --- | --- | --- | --- |
| 1 | 10 | 2 | 1460 | 3.8200 | 1.591 |
| 0.25 | 10 | 8 | 2920 | 3.8206 | 1.374 |
| 1 | 10 | 2 | 2920 | 3.8280 | 1.533 |
| 1 | 10 | 2 | 730 | 3.8293 | 1.674 |
| 0.25 | 10 | 8 | 1460 | 3.8314 | 1.387 |
| 1 | 10 | 8 | 2920 | 3.8319 | 1.198 |
| 1 | 3 | 2 | 730 | 3.8353 | 1.812 |
| 1 | 3 | 2 | 1460 | 3.8354 | 1.668 |
| 1 | 10 | 8 | 1460 | 3.8456 | 1.200 |
| 4 | 10 | 2 | 2920 | 3.8470 | 1.312 |
| 4 | 10 | 2 | 1460 | 3.8504 | 1.337 |
| 1 | 3 | 2 | 2920 | 3.8514 | 1.569 |
| 0.25 | 10 | 32 | 2920 | 3.8568 | 1.024 |
| 4 | 3 | 2 | 1460 | 3.8625 | 1.406 |
| 0.25 | 10 | 8 | 730 | 3.8647 | 1.401 |
| 4 | 10 | 0.5 | 1460 | 3.8656 | 1.760 |
| 4 | 10 | 0.5 | 730 | 3.8658 | 1.901 |
| 1 | 10 | 2 | 365 | 3.8658 | 1.779 |
| 1 | 3 | 2 | 365 | 3.8707 | 1.989 |
| 4 | 3 | 2 | 2920 | 3.8707 | 1.336 |
