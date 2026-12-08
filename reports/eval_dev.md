# Forecasts of 2012 to 2018

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "How forecasts are evaluated". Written by `make eval`.

The reference is a points ranking over 12 months. Its theta is 0.939 for the winner and 0.634 for the top 10. All these numbers are chosen on the stages with an earlier stage of 2012 to 2018. The figures of the fitted models are therefore in sample for them. Lower is better for the log loss and the Brier score.

## Finishes

| Group | Scored | Winner outside the field | Two winners |
| --- | --- | --- | --- |
| Stages with an earlier stage | 1265 | 6 | 0 |
| One-day races and first stages | 437 | 0 | 0 |

## Stages with an earlier stage

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 1265 | 4.0944 | 0.0575 | 0.319 | 0 | 1.17 | 0.0660 | 0.0647 |
| floor | 1265 | 5.0044 | 0.0623 | - | 1265 | 0.98 | 0.0660 | 0.0647 |

- floor minus reference: log loss +0.9100 (95% interval +0.8287 to +0.9947), Brier +0.0048 (95% interval +0.0044 to +0.0053).

## One-day races and first stages

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 437 | 3.7334 | 0.0699 | 0.357 | 0 | 1.27 | 0.0781 | 0.0778 |
| floor | 437 | 4.8021 | 0.0784 | - | 437 | 1.01 | 0.0781 | 0.0778 |

- floor minus reference: log loss +1.0687 (95% interval +0.9481 to +1.1883), Brier +0.0085 (95% interval +0.0077 to +0.0094).

## By terrain class

| Group | Class | Finishes | Log loss, reference | Log loss, floor | Brier, reference | Brier, floor | Spearman, reference |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stages with an earlier stage | flat | 316 | 3.6756 | 5.0435 | 0.0533 | 0.0594 | 0.367 |
| Stages with an earlier stage | hilly | 393 | 4.3054 | 5.0235 | 0.0574 | 0.0617 | 0.265 |
| Stages with an earlier stage | mountain | 247 | 4.4693 | 5.0552 | 0.0563 | 0.0598 | 0.313 |
| Stages with an earlier stage | itt | 94 | 4.3744 | 4.9797 | 0.0617 | 0.0645 | 0.285 |
| Stages with an earlier stage | no class | 215 | 3.7710 | 4.8646 | 0.0633 | 0.0697 | 0.369 |
| One-day races and first stages | flat | 132 | 3.5439 | 4.9339 | 0.0602 | 0.0678 | 0.410 |
| One-day races and first stages | hilly | 177 | 3.6708 | 4.6697 | 0.0783 | 0.0894 | 0.373 |
| One-day races and first stages | mountain | 14 | 3.8820 | 4.6675 | 0.0819 | 0.0897 | 0.322 |
| One-day races and first stages | cobbles | 40 | 3.4885 | 4.6869 | 0.0755 | 0.0855 | 0.364 |
| One-day races and first stages | itt | 30 | 4.4077 | 5.0744 | 0.0567 | 0.0589 | 0.202 |
| One-day races and first stages | no class | 44 | 4.2692 | 4.9012 | 0.0648 | 0.0689 | 0.246 |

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

## Replay

50 finishes drawn at random were forecast again from tables cut down to what was known before their start: the strengths of every model are the same to the last bit.
