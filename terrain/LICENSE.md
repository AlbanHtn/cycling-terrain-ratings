# Licence of this folder

`wikipedia_stage_types.csv` is derived from English Wikipedia and is licensed under
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The MIT licence at the root of the repository does not apply to it.

The authors are the contributors of the pages. Each row names its page and the revision that was
read; `https://en.wikipedia.org/w/index.php?oldid=<revision>` shows that revision, and the history
of the page lists its authors.

Changes made: the type of each stage was read from the stage table of the page and mapped to
`flat`, `hilly`, `mountain` or `itt` (individual time trial). Team time trials, stages without a
winner and stages without a type are left out. `edition_id` identifies the race, and
`listed_index` is the position of the stage in the list read from the page, counted from 0.

The table is written by `make staging`.

`app/data/wikipedia.parquet`, under the same licence, gives these types finish by finish with the
dates of the editions; see `app/data/LICENSE.md`.

`stage_types_before_start_2019.csv` is under the same licence. For each classed stage of 2019 that
has an earlier stage, it gives the type announced by the revision of its page written before the
race (`old_revision`), next to the type read today. `stage_types_before_start_2010_2018.csv`, under
the same licence too, does the same for the stages of 2010 to 2018 whose class comes from a stage
list. Both are written by `uv run python -m cycling_ratings.ingest.revision_check`.

`stage_types_announced_2021.csv` and `editions_2021.csv` are under the same licence. The first gives,
for each stage race of 2021, the type its page announces in a type column (`stage` is the stage
number, `p` for a prologue), with the page and revision read; the winner column is not read. The
second gives the start and end of each 2021 edition, from the infobox of its page or else from a
season page; the revisions read are listed in `src/cycling_ratings/ingest/wikipedia_revisions_2021.csv`.
Both are written by `uv run python -m cycling_ratings.ingest.pages_2021`.

`stage_types_before_start_2021.csv` is under the same licence. For each type of
`stage_types_announced_2021.csv`, it gives the type the last revision of the page before the start
of its edition announces (`before`, with `old_revision`), and whether the two agree. Written by
`uv run python -m cycling_ratings.ingest.pages_2021 confirm`, from the revisions listed in
`src/cycling_ratings/ingest/wikipedia_revisions_before_start_2021.csv`.
