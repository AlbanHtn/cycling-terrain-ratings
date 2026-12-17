# Model card: Plackett-Luce rating by terrain

Every figure below comes from a report in `reports/`, named beside it, and every rule from an entry
of `docs/decisions.md`. Where the two disagree, the report is what was run.

## What it is

A rating of each rider for each of five terrain classes (flat, hilly, mountain, individual time
trial, cobbles), read finish by finish from the results of men's elite one-day races, road stages
and individual time trials, 2010 to 2021, first tier (ProTour and World Tour) and second tier (.HC,
then ProSeries). Team time trials, general classifications, women's races and other disciplines are
out.

- A rider has a global rating and, for each class, a deviation from it. Each has a variance.
- A finish is read as a Plackett-Luce ranking of the first 10 places. The new ratings are the mode of
  that likelihood times the prior, with a normal approximation (Laplace) for the variance. A rating
  drifts back to 0 with a half-life of 5,840 days. The details are in "The Plackett-Luce rating".
- The strength of a rider in a race is their rating plus the deviation of the class of the race, times
  a beta. The probability of winning uses a beta of 1.064; the probabilities of the podium and of the
  top 10 use that beta times 0.801.
- Setting: prior 4, 10 places read, half-life 5,840 days, deviation prior 0.25 times the rating prior.
  It and both betas were chosen on the seasons 2012 to 2018, before 2019 was scored. They are checked
  in every run by `frozen.py`.

The same model draws races in the simulator (`simulate_race.py`): a Gumbel noise added to the log
strengths and a sort is an exact draw of the model.

## What it is for

Forecasting, before a race or a stage, the chance of each rider to win, to reach the podium and to
finish in the top 10, and replaying a past stage race many times from the ratings of its start to
compare the wins expected with the wins that happened.

It is not for betting, for a rider's value, or for any claim on one rider's strength on one terrain
(see "What the evidence does not cover").

## Data

- Results: UCI race results, Jesse Korf, [doi:10.17632/mkzht8948x](https://doi.org/10.17632/mkzht8948x),
  CC BY 4.0, file extracted on 2021-10-08.
- Dates and stage types: English Wikipedia through the MediaWiki API, CC BY-SA 4.0. The table of
  stage types is published in `terrain/` under that licence. One-day races are classed by a
  catalogue written by hand, `src/cycling_ratings/one_day_races.csv`.
- No other source. Nothing is scraped.

| Seasons | Role |
| --- | --- |
| 2010 to 2011 | warm-up, not scored |
| 2012 to 2018 | development: every setting and number is chosen here |
| 2019 | tuning: Plackett-Luce is scored once and retained |
| 2020 | buffer: ratings are updated, nothing scored |
| 2021 | test, read once by `scripts/evaluate_test.py` |

## How it was evaluated

A forecast for a race uses only what is dated before its start. A sample of 50 finishes is
replayed on tables cut at its date, and the run stops if one forecast changes. Every figure is given
with a reference, a points ranking over the last 12 months with its own two numbers fitted on the
same seasons, and with a uniform floor. Intervals are at 95% and resample whole editions (10,000
draws, seed 0). Lower is better for the log loss of the winner and the Brier score of the top 10.

The criteria are read on the stages that have an earlier stage in the same race (their field is known
before the start). The one-day races and first stages form a second group, given beside them. Each
criterion was written before the season it is read on:

| Criterion | What it asks | Read on |
| --- | --- | --- |
| C1 | The Elo by terrain beats the reference on the log loss of the winner | 2019 |
| C2 | The Elo by terrain beats the global Elo, otherwise the split by terrain is dropped | 2019 |
| C3 | Plackett-Luce is below the reference on the log loss of the winner and the Brier score of the top 10, with an interval that excludes 0 | 2021, once |
| C4 | The calibration slope of the top 10 is between 0.8 and 1.2 | 2021 |
| C5 | A synthetic peloton gives back known strengths (Spearman 0.9 or more) and simulated frequencies within 1 point of the exact ones | before real data |

### Test season, 2021 (`reports/eval_2021.md`)

184 stages with an earlier stage were scored; 1 more was left out because its winner was outside the
field.

| Model | Log loss of the winner | Brier, top 10 | Calibration slope |
| --- | --- | --- | --- |
| floor | 4.9803 | 0.0642 | 1.04 |
| reference | 3.8776 | 0.0587 | 1.21 (1.13 to 1.33) |
| Elo | 3.7383 | 0.0589 | 1.10 (1.02 to 1.22) |
| Elo by terrain | 3.5596 | 0.0516 | 1.04 (0.98 to 1.11) |
| Plackett-Luce | 3.4969 | 0.0510 | 1.03 (0.97 to 1.10) |

- C3 is met. Plackett-Luce minus the reference: log loss -0.3807 (-0.5544 to -0.1965), Brier -0.0078
  (-0.0090 to -0.0067).
- C4 is met. The calibration slope of the top 10 is 1.03 (0.97 to 1.10), within 0.8 to 1.2.
- Plackett-Luce minus the Elo by terrain, deciding nothing: log loss -0.0627 (-0.1073 to -0.0208),
  Brier -0.0007 (-0.0010 to -0.0003). The Elo by terrain already holds most of the gain over the
  reference: -0.3179 of the -0.3807 on the log loss (84%) and -0.0071 of the -0.0078 on the Brier
  score (91%).

### Tuning season, 2019 (`reports/eval_2019.md`)

220 stages with an earlier stage. Plackett-Luce: log loss 3.4763, Brier 0.0540, slope 1.02 (0.95 to
1.09); reference 3.8467 and 0.0614. Plackett-Luce minus the Elo by terrain: -0.0540 (-0.1127 to
+0.0055), an interval that holds 0. It was retained on the sign of that mean, by a rule written
before the score. The Elo by terrain beat the global Elo and the reference (C1, C2).

## What the evidence does not cover

1. One season, and a partial one. The test is 2021 alone. The file was extracted on 2021-10-08 and
   its last edition ends on 2021-09-21, so the autumn is missing. Three races are named in the
   audit as having no row, and they are not alike (dates from the English Wikipedia pages of the
   races): Paris-Roubaix was run on 2021-10-03, before the extraction, and its absence is not
   explained; Il Lombardia was run on 2021-10-09, after it; the Tour Down Under of 2021 was cancelled.
   The Tour of Norway has no date and is out. The results of 2021 were public before the choices
   were fixed: what separates them is the guard and the order of the commits.
2. Where the gain comes from. Against the reference, summed over the 184 stages, the log loss of
   Plackett-Luce is lower by 26.9 on flat, 24.0 on mountain and 27.0 on the 17 individual time
   trials, and higher by 7.9 on the 69 hilly stages, the largest class (3.9220 against 3.8082 for the
   reference and 3.6995 for the global Elo). Most of the gain over the reference is already in the
   Elo by terrain (see above). What Plackett-Luce adds to it is concentrated: about 70% of that
   difference is in the 17 time trials, and the interval that excludes 0 rests largely on them. In
   the second tier (64 stages) it holds 0: -0.0610 (-0.1602 to +0.0373).
3. One-day races are conditional on finishing. The field of a one-day race or of a first stage is
   the riders classified at the finish, which is known only after the start. For these 62 finishes,
   Plackett-Luce minus the reference is -0.1967 on the log loss, with an interval from -0.4741 to
   +0.0971, which holds 0, and -0.0035 on the Brier score (-0.0058 to -0.0012), which does not. The
   slope is 0.93 (0.83 to 1.05), compatible with 1 and with 0.8. Because of the field, these figures
   neither show nor refute the model on a field known before the start. The classics are not
   evaluated, and they are what the product aims at.
4. Favourites are over-estimated. Riders given 0.7 or more for the top 10 finish there 73.6% of the
   time for a mean of 0.810 on the 2021 stages with an earlier stage (144 riders), 69.5% for 0.819 in
   the one-day group (59), and 71.1% for 0.824 on 2019 (166). These shares have no interval. The
   slope of 1.03 does not show the gap; a plausible reason is that it rests mostly on the mass of
   low probabilities, which was not tested.
5. Ratings by terrain are not shown to be right for one rider. C5 asks a synthetic peloton to give
   back known strengths (Spearman 0.9 or more). The setting that passed it (prior 0.5, deviation prior
   1, correlations 0.959 to 0.971) is not the setting retained on real races, which gives 0.708 to
   0.804 on the same pelotons. Nothing is claimed on the deviation of a given rider by terrain, and
   the uncertainty of the ratings, which the simulator can use, has no check. It is off by default.
6. Stage types come from pages written later. Types are read from Wikipedia as it is now; for 2021,
   the last revision before the start agrees with it for 205 of 220 types, differs for 6, and has no
   revision for 9. In 2019 many had changed after the races. The line of the report on the confirmed
   types alone covers 174 of the 184 stages, so it is not an independent check.
7. Results are as amended since. Disqualifications are retroactive in the file, so some fields,
   ratings and outcomes use decisions taken after a race. A rider is identified by name, country and
   age; one rider is known to have two identifiers, with two countries, on 23 finishes of 2017 and
   2018, and is counted twice in their fields.
8. The reference is weak. It is a points ranking over 12 months, not an expert's or a market's
   forecast, and nothing here says how the model compares with them.

## Limits of the simulator

Riders are independent: no team tactics, no breakaway, no fatigue, no withdrawal during a stage race.
Ratings are those of the start and are not updated during the race, and each stage is drawn on its
own. The probability of winning and the stage wins use the beta of the winner; the probabilities of
the podium and of the top 10 use the top-10 beta.

C4 checked that beta on forecasts that update the ratings after each stage of a race. The simulator
does not, so C4 does not cover its places, and its stage wins have not been compared with the real
ones beyond showing both side by side. The field is the riders classified in the first stage, known
only after the start: the first stage is conditional on finishing, and riders who withdraw later stay
in the field of the following stages.

## How to reproduce

`docs/reproducing.md`. The setting of Plackett-Luce is chosen again by `make ratings-plackett-luce`,
and its figures on 2012 to 2018 are checked by `make check-plackett-luce`; those of 2019 come out of
`make eval`. The test season was read once; `scripts/evaluate_test.py` refuses to write
`reports/eval_2021.md` again. The run, a first stop at the staging checks and its correction are
told in `docs/decisions.md`, "A first run of the test season stopped at the staging checks".

## Attribution

Results: UCI race results by Jesse Korf, CC BY 4.0. Stage types and race dates: English Wikipedia,
CC BY-SA 4.0; the derived table in `terrain/` is under the same licence.
