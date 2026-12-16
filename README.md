# Cycling Terrain Ratings

Before a one-day race or a stage starts, what is each rider's probability of winning, finishing on
the podium or in the top 10, given the terrain?

Data: [UCI race results](https://doi.org/10.17632/mkzht8948x) by Jesse Korf (CC BY 4.0) and race dates and
stage types from [Wikipedia](https://en.wikipedia.org) (CC BY-SA 4.0). Nothing is scraped.

## The answer, so far

**[Try the app](https://cycling-terrain-ratings.streamlit.app/)**: what the model gave each rider for a
race of 2012 to 2020, and what happened. It is hosted on a free plan and sleeps after 12 hours without
a visit; the button on the page wakes it.

A Plackett-Luce rating, one per rider plus a deviation for each of five terrain classes, forecasts
stages better than a points ranking over the last 12 months. On the 2021 season, which was scored once,
on the 184 stages that have an earlier stage in the same race:

| | Log loss of the winner | Brier score, top 10 |
| --- | --- | --- |
| Uniform floor | 4.98 | 0.0642 |
| Points ranking (the reference) | 3.88 | 0.0587 |
| Plackett-Luce by terrain | 3.50 | 0.0510 |

The difference with the reference is -0.38 on the log loss (95% interval -0.55 to -0.20) and -0.0078
on the Brier score (-0.0090 to -0.0067). The calibration slope of the top 10 is 1.03 (0.97 to 1.10).

That answer is for stages whose field is known before the start. For one-day races, which the
question asks about, there is none yet: their field in the data is the riders who finished, and the
62 such finishes of 2021 are given apart in `reports/eval_2021.md`.

Most of the gain over the reference is already in the Elo by terrain, a simpler rating with the
same split by terrain: -0.32 of the -0.38 on the log loss, and -0.0071 of the -0.0078 on the Brier score.
Plackett-Luce adds -0.06 and -0.0007.

![Log loss of the winner, Plackett-Luce minus the reference and minus the Elo by terrain, by terrain class, 2021. Below 0 favours Plackett-Luce. Against the reference: flat -0.55, hilly +0.11, mountain -0.49, time trial -1.59. Against the Elo by terrain: -0.04, -0.01, -0.01, -0.47.](docs/figures/gain_by_class.png)

Bars are means over classes of unequal size (49, 69, 49 and 17 stages), without an interval by
class. Gaps within 0.05 of 0 are grey.

The same model draws races: `simulate_race.py` replays a stage race many times from the ratings of
its start and sets the stage wins expected beside the ones that happened.

## How I know

- The data is split by season. 2012 to 2018 chooses every setting and number, 2019 is scored once,
  2020 only updates the ratings, and 2021 is read by a single script, `scripts/evaluate_test.py`,
  which refuses to write its report twice. A test checks that nothing else reads it.
- A forecast for a race uses only what is dated before its start. Before each score, a sample of
  finishes is replayed on tables cut at its date, and the run stops if a forecast changes.
- Every figure comes with the reference and the floor, and an interval that resamples whole editions.
- Before touching real races, each model is tested on a synthetic peloton whose strengths are known.
- The setting and numbers of the retained model are fixed in `src/cycling_ratings/frozen.py`, and a
  run that finds others stops. The decisions, dead ends included, are in `docs/decisions.md`, the full
  figures in `reports/`, and the limits in `model_card.md`.

## Where it breaks

- The test is one season, and a partial one: the file was extracted on 2021-10-08 and stops at
  2021-09-21. Paris-Roubaix (2021-10-03) has no row, for a reason not established; Il Lombardia
  (2021-10-09) came after the extraction; the Tour Down Under was cancelled. Its results were public
  before the choices were fixed.
- The gain is not spread over the terrain classes. In 2021 the log loss is below the reference's for
  flat, mountain and time trial stages, by about the same total on each, and above it for hilly
  stages, the largest class (69 stages). What Plackett-Luce adds to the Elo by terrain is
  concentrated: about 70% of it is in 17 time trials.
- Favourites are over-estimated. Riders given 0.7 or more for the top 10 finish there 74% of the time
  for a mean of 0.81 (144 riders in 2021), 70% for 0.82 among the one-day finishes of 2021, and 71%
  for 0.82 in 2019. These shares have no interval, and why the calibration slope does not show the
  gap was not tested.
- One-day races are not evaluated as forecasts: their field is the riders who finished, which is
  known only after the start. On the 62 finishes of 2021 the log loss gain over the reference holds
  0 and the Brier gain does not, so they neither show nor refute the model.
- With the setting retained, a synthetic peloton gives back the strengths with a correlation of 0.71
  to 0.80, where 0.9 was asked. Nothing is claimed on one rider's strength on one terrain, and the
  uncertainty of the ratings is not checked.
- Stage types are read from Wikipedia pages written after the races, and disqualifications are
  retroactive in the results file.
- The reference is a points ranking, not an expert's or a market's forecast.
- Riders are independent in the simulator: no team tactics, no breakaway, no fatigue, no withdrawal.
  Its ratings do not update during a race, its field is the riders classified in the first stage, and
  the check of the top-10 probabilities was made on forecasts that do update.

## Run it

Requires [uv](https://docs.astral.sh/uv/) and `make`.

```
make setup
make lint
make test
make data
make audit
make staging
make marts
make ratings
make eval
make figure
make app
```

`make data` downloads the results file (727 MB) into `data/raw/uci/` and checks its SHA-256. It goes
through the Kaggle mirror
[`mexwell/uci-race-results`](https://www.kaggle.com/datasets/mexwell/uci-race-results) and needs a
Kaggle account, with an API token saved in `~/.kaggle/access_token`.

Without an account, download `results_2021_10_08.csv` in a browser from
[Mendeley Data](https://doi.org/10.17632/mkzht8948x.2), put it in `data/raw/uci/` and run
`make data`: the file is only checked, against the checksum Mendeley publishes.

The file holds the 2021 results, scored once by `scripts/evaluate_test.py`, whose report is
`reports/eval_2021.md`; it cannot be run a second time.

`make data` then reads the Wikipedia pages of the races of 2010 to 2020 through the MediaWiki API,
at the revisions listed in `src/cycling_ratings/ingest/wikipedia_revisions.csv`, into
`data/raw/wikipedia/`.

`make audit` writes `reports/data_audit.md`, which checks what the file contains before anything is
built on it. For 2021 it counts rows and reads race names and classes, never ranks, results or
riders. It also writes `reports/calendar_audit.md`: how far race dates, stages and stage types can
be rebuilt.

`make staging` writes the tables of races, finishes, results and riders of 2010 to 2020 into
`data/staging/`, after checking them, and counts what they hold in `reports/staging_qc.md`. Stage
finishes lack some rows in the results file: those that can be told are put back and marked, and
that report says how many are not.

Each finish also gets a terrain class (flat, hilly, mountain, individual time trial, cobbles), or
none. Stages take the type their Wikipedia page announces; those types are published in
`terrain/wikipedia_stage_types.csv` under [CC BY-SA 4.0](terrain/LICENSE.md). One-day races take the
class of a catalogue written by hand, `src/cycling_ratings/one_day_races.csv`.

Those types are read from pages written after the races.
`uv run python -m cycling_ratings.ingest.revision_check` compares them with the pages as they were
before the start: a sample of 2015 to 2019 (`reports/stage_type_revisions.md`), the stages of 2019
(`reports/stage_type_revisions_2019.md`), where many had changed, and those of 2010 to 2018
(`reports/stage_type_revisions_2010_2018.md`).

`make staging` ends with `reports/terrain_signature.md`: whether each class has winners of its own,
on the seasons 2010 to 2018. The measure is first run on a synthetic peloton, and stops there if it
does not behave as expected.

`make marts` writes the tables the app reads into `app/data/`, under the licences given in
[`app/data/LICENSE.md`](app/data/LICENSE.md): the dated finishes of 2012 to 2020, and for each rider the
forecast of Plackett-Luce as frozen, the real place and the gap. The forecasts of 2012 to 2018 are
in sample, and each finish says its split. The field of a one-day race, or of a stage with no earlier stage in the
file, is the riders who finished, so its forecast is conditional on finishing. It needs the staging tables and takes
several minutes.

`make ratings` chooses the settings of a multi-rider Elo, first on a synthetic peloton whose
strengths are known, then on the seasons 2012 to 2018. It does so for one rating per rider
(`reports/elo_settings.md`) and for a rating plus a deviation by terrain class
(`reports/elo_terrain_settings.md`). It takes well over half an hour.

`make eval` scores, on the seasons 2012 to 2018, a points ranking over the last 12 months (the
reference every model has to beat), both Elos and a uniform floor, into `reports/eval_dev.md`. It
first checks that no forecast changes when everything unknown at its date is removed from the
tables, and stops if a setting, a fitted number or a terrain class is no longer the one fixed before
2019. It then scores 2019, on which nothing is chosen, with the same checks, into
`reports/eval_2019.md`. `uv run python -m cycling_ratings.terrain_checks` shows what the gain of
the terrain classes rests on, in `reports/terrain_checks.md`, and
`uv run python -m cycling_ratings.announced_check` whether it holds with the types announced before
the races, in `reports/announced_types.md`.

`uv run python -m cycling_ratings.tuning_plackett_luce` chooses the setting of Plackett-Luce on the
seasons 2012 to 2018.

`uv run python -m cycling_ratings.simulate_race 2020-tour-de-france --draws 10000 --seed 0` replays a
stage race of 2012 to 2020 from the ratings of its start: stage wins expected by rider and by team,
the chance of at least one win, and the real wins beside them. `make figure` draws the figure above
from `reports/eval_2021.md`.

`make app` serves the race page from `app/data/` alone: for a finish of 2012 to 2020, what the model
gave each rider and what happened, with the finish drawn at the official time gaps. It needs neither
the results file nor the staging tables.

## Notes

- Attribution: UCI race results, Jesse Korf, [doi:10.17632/mkzht8948x](https://doi.org/10.17632/mkzht8948x),
  CC BY 4.0. Stage types and race dates: English Wikipedia, CC BY-SA 4.0; the table of stage types
  in `terrain/` is published under the same licence, in its own folder, and so is
  `app/data/wikipedia.parquet`.
- The model is described, with its limits, in `model_card.md`.
