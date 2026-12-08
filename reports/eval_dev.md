# Reference and floor, 2012 to 2018

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "How forecasts are evaluated". Written by `make eval`.

The reference is a points ranking over 12 months with theta = 0.939. Theta was chosen on the stages with an earlier stage of these seasons, so the figures of the reference are in sample for that one number. Lower is better for the log loss and the Brier score.

## Finishes

| Group | Scored | Winner outside the field | Two winners |
| --- | --- | --- | --- |
| Stages with an earlier stage | 1265 | 6 | 0 |
| One-day races and first stages | 437 | 0 | 0 |

## Stages with an earlier stage

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 1265 | 4.0944 | 0.0596 | 0.319 | 0 | 0.76 | 0.0660 | 0.0647 |
| floor | 1265 | 5.0044 | 0.0623 | - | 1265 | 0.98 | 0.0660 | 0.0647 |

Floor minus reference: log loss +0.9100 (95% interval +0.8287 to +0.9947), Brier +0.0027 (95% interval +0.0021 to +0.0034).

## One-day races and first stages

| Model | Finishes | Log loss of the winner | Brier, top 10 | Spearman, top 20 | Without Spearman | Calibration slope | Mean probability | Share observed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 437 | 3.7334 | 0.0709 | 0.357 | 0 | 0.84 | 0.0781 | 0.0778 |
| floor | 437 | 4.8021 | 0.0784 | - | 437 | 1.01 | 0.0781 | 0.0778 |

Floor minus reference: log loss +1.0687 (95% interval +0.9481 to +1.1883), Brier +0.0075 (95% interval +0.0063 to +0.0088).

## By terrain class

| Group | Class | Finishes | Log loss, reference | Log loss, floor | Brier, reference | Brier, floor | Spearman, reference |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stages with an earlier stage | flat | 316 | 3.6756 | 5.0435 | 0.0541 | 0.0594 | 0.367 |
| Stages with an earlier stage | hilly | 393 | 4.3054 | 5.0235 | 0.0598 | 0.0617 | 0.265 |
| Stages with an earlier stage | mountain | 247 | 4.4693 | 5.0552 | 0.0592 | 0.0598 | 0.313 |
| Stages with an earlier stage | itt | 94 | 4.3744 | 4.9797 | 0.0654 | 0.0645 | 0.285 |
| Stages with an earlier stage | no class | 215 | 3.7710 | 4.8646 | 0.0651 | 0.0697 | 0.369 |
| One-day races and first stages | flat | 132 | 3.5439 | 4.9339 | 0.0608 | 0.0678 | 0.410 |
| One-day races and first stages | hilly | 177 | 3.6708 | 4.6697 | 0.0786 | 0.0894 | 0.373 |
| One-day races and first stages | mountain | 14 | 3.8820 | 4.6675 | 0.0853 | 0.0897 | 0.322 |
| One-day races and first stages | cobbles | 40 | 3.4885 | 4.6869 | 0.0764 | 0.0855 | 0.364 |
| One-day races and first stages | itt | 30 | 4.4077 | 5.0744 | 0.0600 | 0.0589 | 0.202 |
| One-day races and first stages | no class | 44 | 4.2692 | 4.9012 | 0.0678 | 0.0689 | 0.246 |

## Calibration of the reference, top 10

| Group | Probability | Riders | Mean probability | Share observed |
| --- | --- | --- | --- | --- |
| Stages with an earlier stage | 0.00 to 0.02 | 39023 | 0.017 | 0.012 |
| Stages with an earlier stage | 0.02 to 0.05 | 95931 | 0.031 | 0.033 |
| Stages with an earlier stage | 0.05 to 0.10 | 29687 | 0.070 | 0.099 |
| Stages with an earlier stage | 0.10 to 0.20 | 15186 | 0.138 | 0.171 |
| Stages with an earlier stage | 0.20 to 0.30 | 4972 | 0.243 | 0.222 |
| Stages with an earlier stage | 0.30 to 0.50 | 3888 | 0.388 | 0.262 |
| Stages with an earlier stage | 0.50 to 0.70 | 1798 | 0.601 | 0.321 |
| Stages with an earlier stage | 0.70 to 1.00 | 1272 | 0.848 | 0.414 |
| One-day races and first stages | 0.00 to 0.02 | 6704 | 0.017 | 0.012 |
| One-day races and first stages | 0.02 to 0.05 | 28950 | 0.032 | 0.030 |
| One-day races and first stages | 0.05 to 0.10 | 10158 | 0.070 | 0.087 |
| One-day races and first stages | 0.10 to 0.20 | 5684 | 0.138 | 0.174 |
| One-day races and first stages | 0.20 to 0.30 | 1830 | 0.243 | 0.257 |
| One-day races and first stages | 0.30 to 0.50 | 1419 | 0.384 | 0.342 |
| One-day races and first stages | 0.50 to 0.70 | 722 | 0.599 | 0.449 |
| One-day races and first stages | 0.70 to 1.00 | 495 | 0.853 | 0.503 |

## Replay

50 finishes drawn at random were forecast again from tables cut down to what was known before their start: the strengths of the reference are the same to the last bit.
