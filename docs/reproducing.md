# Reproducing the results

Requires [uv](https://docs.astral.sh/uv/) and `make`. In order:

```
make setup
make lint
make test
make data
make audit
make staging
make marts
make ratings
make ratings-plackett-luce
make check-plackett-luce
make eval
make figure
make app
```

## The data

`make data` downloads the results file (727 MB) into `data/raw/uci/` and checks its SHA-256. It goes
through the Kaggle mirror
[`mexwell/uci-race-results`](https://www.kaggle.com/datasets/mexwell/uci-race-results) and needs a
Kaggle account, with an API token saved in `~/.kaggle/access_token`.

Without an account, download `results_2021_10_08.csv` in a browser from
[Mendeley Data](https://doi.org/10.17632/mkzht8948x.2), put it in `data/raw/uci/` and run
`make data`: the file is only checked, against the checksum Mendeley publishes.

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

## Terrain

Each finish gets a terrain class (flat, hilly, mountain, individual time trial, cobbles), or none.
Stages take the type their Wikipedia page announces; those types are published in
`terrain/wikipedia_stage_types.csv` under [CC BY-SA 4.0](../terrain/LICENSE.md). One-day races take
the class of a catalogue written by hand, `src/cycling_ratings/one_day_races.csv`.

Those types are read from pages written after the races.
`uv run python -m cycling_ratings.ingest.revision_check` compares them with the pages as they were
before the start: a sample of 2015 to 2019 (`reports/stage_type_revisions.md`), the stages of 2019
(`reports/stage_type_revisions_2019.md`), where many had changed, and those of 2010 to 2018
(`reports/stage_type_revisions_2010_2018.md`).

`make staging` ends with `reports/terrain_signature.md`: whether each class has winners of its own,
on the seasons 2010 to 2018. The measure is first run on a synthetic peloton, and stops there if it
does not behave as expected.

## Ratings and settings

`make ratings` chooses the settings of a multi-rider Elo, first on a synthetic peloton whose
strengths are known, then on the seasons 2012 to 2018. It does so for one rating per rider
(`reports/elo_settings.md`) and for a rating plus a deviation by terrain class
(`reports/elo_terrain_settings.md`). It takes well over half an hour.

`make ratings-plackett-luce` does the same for Plackett-Luce, into
`reports/plackett_luce_settings.md`. It keeps each score in `data/plackett_luce_scores.jsonl`, so a
run that was stopped goes on where it was. If the search no longer gives the setting kept, it stops,
after having written the report. A full run takes about 45 minutes on 11 processes.

`make check-plackett-luce` computes again, with that setting, its two fitted numbers and its log loss
on 2012 to 2018, and replays its forecasts for 50 finishes. It takes several minutes, up to 20 on a
busy machine, writes
nothing, and stops if a figure is not the one published.

## Scores

`make eval` scores, on the seasons 2012 to 2018, a points ranking over the last 12 months (the
reference every model has to beat), both Elos and a uniform floor, into `reports/eval_dev.md`. It
first checks that no forecast changes when everything unknown at its date is removed from the
tables, and stops if a setting, a fitted number or a terrain class is no longer the one fixed before
2019. It then scores 2019, with the same checks and Plackett-Luce: no setting or number is chosen
there, but it decides which model is kept. The report is
`reports/eval_2019.md`. `uv run python -m cycling_ratings.terrain_checks` shows what the gain of
the terrain classes rests on, in `reports/terrain_checks.md`, and
`uv run python -m cycling_ratings.announced_check` whether it holds with the types announced before
the races, in `reports/announced_types.md`.

## The test season

The results file holds the 2021 results, scored once by `scripts/evaluate_test.py`, whose report is
`reports/eval_2021.md`; it cannot be run a second time. The figures of 2021 in the README and the
model card are therefore not computed again: `tests/test_published_figures.py` checks them against
that report. `make figure` draws the figure of the README from it.

## Simulator and app

`uv run python -m cycling_ratings.simulate_race 2020-tour-de-france --draws 10000 --seed 0` replays a
stage race of 2012 to 2020 from the ratings of its start: stage wins expected by rider and by team,
the chance of at least one win, and the real wins beside them.

`make marts` writes the tables the app reads into `app/data/`, under the licences given in
[`app/data/LICENSE.md`](../app/data/LICENSE.md): the dated finishes of 2012 to 2020, and for each
rider the forecast of Plackett-Luce as frozen, the real place and the gap. The forecasts of 2012 to
2018 are in sample, and each finish says its split. It also writes `app/data/reliability.parquet`,
the figures of `reports/eval_2019.md` and `reports/eval_2021.md` as one table: it reads those two
reports as text, never the results, and `uv run python -m cycling_ratings.reliability` writes it
alone. The field of a one-day race, or of a stage with
no earlier stage in the file, is the riders who finished, so its forecast is conditional on
finishing. It needs the staging tables and takes several minutes.

`make app` serves three pages from `app/data/` alone, and needs neither the results file nor the
staging tables.

The race page shows, for a finish of 2012 to 2020, what the model gave each rider and what
happened. The finish line has three views: the forecast, one draw of the model, and the real finish
drawn at the official time gaps. A draw follows the scale of the top 10, so the favourite comes
first in fewer draws than the chance to win of the table says. The figures above the finish line
follow the view.

The stage race page puts the stage wins expected at the start of a stage race beside the real ones,
by team and by rider, and a cursor cuts the race after a stage. It draws 10,000 races with seed 0,
like the command above, from the strengths of `app/data/cards.parquet`, which `make marts` writes
with the other tables.

The reliability page puts the figures of the two reports on one page: the models of the test
season side by side, the calibration of the top 10, the four main limits, and why 2021 is not on the
race pages. It reads `app/data/reliability.parquet` and nothing else, and every number it shows is
checked against the report it comes from.
