# Licences of this folder

The tables are written by `make marts` for the dated finishes of 2012 to 2020; `reliability.parquet`
is written from two reports by `python -m cycling_ratings.reliability`, and `places.csv` from the
cached pages by `python -m cycling_ratings.places`, which `make marts` also runs. The MIT licence at the root of the repository does not apply to them.

## `finishes.parquet`, `riders.parquet`, `cards.parquet` and `reliability.parquet`: CC BY 4.0

Derived from UCI race results by Jesse Korf,
[doi:10.17632/mkzht8948x](https://doi.org/10.17632/mkzht8948x), licensed under
[Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).

Changes made: the finishes in scope were kept, riders were given identifiers, rows missing from
stage finishes were put back and marked, the gaps were read from the results, and forecasts were
computed. The forecasts use the dates and terrain classes of `wikipedia.parquet`. `cards.parquet`
holds the strengths the ratings gave each rider at the start of a stage race, for each of its
stages, computed with the same dates and classes. `reliability.parquet` holds figures copied cell by
cell from `reports/eval_2019.md` and `reports/eval_2021.md`, which score those forecasts: no
result, date or terrain class of a single race, and nothing of `wikipedia.parquet`.

## `wikipedia.parquet`: CC BY-SA 4.0

Licensed under
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The authors of what comes from English Wikipedia are the contributors of the pages.

- `start_date` and `end_date` are read from the page of the edition or from a season page. The
  revisions read are listed in `src/cycling_ratings/ingest/wikipedia_revisions.csv`.
- `stage` is the label of the stage in the stage list of the page of the edition, one of the
  revisions listed in the same file.
- `terrain` comes from where `terrain_source` says:
  - `stage list`: the stage table of the page of the edition, mapped to `flat`, `hilly`,
    `mountain` or `itt`. `terrain/wikipedia_stage_types.csv` names the page and revision, in the
    row with the same `edition_id` (see `finishes.parquet`) and `listed_index`;
  - `catalogue`: written by hand, `src/cycling_ratings/one_day_races.csv`;
  - `discipline`: an individual time trial by its discipline in the results file;
  - `none`: no class.

`https://en.wikipedia.org/w/index.php?oldid=<revision>` shows a revision, and the history of the
page lists its authors.

## `places.csv`: CC BY-SA 4.0

Licensed under
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The authors are the contributors of the English Wikipedia pages: each row names the page and the
revision its stage was read on.

Changes made: the day, the start and the finish of each stage of the Tour, the Giro and the Vuelta
of 2013 to 2020 were read from the stage table of the page of the edition. A name is cut at its
first parenthesis, comma or slash; some are corrected by hand and some French names are written by
hand, as listed in `src/cycling_ratings/place_names.csv`.
