# Cycling Terrain Ratings

Before a one-day race or a stage starts, what is each rider's probability of winning, finishing on
the podium or in the top 10, given the terrain?

Data: [UCI race results](https://doi.org/10.17632/mkzht8948x) by Jesse Korf (CC BY 4.0) and race dates and
stage types from [Wikipedia](https://en.wikipedia.org) (CC BY-SA 4.0).

## Run it

Requires [uv](https://docs.astral.sh/uv/) and `make`.

```
make setup
make lint
make test
make data
make audit
make staging
make ratings
make eval
```

`make data` downloads the results file (727 MB) into `data/raw/uci/` and checks its SHA-256. It goes
through the Kaggle mirror
[`mexwell/uci-race-results`](https://www.kaggle.com/datasets/mexwell/uci-race-results) and needs a
Kaggle account, with an API token saved in `~/.kaggle/access_token`.

Without an account, download `results_2021_10_08.csv` in a browser from
[Mendeley Data](https://doi.org/10.17632/mkzht8948x.2), put it in `data/raw/uci/` and run
`make data`: the file is only checked, against the checksum Mendeley publishes.

The file holds the 2021 results, which stay unread until the final evaluation.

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

`make ratings` chooses the settings of a multi-rider Elo, first on a synthetic peloton whose
strengths are known, then on the seasons 2012 to 2018. It does so for one rating per rider
(`reports/elo_settings.md`) and for a rating plus a deviation by terrain class
(`reports/elo_terrain_settings.md`). It takes well over half an hour.

`make eval` scores, on the seasons 2012 to 2018, a points ranking over the last 12 months (the
reference every model has to beat), both Elos and a uniform floor, into `reports/eval_dev.md`. It
first checks that no forecast changes when everything unknown at its date is removed from the
tables, and stops if a setting, a fitted number or a terrain class is no longer the one fixed before
2019. It then scores 2019, on which nothing is chosen, with the same checks, into
`reports/eval_2019.md`. `uv run python -m cycling_ratings.terrain_checks` shows what the gain of the terrain classes
rests on, in `reports/terrain_checks.md`, and `uv run python -m cycling_ratings.announced_check`
whether it holds with the types announced before the races, in `reports/announced_types.md`.
