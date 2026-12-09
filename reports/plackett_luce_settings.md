# Settings of the Plackett-Luce rating

Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "The Plackett-Luce rating". Written by `uv run python -m cycling_ratings.tuning_plackett_luce`.

## Synthetic peloton

36 settings on pelotons with deviations by class, seeds 100 to 104: their lowest Spearman correlation goes from 0.6685 to 0.9658. Without deviations the best is 0.6712. Chosen among those with deviations: prior = 0.5, rho = 1.

With it, on seeds 0 to 4, the lowest correlation of each peloton is 0.9658, 0.9622, 0.9668, 0.9709, 0.9588 (0.9 asked).
