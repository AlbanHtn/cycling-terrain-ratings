# Decisions

Choices that shape the results, in the order they were made, dead ends included.
Thresholds and hyperparameters are decided on seasons up to 2019 and recorded here before use.

## 2026-12-04: Open data only

The project uses public data under open licences, with no scraping.

| Source | Used for | Licence |
|---|---|---|
| [UCI race results](https://doi.org/10.17632/mkzht8948x), Jesse Korf, Mendeley Data (Kaggle mirror `mexwell/uci-race-results`) | Race and stage results | CC BY 4.0 |
| Wikipedia, through the MediaWiki API | Stage types | CC BY-SA 4.0 |
| Catalogue written by hand | Terrain of one-day races | Own work |

Any table derived from Wikipedia is published separately, under CC BY-SA.

Rejected until version 1.0: ProCyclingStats, FirstCycling and the UCI website. Their terms of use
or robots.txt rules forbid automated collection or reuse
([ProCyclingStats](https://www.procyclingstats.com/info/general-terms-and-conditions),
[FirstCycling terms](https://firstcycling.com/termsofuse.php),
[FirstCycling robots.txt](https://firstcycling.com/robots.txt),
[UCI](https://www.uci.org/terms-and-conditions/5TXuZIQvtkSJH1nYwf94FY); read on 2026-12-04).

What this costs:

- The results file was extracted on 2021-10-08 and no update is planned, so coverage stops in 2021.
- It has no rider identifier.
- The CC BY licence is granted by the author of the dataset, not by the UCI.

## 2026-12-04: Scope and second tier

In scope: elite men, 2010 to 2021, one-day races, road stages and individual time trials.

Two levels of races are kept:

- the top tier (ProTour and World Calendar, then WorldTour);
- the second tier, which is the .HC class up to 2019 and the ProSeries from 2020, when the UCI
  [replaced one with the other](https://www.uci.org/pressrelease/men-s-professional-road-cycling-changes-for-2020/1GHrwk0FlGUGF15vbimTQi).

Second tier included (.HC until 2019, ProSeries from 2020). With top-tier races alone, many riders
have too few results per terrain to rate, and ProTeams that rarely meet World Tour fields stay
disconnected from the rating pool. Lower classes (.1, .2) are left out: their fields add little
information about top-level races.

Out of scope: team time trials, general classifications, women's racing and other disciplines.

## 2026-12-04: Season splits and the frozen test season

| Seasons | Split | Use |
|---|---|---|
| 2010-2011 | `warmup` | Ratings settle; nothing is evaluated |
| 2012-2018 | `dev` | Development |
| 2019 | `tune` | Hyperparameters, thresholds and model choice |
| 2020 | `buffer` | Ratings are updated; nothing is tuned or evaluated |
| 2021 | `test` | Frozen test season, read once at the end |

2020 is a buffer because its calendar was compressed into August to October and holds far fewer
results than 2019. It still has to feed the ratings that enter 2021.

The guard lives in `cycling_ratings.splits`:

- `load_seasons` raises `FrozenTestSeasonError` when 2021 is requested;
- `load_test_season` is the only way in, and only `scripts/evaluate_test.py` may call it;
- a test parses every Python file in the repository and fails on any other reference to it.

One exception is planned: the data audit counts the 2021 rows and notes the date of the last race,
without looking at any standings.

Limits of the guard:

- It does not stop code from reading the results file directly, or from reaching the function
  through a string, as `getattr` would.
- `load_test_season` has no direct test, since tests may not call it either. It shares its filter
  with `load_seasons`, which is tested.
- The 2021 results are public and can be known in advance. All choices will therefore be recorded
  here and committed before the evaluation, and the report will cite that commit.

## 2026-12-07: Results file and how it is fetched

The results file is `results_2021_10_08.csv` (727,417,652 bytes), Mendeley Data version 2 of
[DOI 10.17632/mkzht8948x](https://doi.org/10.17632/mkzht8948x.2), published 2023-09-18. Its
title says 2010-2020, but the file holds rows for 2021.

- `make data` downloads it through the Kaggle mirror `mexwell/uci-race-results` (version 1) with
  `kagglehub`, which needs a Kaggle account and an API token.
- The expected SHA-256 is the one Mendeley publishes for version 2. The Kaggle copy reproduces it,
  so both are the same bytes. A file already in `data/raw/uci/` is only checked, never replaced;
  a download whose checksum differs is not installed.
- Without a Kaggle account, the file can be downloaded by hand from Mendeley and put in
  `data/raw/uci/`.

Dead end: downloading straight from Mendeley with a script. The host answers 403 (Cloudflare,
error 1010, refusing the client by its signature), `robots.txt` included. The refusal was not
worked around.

Mendeley version 1 (2023-07-06) was not examined: nothing else was downloaded.

## 2026-12-07: Scope filters and audit thresholds

Rows in the scope have `sport` = road, `jr_u23_elite_masters` = Elite, `gender` = M and
`discipline` = Individual Road Race or Individual Time Trial. Team time trials are left out by
the discipline. The class is read from `classification`, before the first " - ":

| Tier | Classes |
|---|---|
| first | `1.UWT`, `2.UWT`; in 2010 `CPE`, `AU1`, `1.CH`, `2.CH` (ProTour, World Calendar, historic) |
| second | `1.HC`, `2.HC` up to 2019; `1.Pro`, `2.Pro` from 2020 |

Everything else is excluded: `.1` and `.2` classes, national, continental and world
championships, Olympic and regional games. `class_code` is not used: it repeats the class without
separating the tiers.

The audit decides its verdicts with the thresholds below. A1, A2 and A4 are blocking. The
thresholds of A1, A2, A3, A4, A7 and A9 were fixed before the file was read. The numeric bound of
A5 and the WATCH case of A4 (stage races that cannot be assessed) were added after a first look at
the seasons 2010 to 2020; no standing of 2021 was read.

| Point | GO | WATCH | NO-GO |
|---|---|---|---|
| A1 | a date column | | none |
| A2 | a stage column, or 95% of stage-race editions name the stage | | otherwise |
| A3 | both tiers every season 2010-2020 | | a tier missing |
| A4 | 95% of finishes have ranks 1 to 20, stages included | one-day races reach 95%, stages not assessable | below 95% |
| A5 | no rank that is not a position | at most 0.01% of rows | more |
| A6 | | 2021 present, season cut at the extraction date | no row in the scope |
| A7 | below 1% ambiguous rows | up to 5% | more |
| A9 | file identical to the published one, 2021 present | | otherwise |

The audit reads 2021 only through `season_2021_coverage`, which selects eight metadata columns
(sport, discipline, classification, competition, category, year, class code, gender) and returns
counts, the first in-scope competition of the file and which reference races have a row.
Standings, rider names and results are never selected; a test changes them and checks that the
output is the same.

## 2026-12-07: What the audit found, and how the file is read

`reports/data_audit.md` ends in NO-GO: A1 (no date column) and A2 (no stage identifier) fail.
Nothing was decided about how to go on; that comes back to scoping. What the audit established
about reading the file:

- There is no date and no stage number. All the standings of a race share one `competition`,
  `discipline` and `classification`: stages, general, points and mountain classifications are
  not labelled. One-day races are one finish each (99.2% of editions).
- The file lists the races of a season roughly from the latest to the earliest. The order matches
  a fixed calendar of nine races in 7 of 10 seasons, so it cannot replace dates.
- `age` is one value per rider, not the age at the race: 100% of riders seen in three seasons keep
  it within a year, and none keeps the season minus the age. Riders are therefore keyed by
  normalised name, country and age, with a spread of at most one year. This replaced a first key
  built on the season minus the age, which flagged 93.7% of rows as ambiguous; with `age` read
  as one value per rider, 0.2% are ambiguous.
- Withdrawals (DNF, OTL, LAP, DSQ, DNS) keep a positive rank and are recognised by `result`.
- 2021 holds 92,005 in-scope rows. Paris-Roubaix, Il Lombardia and the Tour Down Under have no
  row in its scope.
