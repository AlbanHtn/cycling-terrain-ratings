# Forecasts of 2012 to 2018

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "How forecasts are evaluated". Written by `make eval`.

The reference is a points ranking over 12 months. Its theta is 0.939 for the winner and 0.634 for the top 10. The beta of elo is 1.836, and for the top 10 it is multiplied by 0.638. The beta of elo_terrain is 1.591, and for the top 10 it is multiplied by 0.806. All these numbers are chosen on the stages with an earlier stage of 2012 to 2018. The figures of the fitted models are therefore in sample for them. The setting of each Elo is also the best of those of `reports/elo_settings.md` or `reports/elo_terrain_settings.md` on those seasons, which the reference has no match for. Lower is better for the log loss and the Brier score.

## Finishes

| Group | Scored | Winner outside the field | Two winners |
| --- | --- | --- | --- |
| Stages with an earlier stage | 1265 | 6 | 0 |
| One-day races and first stages | 437 | 0 | 0 |

## Stages with an earlier stage

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 1265 | 4.0944 | 0.0575 | 0.319 | 0 | 1.17 (1.15 to 1.20) | 0.0660 | 0.0647 |
| elo | 1265 | 4.0528 | 0.0580 | 0.299 | 0 | 1.07 (1.04 to 1.11) | 0.0660 | 0.0647 |
| elo_terrain | 1265 | 3.8200 | 0.0525 | 0.359 | 0 | 1.00 (0.97 to 1.03) | 0.0660 | 0.0647 |
| floor | 1265 | 5.0044 | 0.0623 | - | 1265 | 0.98 | 0.0660 | 0.0647 |

- elo minus reference: log loss -0.0416 (95% interval -0.0872 to +0.0037), Brier +0.0005 (95% interval +0.0002 to +0.0008).
- elo_terrain minus reference: log loss -0.2744 (95% interval -0.3404 to -0.2067), Brier -0.0050 (95% interval -0.0055 to -0.0044).
- floor minus reference: log loss +0.9100 (95% interval +0.8287 to +0.9947), Brier +0.0048 (95% interval +0.0044 to +0.0053).
- elo_terrain minus elo: log loss -0.2328 (95% interval -0.2850 to -0.1788), Brier -0.0055 (95% interval -0.0059 to -0.0050).

## One-day races and first stages

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 437 | 3.7334 | 0.0699 | 0.357 | 0 | 1.27 (1.23 to 1.32) | 0.0781 | 0.0778 |
| elo | 437 | 3.6802 | 0.0705 | 0.326 | 0 | 1.24 (1.19 to 1.28) | 0.0781 | 0.0778 |
| elo_terrain | 437 | 3.5131 | 0.0663 | 0.372 | 0 | 1.00 (0.96 to 1.04) | 0.0781 | 0.0778 |
| floor | 437 | 4.8021 | 0.0784 | - | 437 | 1.01 | 0.0781 | 0.0778 |

- elo minus reference: log loss -0.0532 (95% interval -0.1191 to +0.0146), Brier +0.0006 (95% interval +0.0001 to +0.0011).
- elo_terrain minus reference: log loss -0.2203 (95% interval -0.3045 to -0.1350), Brier -0.0036 (95% interval -0.0044 to -0.0027).
- floor minus reference: log loss +1.0687 (95% interval +0.9481 to +1.1883), Brier +0.0085 (95% interval +0.0077 to +0.0094).
- elo_terrain minus elo: log loss -0.1671 (95% interval -0.2407 to -0.0947), Brier -0.0042 (95% interval -0.0049 to -0.0034).

## By terrain class

| Group | Class | Finishes | Log loss, reference | Log loss, elo | Log loss, elo_terrain | Log loss, floor | Brier, reference | Brier, elo | Brier, elo_terrain | Brier, floor | Spearman, reference | Spearman, elo | Spearman, elo_terrain |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Stages with an earlier stage | flat | 316 | 3.6756 | 3.4309 | 3.1777 | 5.0435 | 0.0533 | 0.0527 | 0.0456 | 0.0594 | 0.367 | 0.364 | 0.487 |
| Stages with an earlier stage | hilly | 393 | 4.3054 | 4.3935 | 4.3841 | 5.0235 | 0.0574 | 0.0584 | 0.0565 | 0.0617 | 0.265 | 0.241 | 0.253 |
| Stages with an earlier stage | mountain | 247 | 4.4693 | 4.4581 | 3.9835 | 5.0552 | 0.0563 | 0.0569 | 0.0476 | 0.0598 | 0.313 | 0.306 | 0.330 |
| Stages with an earlier stage | itt | 94 | 4.3744 | 4.1062 | 3.0316 | 4.9797 | 0.0617 | 0.0614 | 0.0513 | 0.0645 | 0.285 | 0.285 | 0.412 |
| Stages with an earlier stage | no class | 215 | 3.7710 | 3.8553 | 3.8898 | 4.8646 | 0.0633 | 0.0649 | 0.0618 | 0.0697 | 0.369 | 0.307 | 0.378 |
| One-day races and first stages | flat | 132 | 3.5439 | 3.3282 | 3.1620 | 4.9339 | 0.0602 | 0.0597 | 0.0541 | 0.0678 | 0.410 | 0.403 | 0.448 |
| One-day races and first stages | hilly | 177 | 3.6708 | 3.7543 | 3.6346 | 4.6697 | 0.0783 | 0.0797 | 0.0767 | 0.0894 | 0.373 | 0.320 | 0.356 |
| One-day races and first stages | mountain | 14 | 3.8820 | 3.6533 | 3.4368 | 4.6675 | 0.0819 | 0.0802 | 0.0779 | 0.0897 | 0.322 | 0.275 | 0.260 |
| One-day races and first stages | cobbles | 40 | 3.4885 | 3.6174 | 3.4000 | 4.6869 | 0.0755 | 0.0782 | 0.0713 | 0.0855 | 0.364 | 0.305 | 0.398 |
| One-day races and first stages | itt | 30 | 4.4077 | 4.2636 | 3.4553 | 5.0744 | 0.0567 | 0.0565 | 0.0506 | 0.0589 | 0.202 | 0.193 | 0.329 |
| One-day races and first stages | no class | 44 | 4.2692 | 4.1057 | 4.2439 | 4.9012 | 0.0648 | 0.0648 | 0.0636 | 0.0689 | 0.246 | 0.249 | 0.242 |

## Calibration of the top 10, reference

| Group | Probability | Riders | Mean probability | Share observed |
| --- | --- | --- | --- | --- |
| Stages with an earlier stage | 0.00 to 0.02 | 16 | 0.020 | 0.000 |
| Stages with an earlier stage | 0.02 to 0.05 | 112110 | 0.036 | 0.022 |
| Stages with an earlier stage | 0.05 to 0.10 | 53256 | 0.068 | 0.079 |
| Stages with an earlier stage | 0.10 to 0.20 | 18690 | 0.135 | 0.184 |
| Stages with an earlier stage | 0.20 to 0.30 | 4401 | 0.242 | 0.253 |
| Stages with an earlier stage | 0.30 to 0.50 | 2419 | 0.380 | 0.334 |
| Stages with an earlier stage | 0.50 to 0.70 | 865 | 0.539 | 0.421 |
| One-day races and first stages | 0.00 to 0.02 | 1 | 0.020 | 0.000 |
| One-day races and first stages | 0.02 to 0.05 | 26031 | 0.038 | 0.022 |
| One-day races and first stages | 0.05 to 0.10 | 19256 | 0.068 | 0.063 |
| One-day races and first stages | 0.10 to 0.20 | 7423 | 0.137 | 0.180 |
| One-day races and first stages | 0.20 to 0.30 | 1775 | 0.242 | 0.312 |
| One-day races and first stages | 0.30 to 0.50 | 1050 | 0.373 | 0.437 |
| One-day races and first stages | 0.50 to 0.70 | 405 | 0.561 | 0.489 |
| One-day races and first stages | 0.70 to 1.00 | 21 | 0.768 | 0.667 |

## Calibration of the top 10, elo

| Group | Probability | Riders | Mean probability | Share observed |
| --- | --- | --- | --- | --- |
| Stages with an earlier stage | 0.00 to 0.02 | 15059 | 0.017 | 0.012 |
| Stages with an earlier stage | 0.02 to 0.05 | 86443 | 0.033 | 0.030 |
| Stages with an earlier stage | 0.05 to 0.10 | 62512 | 0.069 | 0.062 |
| Stages with an earlier stage | 0.10 to 0.20 | 19051 | 0.137 | 0.165 |
| Stages with an earlier stage | 0.20 to 0.30 | 5546 | 0.243 | 0.268 |
| Stages with an earlier stage | 0.30 to 0.50 | 2764 | 0.370 | 0.331 |
| Stages with an earlier stage | 0.50 to 0.70 | 363 | 0.565 | 0.438 |
| Stages with an earlier stage | 0.70 to 1.00 | 19 | 0.733 | 0.579 |
| One-day races and first stages | 0.00 to 0.02 | 1888 | 0.017 | 0.007 |
| One-day races and first stages | 0.02 to 0.05 | 21954 | 0.035 | 0.027 |
| One-day races and first stages | 0.05 to 0.10 | 21531 | 0.070 | 0.061 |
| One-day races and first stages | 0.10 to 0.20 | 7124 | 0.137 | 0.162 |
| One-day races and first stages | 0.20 to 0.30 | 2072 | 0.242 | 0.297 |
| One-day races and first stages | 0.30 to 0.50 | 1121 | 0.373 | 0.455 |
| One-day races and first stages | 0.50 to 0.70 | 240 | 0.576 | 0.562 |
| One-day races and first stages | 0.70 to 1.00 | 32 | 0.766 | 0.688 |

## Calibration of the top 10, elo_terrain

| Group | Probability | Riders | Mean probability | Share observed |
| --- | --- | --- | --- | --- |
| Stages with an earlier stage | 0.00 to 0.02 | 67299 | 0.010 | 0.012 |
| Stages with an earlier stage | 0.02 to 0.05 | 56257 | 0.033 | 0.029 |
| Stages with an earlier stage | 0.05 to 0.10 | 35530 | 0.069 | 0.060 |
| Stages with an earlier stage | 0.10 to 0.20 | 18408 | 0.140 | 0.146 |
| Stages with an earlier stage | 0.20 to 0.30 | 6921 | 0.243 | 0.259 |
| Stages with an earlier stage | 0.30 to 0.50 | 5033 | 0.378 | 0.391 |
| Stages with an earlier stage | 0.50 to 0.70 | 1707 | 0.580 | 0.561 |
| Stages with an earlier stage | 0.70 to 1.00 | 602 | 0.794 | 0.686 |
| One-day races and first stages | 0.00 to 0.02 | 16461 | 0.011 | 0.010 |
| One-day races and first stages | 0.02 to 0.05 | 16213 | 0.033 | 0.032 |
| One-day races and first stages | 0.05 to 0.10 | 11598 | 0.071 | 0.066 |
| One-day races and first stages | 0.10 to 0.20 | 6404 | 0.139 | 0.148 |
| One-day races and first stages | 0.20 to 0.30 | 2457 | 0.245 | 0.265 |
| One-day races and first stages | 0.30 to 0.50 | 1872 | 0.382 | 0.390 |
| One-day races and first stages | 0.50 to 0.70 | 659 | 0.583 | 0.563 |
| One-day races and first stages | 0.70 to 1.00 | 298 | 0.799 | 0.664 |

## Replay

50 finishes drawn at random were forecast again from tables cut down to what was known before their start: the strengths of every model are the same to the last bit.
