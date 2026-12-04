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
