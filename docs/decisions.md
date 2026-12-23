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
| A1 | a date column | | none (judged on the file alone) |
| A2 | a stage column, or 95% of stage-race editions name the stage | | otherwise |
| A3 | both tiers every season 2010-2020 | | a tier missing |
| A4 | 95% of finishes have ranks 1 to 20, stages included | one-day races reach 95%, stages not assessable | below 95% |
| A5 | no rank that is not a position | at most 0.01% of rows | more |
| A6 | | 2021 present, ending by the extraction date | no row in the scope |
| A7 | below 1% ambiguous rows | up to 5% | more |
| A9 | file identical to the published one, 2021 present | | otherwise |

For 2021 the audit keeps eight metadata columns (sport, discipline, classification, competition,
category, year, class code, gender). `mask_test_season` empties every other column of those rows
before any check runs, and `season_2021_coverage` returns counts, the first in-scope competition
of the file and which reference races have a row. Tests fix the list of columns, change
everything else in 2021 and check that the report is the same.

While the audit was written, competition names and row counts per class of 2021 were also looked
at by hand, to understand which reference races are absent. No rank, result or rider name of
2021 was read.

## 2026-12-07: What the audit found, and how the file is read

`reports/data_audit.md` ends in NO-GO: A1 (no date column) and A2 (no stage identifier) fail.
Nothing was decided about how to go on; that comes back to scoping. What the audit established
about reading the file:

- There is no date and no stage number. `discipline` sets individual time trials apart, but
  nothing numbers the stages or tells a stage from the general, points or mountain
  classification. A finish is cut where the rank goes down or a second rank 1 appears. Every
  one-day edition is then one finish.
- A1 is a NO-GO on this file alone. A date rebuilt from another source for 95% of finishes would
  also do; that was not assessed.
- The file lists the races of a season roughly from the latest to the earliest. The order matches
  a fixed calendar of nine races in 7 of 10 seasons, so it cannot replace dates.
- `age` is one value per rider, not the age at the race: 100% of riders seen in three seasons keep
  it within a year, and none keeps the season minus the age. Riders are therefore keyed by
  normalised name, country and age, with a spread of at most one year. This replaced a first key
  built on the season minus the age, which flagged 93.7% of rows as ambiguous; with `age` read
  as one value per rider, 0.2% are ambiguous.
- Rows with a status (DNF, OTL, LAP, DSQ, DNS) keep a positive rank. A status cannot be removed
  blindly: every row of the 2018 GP du canton d'Argovie says LAP, winner included.
- The file gives no start list: 282 of 1,018,619 in-scope rows carry a status, 2 of 370 one-day
  races list one, and 2010 to 2014 and 2016 have none. Taking the listed riders as the field of
  a forecast would use information from after the start. How the field is defined is open, and
  has to be settled before any forecast is evaluated.
- Since `age` is one value per rider, the age at a race would have to be derived as
  `age - (2021 - year)`, never read from the column.
- 2021 holds 92,005 in-scope rows. Paris-Roubaix, Il Lombardia and the Tour Down Under have no
  row in its scope; why was not established.

## 2026-12-07: What a review of the audit corrected

A review of the audit found these faults, since fixed:

- Finishes were also cut between riders sharing a rank, which split 4 one-day races. With the
  new rule, set after seeing seasons 2010 to 2020, one-day races with a complete top 20 go from
  97.1% to 98.1%. No verdict changes.
- The first version said that all standings of a race share the same `discipline`, and that
  withdrawals can be removed by `result`. Both were wrong.
- The test meant to show that the report ignores 2021 results stayed green when a leak was
  introduced on purpose into two of the checks. The mask and a stricter test replace it.
- `make audit` now verifies the checksum before reading the file.

## 2026-12-07: After the NO-GO, dates and stages are rebuilt

The whole scope is kept. No source is added.

What was measured, with throwaway scripts that are not in the repository: the results file for
2010 to 2020, and Wikipedia pages for 80 race editions up to 2019 drawn at random (20 one-day and
20 stage races per tier), read with a rough parser. Take the figures as orders of magnitude.

- The UCI `points` of the winner tell a stage result from the general classification. A first
  rule (timed finish, at least 10 riders, the largest positive value that occurs twice or more in
  the edition) finds 2,229 stages in 2010 to 2020. It finds none in 1 of 156 first-tier editions
  and 55 of 205 second-tier ones.
- Inside an edition the file lists the stages in order: 157 of 157 consecutive pairs agree with
  Wikipedia.
- Wikipedia stages (team time trials left out) matched to a stage found by that rule, through
  their winner: 148 of 163 in the first tier, 32 of 55 in the second.
- Stage types read: 140 of 163 stages in the first tier. In the second tier a stage table was
  found on 9 of 16 pages, with 31 of 55 stages typed.
- Dates: one-day pages give them for the 20 first-tier editions and 13 of the 20 in the second
  tier. Nine races without a page of their own were looked up in the season pages (for example
  2015 UCI Europe Tour): all were listed there with a date.

Decided:

- Stages are read from the file and checked against Wikipedia winners. The rule is written and
  tested in phase 3 on seasons up to 2019, then applied unchanged to 2021.
- Start and end dates of each edition, and stage types, come from Wikipedia.
- A forecast for a stage uses the editions that ended before its own edition started, and the
  earlier stages of its own edition. A forecast for a one-day race uses the editions that ended
  before its date. Only edition dates are needed, at the price of not seeing races that run at the
  same time.

Phase 3 measures the points below on 2010 to 2019 before anything else is built. Missing one of
the three sends the project back to scoping. A1 and A8 keep the levels planned before the audit,
the A2 level is new, and all three were confirmed after the sample above was seen.

| Point | Threshold |
|---|---|
| A1 | 95% of one-day races and identified stages belong to an edition with start and end dates |
| A2 | 90% of the first-tier stages listed by Wikipedia are matched to a standing of the file; editions without a stage list are counted and reported |
| A8 | 90% of first-tier stages have a type |

The second tier is measured, with no threshold.

Rejected:

- One-day races only: 44 races in 2019, no stage race left to simulate, and these are the races
  with no start list.
- The order of the file in place of dates: it matches the calendar in 7 of 10 seasons.

Dead ends met on the way:

- Searching Wikipedia with the race name of the file fails for many names that are not English
  (Milano-Sanremo). A table of page titles is needed.
- A search can return pages of other seasons. It returned a page about a 2021 race, and general
  race pages that list past winners. None of that content was read, and the downloaded pages were
  deleted. Phase 3 asks for exact titles.

## 2026-12-07: Who is in the field of a forecast

The file has no start list. Two groups of finishes are defined and never pooled:

| Group | Field | Use |
|---|---|---|
| Stages with an earlier stage in the file | Riders classified on the latest of those stages | Criteria C1 to C4 |
| One-day races and the other stages | Riders classified in the finish | Reported apart, decides nothing |

The first field is known before the start. On consecutive identified stages of 2010 to 2019, it
holds 99.5% of the riders classified on the next stage in the first tier (98.7% in the second) and
the winner in 99.2% of cases (98.5%). 3 to 5% of its riders are not classified on the day: they
count as not winning and as outside the top 10. In 2019 the first rule above gives 221 finishes in
the first group and 79 in the second.

Probabilities of the second group are conditional on the rider finishing, and are labelled as such
wherever they are shown. This puts the one-day classics there.

- The reference and the uniform floor use the same field and the same information cut as the
  model.
- A finish whose winner is not in the field is left out of the metrics, and counted.
- A replayed stage race starts from the riders classified on its first stage.

Rejected: riders classified in the finish as the field of every forecast. It is simpler and gives
more finishes to evaluate, but every figure would then use information from after the start.

## 2026-12-07: How Wikipedia is read

- The MediaWiki API of English Wikipedia, with the User-Agent
  `cycling-ratings/0.1 (https://github.com/AlbanHtn/cycling-terrain-ratings)`, one request at a
  time, one second apart, with `maxlag=5` and a growing wait when the server asks
  ([API etiquette](https://www.mediawiki.org/wiki/API:Etiquette),
  [User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy),
  read on 2026-12-07).
- `robots.txt` closes `/w/` to crawlers. The collector is not a crawler: it follows the API rules
  above and asks only for the titles it needs.
- Pages are asked by exact title, never searched. A title must start with a season from 2010 to
  2019, and a redirect is followed only within the same season, which is checked before any
  content is asked. No page of a later season and no race page listing past winners is downloaded.
- Each page is cached with its SHA-256. The revision read for each title is committed, so that a
  new run asks for the same text.

## 2026-12-07: How A1, A2 and A8 are measured

Written before the first measurement. Seasons 2010 to 2019.

- A1: one-day editions and identified stages whose edition has a start and an end date, over all
  one-day editions and identified stages. Dates come from the page of the edition or from a season
  page.
- Listed stages: the stages of the table on the page of an edition, prologues and half stages
  included, team time trials and stages without a winner left out.
- A2: first-tier listed stages matched to an identified stage of the same edition, over first-tier
  listed stages. A match is by the name of the winner, one to one and in the order of the race. A
  standing that the stage rule does not identify does not count. Editions without a stage list are
  counted apart.
- Two names match when their words, lower case and without accents, are the same, or when the
  shorter one has at least two words and all of them are in the longer one.
- A8: first-tier listed stages whose type is read as flat, hilly, mountain or individual time
  trial, over first-tier listed stages. A type known only from the results file does not count.
- The stage rule is tuned on the seasons it is measured on. The report therefore gives A2 for the
  first rule, written during scoping, and for the final one.

## 2026-12-08: Dates and stages can be rebuilt, stage types fall short

`reports/calendar_audit.md` ends in NO-GO. Nothing was decided about how to go on; that comes back
to scoping.

| Point | Result | Threshold |
|---|---|---|
| A1, dates | 99.3% | 95% |
| A2, stages matched | 92.7% | 90% |
| A8, stages with a type | 88.5% (1,222 of 1,381) | 90% |

- A8 misses by 21 stages. The 159 first-tier stages without a type belong to seven races (Basque
  Country, Switzerland, Down Under, Romandie, Catalunya, Tirreno-Adriatico, Eneco Tour), mostly
  from 2010 to 2013. Their pages have no type column, or leave its cells empty. From 2015 every
  listed stage has one.
- Counting a time trial known from the results file would add 15 stages and still not reach 90%.
- The stage rule is the one written during scoping, unchanged, so there is one figure for A2.
- A2 is a floor: names are compared word for word, so a short form on Wikipedia (Chris, Dan,
  Steve) is not matched to the full one in the file.
- The second tier is far behind on stages (A2 53.7%, A8 69.2%): the rule finds no stage in 55 of
  196 editions. Where a page lists stages, 93% to 95% of the stages the rule finds are confirmed
  by it.

How the figures were checked, with throwaway scripts:

- the listed stages were compared with the number of stages in the infobox, which exposed faults
  of the reader: a filter on cancelled stages that also dropped every win of Fabian Cancellara,
  struck-out text read as current, and the caption of a wrong icon overriding the written type.
  The first measurement, before these fixes, gave 99.3%, 91.8% and 88.5%: no verdict changed;
- dates from the page of an edition and from a season page agree for 547 of 549 editions;
- a type read as individual time trial or not agrees with the `discipline` of the file for 973 of
  988 stages. The 15 others are time trials that the file labels as road races, so `discipline`
  alone does not find every time trial.

## 2026-12-08: Going on although A8 is not met

The project goes on. The threshold of A8 and the NO-GO of `reports/calendar_audit.md` stay as they
are.

- The 159 first-tier stages without a type are all from 2010 to 2014. From 2015 on, 2019
  included, every listed stage has one.
- A stage without a type already updates the global rating only.
- The plan made before the audit stopped the project on A1, A2 and A4, not on A8. A8 became a
  stopping point during the scoping of 7 December.

The cost: ratings by terrain learn from fewer stages in 2012 to 2014, which are development
seasons. Whether terrain adds anything is still what criterion C2 tests.

Rejected:

- Reading the types missing in English from French Wikipedia. Checked with a throwaway script on
  the 25 editions concerned, its icons would type 57 of the 159 stages (92.6% in all), none in 2010
  or 2011. On 182 first-tier stages of 2012 to 2015 typed in both languages, the class is the same
  for 148 (81%): it would bring a second way of classing stages, mostly to pass a threshold.
- Measuring A8 on 2012 to 2019 only (93.9%): it would change the measure after the figure was
  seen.

## 2026-12-08: What the staging tables keep

Written after looking at seasons 2010 to 2020. No 2021 row was read. The calendar audit and its
figures are unchanged: it still matches winners by name alone and applies none of the rules below.

Stages:

- A standing whose winner took 8 hours or more is a general classification, not a stage. Some
  editions give their stages no points: the stage rule then picks the classification after each
  stage, and the name of the leader can confirm the wrong standing. The longest listed stages take
  7 hours 27. A classification after one or two short stages stays under the bound and is not
  caught.
- Winners are matched to the stages a page lists by name. Between two such matches, when as many
  stages remain on both sides, they are matched in order if the winners share a word or are spelled
  alike (similarity of 0.8 or more). Of the 113 stages of 2010 to 2019 that names alone left
  unconfirmed in editions with a list, 85 had such a winner at the same place (Chris for
  Christopher, transliterations): most of the error estimated from the audit was spelling.
- Of two standings that fit one listed stage, the first in the file is the stage. A stage that fits
  either of two listed stages is kept, without one of them.
- Where the page of an edition lists stages, a standing it does not match is left out. Where there
  is no list, the standing is kept and marked as unlisted; it has no type, so it updates the global
  rating only.

Rejected: keeping every standing the rule finds, which lets general classifications into the
ratings, and keeping confirmed stages only, which loses mostly second-tier ones.

Riders:

- A rider is a normalised name and a country. Letters written as codes, such as `\xe9`, are
  decoded first. Spellings of one rider that this does not join are listed by hand in
  `rider_aliases.csv`. Nothing is merged on similarity alone: Thomas Degand and Thomas De Gendt
  are two riders.
- Ages more than a year apart under one name are two riders (four names). A row without an age
  that could be either is left out.
- A rider listed twice in one finish is left out of that finish.

Results and seasons:

- Rows with DNF, DNS, DSQ, DQ or OTL are not classified and are left out. LAP rows are kept: in
  one race every row says LAP, winner included.
- Editions without dates stay in the table of races. No model may use them.
- 2020 is collected from Wikipedia: ratings are updated on it, and they need dates.

Checked before the tables are written; `make staging` stops on any failure:

- identifiers are unique; every result has a finish and a rider, every finish an edition;
- an edition has both dates or neither, in order, starting in its season;
- a one-day race has one finish; the stages of a race are numbered from 1 without a gap, and are at
  most one more than its days;
- a finish has a winner and at least 10 classified riders, each of them once, at places from 1 to
  1000;
- tiers, kinds, disciplines and checks take known values, countries are three letters, birth years
  fall between 1950 and 2005.

## 2026-12-08: Stage finishes miss riders, and A4 fails

With stages identified, A4 can be measured on them: 75.8% of finishes list every place from 1 to
20, under the 95% set as blocking before the audit (`reports/staging_qc.md`). One-day races reach
98%, stages 70% to 75%. Nothing was decided about how to go on; that comes back to scoping.

Rows identical to an earlier one appear to have been removed from the results file:

- no row of the 1,018,619 in scope for 2010 to 2020 is an exact copy of another;
- places 1 to 20 are complete in 90% of the first kept stages of a race, and 64% from the eighth;
- of 1,374 places missing among the first 20 of identified stages, 1,250 are taken by a row of an
  earlier standing of the same race;
- the rows around a gap are contiguous: the place is not in the file, the reader does not lose it.

If so, a rider who takes the same place with the same gap twice in one race is missing the second
time, which should happen most in bunch finishes. The riders classified on a stage are also the
field of the next forecast, so that field is missing them too. The 2021 season was not looked at.

Nothing is repaired. Restoring a missing row from the earlier one is possible in principle, but
needs a rule and a way to measure how often it is right.

## 2026-12-08: Missing rows are restored, and A4 is passed over

The cause supposed above holds. The cached pages give the first riders of many stages, and the
rule below was set on a first reading of 618 of them: of 122 places the file lacked, it put the
right rider back in 99 and a wrong one in none. The build reads more tables and repeats the check:
700 stages, 98.8% agreement on the places both list, 143 places lacking, 110 restored with the
same rider, none with another, 33 left empty. It restores 1,712 rows in all, 660 of them in places
1 to 20, and A4 goes from 75.8% to 86.1%.

Rule: a missing place of a stage takes the only rider who has, earlier in the file and in the same
race, a row at that place with the same discipline, the points that the earlier stages give the
place, and a gap between those of the neighbouring places, without being listed in the stage
already. With two such riders, or none, the place stays empty. Nothing after the stage is read, so
a forecast learns nothing it could not have known. Restored rows are marked in the results table.

A4 is not met even so, since places two riders could take stay empty, as do those of disqualified
riders. Its threshold stays and the project goes on.

The rule was adjusted while looking at those 122 places, a few of them from 2020: its record on
them flatters it. `reports/staging_qc.md` gives the check again at every build.

Rejected:

- Choosing between two riders with the next stage: A4 would reach 88% only, 2 of 104 filled places
  were wrong, and the field of the next forecast would have learnt who rode that stage.
- Filling places from Wikipedia: it lists the first ten of 618 stages out of 2,206, and is the only
  outside check of the rule.
- Leaving the gaps: the riders lost are mostly sprinters, who take the same places again.

## 2026-12-08: Terrain classes

Five classes: flat, hilly, mountain, individual time trial and cobbles. A class uses only what is
known before the start, never a result.

Stages:

- the type of the stage list on Wikipedia;
- without one, an individual time trial if `discipline` in the results file says so (24 stages);
- otherwise no class: the stage updates the global rating only (439 of 2,206 stages).

The type of the list wins over `discipline`, which labels some time trials as road races.

One-day races take the class of `one_day_races.csv`, written by hand from what each course usually
offers, with no standing looked up:

| Class | What puts a race there |
|---|---|
| cobbles | Omloop Het Nieuwsblad, E3, Gent-Wevelgem, Dwars door Vlaanderen, the Tour of Flanders and Paris-Roubaix, where cobbled sectors or climbs usually shape the race |
| mountain | Il Lombardia, for its long climbs |
| hilly | climbs close enough to the finish, or hard enough, to be meant to decide the race |
| flat | everything else, including races with some cobbles or climbs far from the finish (Kuurne-Brussels-Kuurne, Nokere Koerse, GP de Denain, RideLondon) |

The border cases are judgement calls. A race keeps one class for all seasons, although courses do
change (Gran Piemonte, Milano-Torino, GP de Denain). A race of the file that is not in the catalogue
stops `make staging`.

Cobbles are a class of their own. Without it these races would be mixed with sprints or with hilly
races. The cost is thin data, 59 finishes in 2010 to 2020, at most 6 in a season. Because one-day
races are in the group that decides nothing, criteria C1 to C4 can hardly tell whether this class
helps. Cobbled stages of a stage race keep the type of their stage list.

Rejected: cobbles as a mere attribute of a flat or hilly race, which version 1 of the model would
not read.

The types read from Wikipedia are published in `terrain/wikipedia_stage_types.csv`, under CC BY-SA,
apart from the code. The catalogue is own work.

Not done: checking on seasons up to 2018 that each class has winners of its own. The measure has to
be written down first.

## 2026-12-08: What the synthetic peloton checks

Criterion C5, planned for this phase, asks two things of a peloton whose strengths are known: that
the strengths are recovered (Spearman of 0.9 or more), and that simulated frequencies are within
1 point of the analytic ones. Only the second can be checked now: recovering strengths takes a
model, and the Elo and Plackett-Luce models come in the next two phases. C5 is therefore half met at
the end of this phase. The other half is fixed below, before either model exists, and each model has
to pass it before it reads real results.

The engine (`simulate.py`):

- Gumbel noise is added to the log strengths and the riders are sorted, which is an exact draw from
  the Plackett-Luce model.
- It takes log strengths. How a rating becomes one is left to the caller.
- With uncertainty, each draw first takes the log strength of each rider from a normal of its own.
  Correlations between riders are ignored.

Simulated against analytic:

- The reference is the exact probability of every rider at every place in a field of 14, and of each
  rider winning a field of 176. Both must be within 1 point everywhere.
- The test takes 200,000 draws, not the 10,000 of the simulator. At 10,000 the standard error
  reaches 0.5 point, and a correct engine missed 1 point somewhere in the small field with 276 of
  1,000 seeds. At 200,000 the worst of 20 seeds was 0.26 point.
- With normal noise in place of Gumbel noise, both tests fail, by 8 and 21 points.
- What the app shows will carry that error: up to about 1 point at 10,000 draws and 3 at 1,000
  (two standard errors, probabilities near one half).

The peloton (`synthetic.py`):

- 200 riders and 600 finishes, each ranking its whole field of 150.
- 180 flat, 240 hilly, 108 mountain, 54 time trial and 18 cobbled finishes, round figures close to
  the shares of the classed finishes of 2012 to 2018.
- The log strength of a rider on a class is an overall strength (standard deviation 1) plus a
  deviation for the class (0.75), constant over time. Neither figure is estimated from real races.

What a model has to do:

- Its ratings on a class and the true strengths on that class have a Spearman correlation of 0.9 or
  more over the 200 riders, for each of the five classes and each peloton of seeds 0 to 4.
- It is given the whole finishing order. How many places it reads on real races is tuned on 2019
  and not checked here.
- A model without terrain is run on pelotons with no deviation by class, where every class has the
  overall strength.

On these pelotons the mean place per class, with no model, scores 0.95 to 1.00, so the results carry
the signal. The overall strength alone scores 0.72 to 0.82 on a class, so a model that ignores
terrain cannot pass. Since a mean place passes, the criterion catches a broken model or one that
mixes the classes, not a wasteful one.

Not checked: strengths that change over time (so no decay for inactivity), the uncertainty a model
reports, rankings cut at the first places, finishes without a class, and fields shaped like real
ones (starters are drawn at random and there are no teams).

Rejected:

- A static Plackett-Luce fit written for this test only: C5 would turn green on a model that is not
  used.
- Writing the Elo now: it is the work of the next phase.

## 2026-12-08: How winner signatures are measured

Written before any winner was looked at. It answers what "Terrain classes" left open: does each
class have winners of its own?

What is counted:

- the finishes of 2010 to 2018 that have a class (517 flat, 648 hilly, 306 mountain, 155 time
  trial, 50 cobbled), undated editions included since no date is needed;
- the winner is the rider at place 1, restored rows included; a finish without exactly one is left
  out and counted;
- the catalogue of one-day races is taken as it stands: changing a class after the figures are seen
  would be classing by results.

For each of the ten pairs of classes, the measure is the number of couples of finishes, one of each
class and from two different editions, that the same rider won. Two wins in one race may only be
form.

The reference is what the count would be if the class did not matter. The two labels are shuffled
between the finishes of the pair within each season and tier, while winners and editions stay:
10,000 shuffles, seed 0. The ratio is the observed count over the mean of the shuffles. The p-value
is (1 + shuffles at or below the observed count) / 10,001, corrected over the ten pairs by Holm's
method.

Cobbles are compared with flat and hilly among one-day races only (76 flat, 165 hilly and 50
cobbled finishes). Every cobbled finish is a one-day race, so a wider comparison would count the
difference between classics and stages as terrain.

| Verdict on a pair | Condition |
|---|---|
| distinct | ratio of 0.8 or less and corrected p under 0.05 |
| too close | corrected p under 0.05, ratio over 0.8 |
| not shown | corrected p of 0.05 or more |

A class has winners of its own when its four pairs are distinct. The 0.8 is a judgement call.

Reported and deciding nothing: the main winners of each class, and the ratio of each pair without
the two riders who won the most finishes of it.

Checked first on the synthetic peloton, with as many finishes per class as above, for seeds 0 to 4.
It has no season, tier or race to separate. Without strengths by class, no pair may come out
distinct. With them (deviation of 0.75), the three pairs among flat, hilly and mountain must be
distinct in all five. The other pairs show what finishes this few can tell. If either condition
fails, the measure is reconsidered before a real winner is read.

What follows from the result:

- it is recorded as it is; no race is reclassed and no class is merged now;
- for a pair found too close, the next phase also tries the model with the two classes merged, and
  2019 decides;
- a pair not shown leaves both classes in place, with the question open.

Rejected: predicting winners from their earlier wins by class, which is already a model and what
criterion C2 tests; comparing the age or country of winners, which says little about terrain.

## 2026-12-08: The verdict on a pair of classes drops its ratio

The measure above failed its check on the synthetic peloton, before any real winner was read.

- Without strengths by class, no pair came out distinct for seeds 0 to 4, as required.
- With them, flat and hilly, flat and mountain, hilly and mountain came out distinct in 3, 4 and 3
  of the five pelotons, where five were required.

The p-values of those pairs were under 0.05 every time: the bound of 0.8 on the ratio rejected the
rest. A strong rider wins on every class, so classes that really differ still share many winners.
Over 20 seeds, with a throwaway script, the ratio of the three pairs had a median of 0.75 to 0.77
and ran from 0.54 to 0.98. How low it goes depends on the spread of strengths by class, which on
the synthetic peloton is a round figure, not an estimate. A bound of 0.9 fails the check too.

The rule is now:

| Verdict on a pair | Condition |
|---|---|
| distinct | corrected p under 0.05 |
| not shown | otherwise |

The ratio is reported as the size of the difference. For a distinct pair whose ratio is over 0.8,
the next phase also tries the model with the two classes merged, and 2019 decides. The synthetic
check asks the same two things as before.

Over the 20 seeds, one pair came out distinct once without strengths by class (mountain and
cobbles). With them, the three pairs above were distinct 18 to 20 times, the pairs with cobbles 7
to 12 times only: a cobbled pair that is not shown says little.

The rule was changed after seeing synthetic results only.

## 2026-12-08: Every terrain class has winners of its own

`reports/terrain_signature.md`, 1,676 finishes of 2010 to 2018, none left out. All ten pairs of
classes are distinct: no shuffle went as low as the observed count. No ratio is over 0.8, so no
merge is to be tried. The first rule, with its bound of 0.8, would have found the same.

| Pair | Ratio |
|---|---|
| flat, time trial | 0.06 |
| flat, mountain | 0.08 |
| mountain, cobbles | 0.19 |
| mountain, time trial | 0.38 |
| hilly, time trial | 0.41 |
| time trial, cobbles | 0.47 |
| hilly, cobbles | 0.52 |
| flat, cobbles | 0.54 |
| flat, hilly | 0.62 |
| hilly, mountain | 0.73 |

Cobbles come out distinct although the synthetic peloton found its pairs only 1 to 3 times in 5.
Without the two main winners of each pair, no ratio rises above 0.75.

What this does not show:

- The shuffle takes any rider as able to win any finish of the season and tier, while riders choose
  their races. Part of a difference may come from who starts rather than from who is stronger on
  the terrain.
- Only winners are counted, nothing of the places behind them.
- Different winners do not show that ratings by class forecast better. Criterion C2 tests that on
  2019.

## 2026-12-08: Finishes with an empty place are also scored apart

Written before any forecast metric exists, after a review of the staging rules.

A rider whose row was lost and could not be restored counts as outside the top 10 of that finish,
even when they were in it. Among dated stages with an earlier stage, 10 of 221 finishes of 2019
have an empty place among the first ten (23 places), and 145 of 1,271 in 2012 to 2018 (230
places). Disqualifications may account for some of them.

Criteria C1 to C4 are read on all the finishes of their group, which decides, and given a second
time without those with an empty place among the first ten. Places are taken from the rank column,
never from the order of the rows kept.

What "Missing rows are restored" says of its check needs more caution:

- the rule was set on 122 missing places, and the build reads 143. If the stages read first are
  among those read now, at most 21 places and 11 restorations are new: too few to bound the rate of
  error;
- the check reads the first ten places only. Of the 1,631 rows restored in 2010 to 2019, 1,214 are
  lower and have never been checked.

## 2026-12-08: How forecasts are evaluated

Written before any forecast metric was computed.

Finishes:

- Only dated editions. The two groups of "Who is in the field of a forecast" are never pooled: a
  stage with an earlier kept stage takes the riders classified on the latest one as its field;
  one-day races and first stages take the riders classified in the finish.
- A finish whose winner is not in the field, or with two winners, is left out and counted. Places
  are taken from the rank column.
- A forecast knows the editions that ended before its own edition started, and the earlier stages
  of its own edition.

Reference:

- Points of the finishes of the editions that ended in the 365 days before the start, plus the
  earlier stages of the edition. Restored rows count.
- Places 1 to 10 of a first-tier stage take 100, 70, 50, 40, 32, 24, 18, 12, 8 and 5 points.
  One-day races count three times as much, the second tier half. A judgement call, never tuned.
- The riders of the field are ranked by points, ties sharing their mean rank, so that riders
  without points are all tied. The probability of winning is proportional to rank to the power of
  minus theta.
- One theta, chosen on the first group of 2012 to 2018 by the log loss of the winner, serves both
  groups. (For the top 10, "The reference takes a second theta for the top 10" replaces it.)

Floor: the same probability for every rider of the field.

Probabilities: the winner is computed exactly. The top 10 comes from 10,000 draws of the engine,
with a seed derived from the finish, the same for every model.

Metrics, per group and then per terrain class, finishes without a class apart:

- log loss of the winner: mean over finishes of minus the log of the winner's probability;
- Brier score of the top 10: mean over the field, then over finishes;
- calibration of the top 10: slope of a logistic regression of the outcome on the logit of the
  probability, probabilities kept half a draw away from 0 and 1, with the mean probability next to
  the share observed ([Van Calster et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC6912996/));
- Spearman correlation between strength and place, among the riders of the field placed 1 to 20;
  it is not defined when all of them are equally strong, and such finishes are counted;
- the interval of a difference with the reference resamples whole editions, since the stages of a
  race are related: 10,000 resamples, seed 0, 95%.

Sensitivity, computed with the evaluation of 2019 and given for 2012 to 2018 as well, deciding
nothing:

- without the finishes with an empty place among the first ten;
- without the unlisted finishes, and those that follow a stage missing from the kept ones;
- without restored rows, neither in the history nor in the field;
- without the unlisted stages in the history.

## 2026-12-08: Every setting is chosen on 2012 to 2018

The plan had K, the places read, and beta, which turns ratings into probabilities, tuned on 2019,
where criteria C1 and C2 are also read. The reference is tuned on 2012 to 2018, so the models would
have had an advantage over it on the season that judges them.

All settings, of the reference and of the models, are now chosen on 2012 to 2018. 2019 only judges:
C1, C2 and the choice of the model. It is not computed before then.

The cost: ratings by terrain are tuned on seasons with more stages without a type, mostly 2012 to
2014.

Rejected: tuning on 2019 as planned and fitting theta on 2019 too. The two would compete on equal
terms, but C1 and C2 would be read on the season that served to tune.

## 2026-12-08: How a model may pass the synthetic peloton

Completes "What the synthetic peloton checks", before any model is run on it.

- The grid of settings is written before the first run.
- The setting is chosen on the pelotons of seeds 100 to 104, never 0 to 4: the one whose lowest
  Spearman correlation, over classes and seeds, is the highest.
- The verdict is read on seeds 0 to 4 with that setting alone. A failure is recorded, and so is
  every later attempt.
- Decay for inactivity is off: the strengths of the peloton do not change.
- No setting chosen on the peloton is used on real races.

## 2026-12-08: Two things the data cannot undo

- Disqualifications are retroactive. The results file was extracted in October 2021 and carries the
  standings as amended since, so fields, ratings and outcomes use decisions taken after the date of
  a race. Nothing can repair this from the file.
- Stage types are read from revisions of Wikipedia pages written after the races. Before ratings by
  terrain are built, 50 typed first-tier stages of 2015 to 2019, drawn at random with seed 0, are
  compared with the last revision before the start of their edition. Revisions without a type for
  the stage are counted apart. If more than 5% of the stages compared change class, the question
  goes back to scoping.

## 2026-12-08: What the reference scores on 2012 to 2018

`reports/eval_dev.md`, with theta = 0.939. On the 1,265 stages with an earlier stage, the log loss
of the winner is 4.09 for the reference and 5.00 for the floor, the Brier score of the top 10
0.0596 and 0.0623. 2019 was not computed.

The reference is too sure of its first riders for the top 10: where it says 0.7 or more, 41% make
it on those stages, and its calibration slope is 0.76. Theta is fitted on winners, and one number
does not serve the winner and the top 10 alike. On individual time trials its Brier score is worse
than the floor. This makes the Brier half of criterion C3 easier to pass for a model. Nothing was
changed.

## 2026-12-08: The reference takes a second theta for the top 10

Decided after the figures above were seen, and written before the second number is computed. It
can only make the reference harder to beat.

- The probability of winning keeps theta. The probabilities of the top 10 use the same ranks with a
  theta of their own, in both groups.
- It is the one with the lowest Brier score of the top 10 on the stages with an earlier stage of
  2012 to 2018, found by golden-section search between 0.1 and 1.5 to within 0.01, with 1,000 draws
  a finish. The report still uses 10,000.
- Both numbers are chosen on 2012 to 2018 whatever season is scored.

Whether the models get a second number of their own is to be settled before the first one is
scored.

## 2026-12-08: What the second theta changes

`reports/eval_dev.md`: theta of the top 10 is 0.634, against 0.939 for the winner. On the stages
with an earlier stage the Brier score of the reference goes from 0.0596 to 0.0575, and its time
trials are now better than the floor.

One number still does not give the right shape. The calibration slope goes from 0.76 to 1.17, so
most probabilities are now too timid, while the highest stay too bold: where the reference says 0.5
to 0.7, 42% make it.

## 2026-12-08: Models get a second number for the top 10 too

Settled before any model exists, so that models and the reference compete on equal terms.

- Each model has beta, chosen by the log loss of the winner, and a second number for the top 10,
  chosen by its Brier score, both on the stages with an earlier stage of 2012 to 2018.
- The second number is a multiple of beta, found by the search used for the reference, between the
  same bounds.
- The floor has none: every rider is equal in it.

## 2026-12-08: What a review of the evaluation settled

A review found no leak in the forecasts. Written before any model exists.

- C1, C2 and C4 are decided by the figure, as planned. Each is given with its 95% interval,
  resampling whole editions, and a difference whose interval holds 0 is called not
  distinguishable. C3 keeps its own rule.
- The second number for the top 10 is a calibration step. C4 therefore reads how well that
  calibration holds, not what the ratings give on their own. It is not met by construction: the
  reference, calibrated this way, has a slope of 1.17 on the seasons that served to fit it.
- Correction: where every rider of a field is equal, as in the floor, the top 10 is computed
  exactly, not drawn.
- The Spearman correlation describes and decides nothing: it is read among the riders who finished
  in the first 20, and the floor has none.
- The replay applies the same rule of dates as the forecasts, so a wrong date stays unseen. The
  staging checks bound this only in part: a stage race cannot have more stages than days plus one,
  and the two sources of dates agree for 547 of 549 editions.
- Only the reference has been replayed. Every model is replayed before it is scored.

Rejected: requiring the intervals of C1 and C2 to exclude 0. With about 220 finishes in 2019,
ratings by terrain could be dropped although they help a little.

## 2026-12-08: The global Elo

Written before the model is coded or run.

[Weng and Lin](https://jmlr.org/papers/volume12/weng11a/weng11a.pdf) update a mean and a variance
per player after each game, which would give the uncertainty the ratings need. Their free-for-all
games have up to 8 players. Worked out from their update rules with their settings (sigma 25/3,
beta 25/6), not run, for a field of 150 unknown riders:

- full pairs (algorithm 1): the 149 duels of a rider count as independent. One finish takes the
  winner from 25 to about 420 and cuts every variance down to its floor;
- Plackett-Luce (algorithm 4): the scale of the performances grows with the square root of the
  field, to about 114. A rider one sigma above another has 8% more weight, and a win moves the
  winner by 0.6.

Neither is used as published. The model is a hand-written Elo whose step is the variance of the
rider, in which a finish counts for `m` duels, however large the field. A rider has a rating `r`
and a variance `v`; a new one has 0 and `v0`.

- The expected result of a duel is the logistic function of the difference of ratings.
- A duel counts when the better placed of the two is within the first `P` places. A tie counts
  half. Under Plackett-Luce this rule leaves the odds of a counted duel as they are, which counting
  only the duels between two riders of the first `P` would not.
- Over the counted duels of a rider, `g` sums result minus expectation and `h` sums expectation
  times its complement. With `w = m / (field - 1)`, `v` becomes `v / (1 + v w h)`, then `r` becomes
  `r + v w g`.
- After `d` days without a finish, with a half-life of `H` days and `f = 2^(-d/H)`, `r` becomes
  `r f` and `v` becomes `v0 - (v0 - v) f^2`: the rider drifts back to a new one.
- Riders not classified are not updated. Tiers and kinds of race weigh the same.

The log strength of a forecast is beta times the rating. The variance does not enter it, so that
the probability of winning stays exact. It is an approximation that no check covers yet: C5 reads
the ratings only.

The ratings by terrain will use the same mechanism, so that C2 compares terrain and nothing else.

Rejected: a step that shrinks with the number of races, with an uncertainty read from that number.
Simpler, but the uncertainty would be a formula rather than an estimate, and inactivity would need
a rule of its own.

## 2026-12-08: The grids of the global Elo

Written before the first run.

On the synthetic peloton, with the rules of "How a model may pass the synthetic peloton":

- `v0`: 0.25, 0.5, 1, 2, 4;
- `m`: 1, 2, 4, 8, 16, 32, 64;
- every place is read and there is no half-life: 35 settings;
- between exact ties, the smallest `m`, then the smallest `v0`;
- a failure on seeds 0 to 4 stops the work before real races.

On real races, once the peloton is passed:

- `P`: 3, 10, 20, every place;
- `v0`: 0.25, 1, 4;
- `m`: 2, 8, 32;
- `H`: 180, 365, 730 days, none: 144 settings;
- the setting with the lowest log loss of the winner on the stages with an earlier stage of 2012 to
  2018, beta being fitted for each. One setting serves both groups;
- when the best setting is at the end of a list, the next value is added on that side (`v0` and `m`
  times or divided by 4, `P` of 1 below 3, `H` halved below 180 or doubled above 730) and the new
  settings are run, until the best one is inside or at a natural end (every place, one place, no
  half-life);
- the second number for the top 10 is fitted for the chosen setting alone.

On 2012 to 2018 the Elo is therefore the best of at least 144 settings, while the reference has two
fitted numbers. Only 2019 puts them on equal terms.

## 2026-12-08: The global Elo passes the synthetic peloton

The grid was run on seeds 100 to 104. All 35 settings have a lowest Spearman correlation of 0.997:
the peloton does not tell them apart. The written rule picks `v0` = 0.5 and `m` = 1 on differences
in the fourth decimal.

With that setting alone, the lowest correlation over the classes is 0.998, 0.997, 0.997, 0.998 and
0.997 on seeds 0 to 4, against the 0.9 asked. C5 is met for the global Elo, at the first attempt.
(Reading every place only: see "What a review of the global Elo settled".)

This says that the update is not broken, and no more. Without terrain, 600 finishes ranking 150
riders each leave little to get wrong, and a mean place would pass too. It says nothing about the
settings real races need, nor about the variance of a rider.

## 2026-12-08: The Elo has one step, not `v0` and `m`

Found while looking into a run on real races that stopped. Two settings with the same product
`v0 m` gave the same ratings to the last digit, and the update shows why: written with `u = v m`,
it is `u` becomes `u / (1 + u h / (field - 1))`, then `r` becomes `r + u g / (field - 1)`, and
the decay moves `u` back to `v0 m`. The forecasts only see that product.

`v0` and `m` are replaced by `step`, their product: the step of a new rider. The models searched are
those of the grids as written, each of them once:

- on the peloton, 11 steps from 0.25 to 256, in place of 35 settings. The choice is the same,
  step 0.5;
- on real races, 5 steps (0.5, 2, 8, 32, 128) and so 80 settings in place of 144. The step is
  widened as `v0` and `m` were.

What it means for the uncertainty: ratings tell how the variance of a rider shrinks compared with a
new one, not how large it is. Its size would have to be set from something else before the app
shows it.

The run itself had stopped in the fit of beta: far from the minimum, Newton's method went back and
forth. The search now stays on the side the gradient points to. It stopped on the 106th setting,
whose ratings reach 80 in absolute value: a large step overshoots when a result is a surprise.

## 2026-12-08: What the global Elo scores on 2012 to 2018

The search reads 3 places, with a step of 2 and a half-life of 730 days, among 100 settings: the 80
of the grid, and 20 that read one place, added because the best of the first 80 read 3, the end of
its list (`reports/elo_settings.md`). Its beta is 1.836, multiplied by 0.638 for the top 10. 2019
was not computed.

On the 1,265 stages with an earlier stage (`reports/eval_dev.md`):

- log loss of the winner 4.053, against 4.094 for the reference: -0.042, 95% interval -0.087 to
  +0.004. Not distinguishable, although the Elo is the best of 100 settings on these very finishes;
- Brier score of the top 10 0.0580 against 0.0575: worse, +0.0005, interval +0.0002 to +0.0008.

The setting is chosen on winners. Nothing was tried to choose it on the top 10.

How far down the finish is read matters most. The best log loss with 1 place is 4.13, with 3 places
4.05, with 10 places 4.08, with 20 places 4.18, and with every place 4.57, worse than the reference.
The synthetic peloton gives the model the whole order and so checks a rule that real races turn out
not to use: there, every place carries the same strength.

## 2026-12-08: What a review of the global Elo settled

A review found no leak. It found two statements that went further than the work.

The half-life: "The grids of the global Elo" says it is doubled above 730 days. The code only
halved it below 180, and the best setting had 730. The rule is now applied as written, which adds
25 settings at 1,460 days, 125 in all. The setting chosen does not move. The best at 1,460 days
(3 places, step 8) has a log loss of 4.0557, against 4.0528: the step and the half-life make up for
each other and are not pinned down apart. The 100 settings in "What the global Elo scores on 2012
to 2018" are those of the first search.

C5: the peloton hands the model the whole finishing order, as written, and the model passes it
that way. With the setting used on real races, which reads 3 places of 150, the lowest correlations
on seeds 0 to 4 are 0.918, 0.896, 0.894, 0.892 and 0.899, four of them under 0.9. The model used on
real races has not passed C5. Part of the gap is likely what 3 places leave to learn from, which
was not measured apart.

Also:

- `v0` and `m` were merged after a diagnostic had shown the beta of the first
  105 settings, not their log loss. The merge leaves every model as it was;
- "a finish counts for `m` duels, however large the field" only holds when every place is read. A
  rider behind the places read has that many duels, spread as thin as the others;
- riders not classified are ignored, so a rider who gives up loses nothing. Not measured;
- the stages of a race are dated at its end, so the decay of a later stage runs to that date, which
  the calendar gives before the start. The first stage decays to the start.


## 2026-12-08: How the revisions are compared

Completes "Two things the data cannot undo", before any old revision is read.

- The stages are drawn from `terrain/wikipedia_stage_types.csv`: the rows of first-tier editions of
  2015 to 2019, sorted by edition and place in the list, 50 without replacement with numpy and
  seed 0.
- The revision is the last one stamped before 00:00 UTC on the first day of the edition. A page with
  none is counted apart.
- A stage table has no winner before the race, so the reader of the build would find nothing there.
  The old revision is read for tables with a stage column and a type column, every row of them,
  winner or not, with the same words and icons for the types. Where there are several, the one that
  types the most stages is taken.
- Stages are paired by number. One that the old revision announces as a team time trial has changed
  class.
- Only the types are read: no standing of any season.
- With fewer than 30 stages compared, the work stops to look at what the check can say.

## 2026-12-08: The Elo by terrain

Written before the model is coded or run. It uses the mechanism of "The global Elo".

A rider has a rating `r` with a step `u`, and for each of the five classes a deviation `d` with a
step `t`. A new rider has `r` and every `d` at 0, `u` at the step of the setting and every `t` at
`rho` times that step.

- In a finish of a class, the strength of a rider is `r + d` of that class, and `g` and `h` are
  summed over the counted duels as before. With `w = 1 / (field - 1)` and `V = u + t`:
  `r` becomes `r + u w g / (1 + V w h)`, `d` becomes `d + t w g / (1 + V w h)`,
  `u` becomes `u (1 + t w h) / (1 + V w h)` and `t` becomes `t (1 + u w h) / (1 + V w h)`.
- This is the update of the global Elo applied to the strength, shared between its two parts in
  proportion to their steps. The covariance it creates between them is dropped.
- A finish without a class updates `r` and `u` alone, with expected results from `r`.
- The forecast of a class is beta times `r + d`; of a finish without a class, beta times `r`.
- The half-life ages `r`, every `d` and every step from the last finish of the rider, whatever its
  class: one clock per rider.
- With `rho` at 0 the deviations stay at 0, and the model is the global Elo to the last bit.

Rejected:

- Sharing one step between the rating and the deviations. Finishes without a class would then move a
  rider less than in the global Elo, and not at all if the whole step went to the deviations.
- A rating per class learnt apart and mixed with the global one: further from the planned model, a
  global rating plus a deviation.

## 2026-12-08: The grids of the Elo by terrain

Written before the first run.

On the synthetic peloton, with deviations by class and the rules of "How a model may pass the
synthetic peloton":

- steps: the 11 from 0.25 to 256 of the global Elo; `rho`: 0, 0.25, 1, 4;
- every place is read and there is no half-life: 44 settings;
- between exact ties, the smallest `rho`, then the smallest step;
- a failure on seeds 0 to 4 stops the work before real races;
- the same pelotons are also run with the setting chosen on real races, which reads fewer places.
  That figure decides nothing.

On real races:

- places 1, 3, 10, 20 and every place; steps 0.5, 2, 8, 32 and 128; half-lives of 180, 365, 730 and
  1,460 days, and none. These are the lists on which the search of the global Elo ended;
- `rho`: 0, 0.25, 1, 4: 500 settings in all;
- the lowest log loss of the winner on the stages with an earlier stage of 2012 to 2018, beta being
  fitted for each; between exact ties, the smallest `rho`;
- the lists are widened by the rule of the global Elo. A best `rho` of 4 adds 16, and nothing lies
  below 0.

At `rho` = 0 the search is the one of the global Elo again. If the best setting is there, the
deviations bring nothing on these seasons, and that is recorded.

On 2012 to 2018 the Elo by terrain is the best of at least 500 settings, the global Elo of 125.
Only 2019 puts them on close to equal terms.

## 2026-12-08: Stage types hold, by one stage

`reports/stage_type_revisions.md`: of 50 stages, 42 are compared and 2 have changed class (4.8%),
under the 5% that would send the question back to scoping. A third change would have: 7.1%. The
project goes on with the types read today.

- Both changes go from hilly, before the race, to flat today. A type edited after a bunch sprint
  would carry the result into the class, which two cases cannot show or rule out. No result was
  read to look into it.
- 7 stages have no type before the race: those revisions are short pages that announce none for
  any stage. One page did not exist yet.
- The reader of old revisions gives the type of the table for all 713 stages the sample is drawn
  from, on the revisions read today.

The check covers the first tier of 2015 to 2019 only, not the earlier pages, whose types are also
fewer.

## 2026-12-08: The Elo by terrain passes the synthetic peloton

`reports/elo_terrain_settings.md`. On seeds 100 to 104 the written rule picks a step of 0.5 and a
`rho` of 4. The best setting at each `rho` above 0 has a lowest correlation of 0.957: the peloton
does not tell them apart. Without deviations the best is 0.684.

With the chosen setting alone, the lowest correlation over the classes is 0.955, 0.948, 0.958,
0.961 and 0.956 on seeds 0 to 4. C5 is met at the first attempt, reading every place.

With the setting used on real races, which reads 10 places of 150, the same pelotons give 0.708,
0.726, 0.811, 0.790 and 0.791: all under 0.9. The model used on real races has not passed C5, as for
the global Elo. The lowest class is cobbles (18 finishes), then time trials (54, 0.84 to 0.88);
mountain is around 0.9 (108), flat and hilly above 0.91. Classes with few finishes are where reading
the first places leaves least to learn from.

## 2026-12-08: Deviations by class lower the log loss on 2012 to 2018

600 settings: the 500 written down, and 100 with a half-life of 2,920 days, added by the widening
rule. The best has a `rho` of 1, reads 10 places, with a step of 2 and a half-life of 1,460 days:
log loss of the winner 3.820 on the stages with an earlier stage, against 4.053 for the global Elo.

- The best at a `rho` of 0.25 gives 3.821 and at 4 gives 3.847. Between 0.25 and 1 nothing is pinned
  down: the step and the half-life make up for `rho`.
- At a `rho` of 0 the best setting is that of the global Elo, the longer half-life included.

A gain of this size was checked once, after the setting was chosen and deciding nothing: with the
classes of each season dealt again at random among its finishes, "no class" included, the same
setting gives 4.164, 4.165 and 4.149 (seeds 0 to 2), worse than the global Elo. The gain comes from
the classes being on their own finishes. It does not tell whether some of them were typed after the
result, which "Stage types hold, by one stage" bounds only in part.

## 2026-12-08: What the Elo by terrain scores on 2012 to 2018

`reports/eval_dev.md`, with a beta of 1.591, multiplied by 0.806 for the top 10. Every model was
replayed. 2019 was not computed. On the 1,265 stages with an earlier stage:

| Against | Log loss of the winner | Brier score of the top 10 |
| --- | --- | --- |
| global Elo | -0.233 (-0.285 to -0.179) | -0.0055 (-0.0059 to -0.0050) |
| reference | -0.274 (-0.340 to -0.207) | -0.0050 (-0.0055 to -0.0044) |

These figures are in sample, the model being the best of 600 settings and the global Elo of 125.
Criteria C1 and C2 are read on 2019, not here.

Where it comes from, by class, against the global Elo (log loss):

- individual time trials 3.03 against 4.11, mountain 3.98 against 4.46, flat 3.18 against 3.43;
- hilly stages hardly move, 4.38 against 4.39;
- stages without a class are a little worse, 3.89 against 3.86. They are forecast from the global
  rating alone, which now shares what it learns with the deviations, with a setting not chosen for
  them.

For the top 10, the highest probabilities are too high: where the model says 0.7 or more, 69% make
it.

## 2026-12-08: What is fixed before 2019 is computed

Written after a review of the Elo by terrain, before any forecast of 2019 and before the old
revisions of its stage types are read.

Reading C1 and C2, on the stages with an earlier stage of 2019:

- A model beats another when the mean difference of the log loss of the winner is below 0. The
  difference is published with its interval and called not distinguishable if that holds 0.
- If C2 fails, the global Elo is retained and the ratings by terrain are dropped.
- If C2 passes, the Elo by terrain is retained, whether or not C1 passes. If C1 fails, it is written
  that it does not beat the reference.

Stage types of 2019:

- Every classed stage of 2019 with an earlier stage, in both tiers, is compared with the last
  revision of its page before the start of its edition, as in "How the revisions are compared".
  Only types are read.
- A type is confirmed when that revision announces the same class. A class taken from the
  `discipline` of the results file does not rest on a page and counts as confirmed.
- C2 is decided on all the stages. The same difference is given on the stages with a confirmed type
  alone, the history the models learn from being unchanged. If the two differences do not have the
  same sign, the question goes back to scoping.

Nothing may change once 2019 is read. A run stops if one of these differs:

- the settings of the two Elos;
- the numbers chosen on 2012 to 2018: theta of the reference 0.939 and 0.634, beta of the global
  Elo 1.836 with 0.638 for the top 10, beta of the Elo by terrain 1.591 with 0.806;
- the terrain class of any finish of an edition up to 2019, by a digest.

The calibration slope, which C4 reads on 2021, is given with a 95% interval that resamples whole
editions, 10,000 times with seed 0, for the reference and the models.

## 2026-12-08: Many stage types of 2019 changed after the races

`reports/stage_type_revisions_2019.md`: of the 210 classed stages of 2019 with an earlier stage, 119
are confirmed (57%).

| Tier | Stages | Confirmed | Changed | No type before | No revision before |
| --- | --- | --- | --- | --- | --- |
| first | 137 | 98 | 16 | 23 | 0 |
| second | 73 | 21 | 2 | 7 | 43 |

- Where an old revision gives a type, 18 of 137 differ (13%), and 16 of 114 in the first tier (14%).
  This is well above the 2 of 42 found on the sample of 2015 to 2019, which passed the 5% bound.
- The rows were read again: same stage, same course, another type. The changes go both ways: 5 from
  hilly to flat, 5 from flat to hilly, 5 from mountain to hilly, 3 from hilly to mountain.
- Whether they follow the results was not looked at: no standing of 2019 may be read yet.

The rule written for 2019 stands. Whether the 5% bound should now send the question back to scoping
is open, and is to be settled before 2019 is computed.

## 2026-12-08: What a review of the Elo by terrain settled

A review found no leak in the code and recomputed the figures. It found conclusions
that went further than the work.

"Stage types hold, by one stage" says too much. The written rule was applied, but:

- of the 49 sampled pages that existed before their race, 9 types were not confirmed: 2 had changed
  and 7 were not announced yet, so they were written after the start, where a result could have
  entered them;
- 2 changes in 42 give a 95% interval of 0.6% to 16% (exact binomial);
- the sample covers the first tier of 2015 to 2019 only. The comparison of 2019 since made shows far
  more changes.

What the gain rests on (`reports/terrain_checks.md`, in sample, deciding nothing):

- dealing the classes again among the finishes of a season, or of an edition, does worse than one
  rating for all classes: what helps is the class of each stage, not the make-up of a race. The
  3.820 against 4.164, 4.165 and 4.149 recorded above are those lines;
- telling flat from hilly is worth at most 0.086 of the 0.233; time trials and mountain stages alone
  already give 3.910;
- none of this says that a class was known before the start.

Limits now written down:

- A stage takes its class from the listed stage its winner points to, with a matching that reads
  the whole list of the edition, later stages included. The replay does not cover this path. The
  stages matched by place in the list gain as much as those matched by name.
- With one clock per rider, a rider who races often keeps the deviation of a class they no longer
  race, and its step does not grow back.
- C5 is not passed at the setting used on real races. The gain shows that classes help to forecast,
  not that the deviations of a rider are well estimated: nothing is to be claimed about them without
  saying so.

## 2026-12-08: How the types announced before the races are measured on 2012 to 2018

Written before the old revisions of 2010 to 2018 are read in full.

- Every stage of a dated edition of 2010 to 2018 that takes its class from a stage list is compared
  with the revision of its page before the start. Classes from `discipline` or from the catalogue of
  one-day races do not rest on a later page and stay.
- The Elo by terrain keeps its setting and gets a beta of its own for each variant, on the stages
  with an earlier stage of 2012 to 2018:
  1. the types read today, as built;
  2. the types read today, only where the old revision gives a type: the coverage of variant 3;
  3. the types announced before the start, and no class where none was announced or a team time
     trial was.
- The gain of the ratings by terrain holds if variant 3 beats the global Elo by a difference whose
  95% interval, resampling whole editions, excludes 0. Otherwise the question goes back to scoping.
- Variant 2 against variant 3 is what the later edits are worth. It is reported and decides nothing
  by itself.

## 2026-12-08: The gain by terrain holds with the types announced before the races

`reports/announced_types.md` and `reports/stage_type_revisions_2010_2018.md`, on the 1265 stages of
2012 to 2018 that have an earlier stage.

- With the types announced before the start, the Elo by terrain beats the global Elo by 0.122 (0.069
  to 0.172). By the rule written above, the gain holds.
- It is about half the gain as built, 0.233. Most of the difference is coverage: of the 1352 stages
  of 2010 to 2018 that take their class from a stage list, 422 have no type, or no page, before the
  start. Today's types limited to the same stages gain 0.145.
- On the same stages, today's types score better than the announced ones by 0.024 (0.008 to 0.041).
  Later edits help the model, by about a sixth of the gain on those stages. 42 of 930 compared
  stages changed (4.5%).
- What is not known: whether the 422 stages that cannot be compared were edited after the races. A
  missing page does not mean the type was unknown before the start, so the gain as built is neither
  confirmed nor refuted on them.
- Nothing is retuned: the setting of the Elo by terrain was chosen on the types read today.

## 2026-12-08: The rule on the stage types of 2019 stays

Decided after the measure on 2012 to 2018 and before any score on 2019. The classes of 2019 stay as
built, and C2 is also given on the stages whose type is confirmed; if the two differences have
different signs, the question goes back to scoping, as written in "What is fixed before 2019 is
computed".

## 2026-12-08: What is added before 2019 is computed

Written before any forecast of 2019. Everything here decides nothing.

The four sensitivities of "How forecasts are evaluated" are read as follows, with the settings and
the numbers fixed on 2012 to 2018, none being fitted again:

- Without the finishes with an empty place among the first ten: those where a rank from 1 to 10 is
  held by no row, a tie leaving one empty. Only the finishes scored change.
- Without the unlisted finishes and those that follow a missing stage: a stage follows a missing one
  when the list of its page has a stage between it and the previous kept one. A stage whose place in
  the list is unknown is not counted so. Only the finishes scored change.
- Without restored rows: they are removed from the history, the fields and the results. A finish
  whose winner was restored is then left out.
- Without the unlisted stages in the history: no model learns from them. Fields and finishes scored
  do not change.

Four sensitivities are added, which the review of the Elo by terrain had proposed:

- flat and hilly merged into one class;
- time trials and mountain stages alone, the other finishes having no class;
- the classes dealt again at random within each edition, seeds 0, 1 and 2;
- the first and the second tier apart: C1 and C2 on the forecasts as they are.

For the first three the classes change throughout the history. The Elo by terrain keeps its
setting and gets a beta of its own, chosen on 2012 to 2018 as in `reports/terrain_checks.md`, and
is compared with the global Elo on the log loss of the winner alone.

All eight are given for 2019 and for 2012 to 2018, where they are in sample, on the stages with an
earlier stage. The code of the 2019 run is committed before its first run, and any change made to it
afterwards is recorded here.

## 2026-12-09: The Elo by terrain meets C1 and C2 on 2019

`reports/eval_2019.md`, from the first run on 2019 of the code committed before it (d688ad2; the
report is 66e2798), with the frozen settings, numbers and classes and a replay of 50 finishes of
2019. Nothing was changed after it.

On the 220 stages with an earlier stage (one more is left out, its winner outside the field):

| Criterion | Log loss of the Elo by terrain | Difference | 95% interval |
| --- | --- | --- | --- |
| C1 | minus the reference | -0.316 | -0.443 to -0.188 |
| C2 | minus the global Elo | -0.283 | -0.397 to -0.157 |
| C2, 118 stages with a confirmed type | minus the global Elo | -0.312 | -0.469 to -0.133 |

C1 and C2 are met, the difference has the same sign on the confirmed types, and the Elo by terrain
is retained. Its calibration slope for the top 10 is 0.99 (0.92 to 1.07); C4 is decided on 2021.

Beside the criteria:

- The global Elo is not distinguishable from the reference in log loss (-0.034, -0.151 to +0.081)
  and is worse for the top 10 (Brier +0.0008).
- On hilly stages, 91 of the 220, the Elo by terrain does not beat the reference: 3.896 against
  3.884. The gain is on mountain stages (46), time trials (15) and flat stages (57). The figures by
  class have no interval, and these classes are small.
- On one-day races and first stages (79, conditional on finishing) its log loss is not
  distinguishable from that of the reference (-0.132, -0.329 to +0.066); its Brier score is lower.
- Its highest probabilities of the top 10 are too high: on the stages with an earlier stage, where
  it says 0.7 or more, 64% of 180 riders make it. The riders of a stage are related, so this share
  is less precise than its count suggests. Any recalibration is set on 2012 to 2018.
- The four sensitivities on finishes and history leave C1 between -0.338 and -0.299 and C2 between
  -0.296 and -0.279.
- Flat and hilly merged still beats the global Elo by 0.204, time trials and mountain stages alone
  by 0.202. Classes dealt again within each edition do worse than one rating (+0.068 to +0.076), on
  2019 by a difference not distinguishable from 0.
- Both tiers favour the Elo by terrain. In the second, 84 stages give -0.276 against the reference
  with a wide interval, where 2012 to 2018 gave -0.067, not distinguishable.
- The gain over the global Elo is about the same as in sample on 2012 to 2018: 0.283 (0.157 to
  0.397) against 0.233, which the interval holds.
- The definition of a stage after a missing one is read slightly wider in the code than written
  above: a stage whose previous kept stage has no known place in the list is not counted either.
  This happens once in 2012 to 2018 (2015-criterium-du-dauphine-03) and not in 2019.

What this does not show:

- The line on confirmed types limits which stages are scored. The models learn from the same
  history, with types read after the races.
- 91 of the 210 classed stages could not be confirmed, 18 of them because the type had changed.
- The setting used has not passed C5, so nothing follows about the deviation of a given rider.

## 2026-12-09: When Plackett-Luce is kept

Written before Plackett-Luce is defined, coded or scored. 2019 has been read once, for the Elos, so a
rule that let it choose for the third level would no longer be a test. This one fixes how it may be
used.

Before it is scored on 2019:

- Plackett-Luce has an entry of its own, like "The global Elo" and "The Elo by terrain", written
  before the code: which places it reads, how time and the prior by class enter, and the grids of
  settings.
- It passes the synthetic peloton first, by the rules of "How a model may pass the synthetic
  peloton": grid written before, setting chosen on seeds 100 to 104, verdict on seeds 0 to 4 with
  every place read, every failure and every later attempt recorded. A failure stops the work before
  real races. The same pelotons are also run with the setting used on real races, which reads
  fewer places; that figure decides nothing.
- Every setting is chosen on 2012 to 2018, by the log loss of the winner on the stages with an
  earlier stage. Its beta, and the second number for the top 10 chosen by the Brier score, follow
  "Models get a second number for the top 10 too". The number of settings searched is written
  before the search and given next to the 600 of the Elo by terrain.
- The model is replayed before it is scored.
- Its setting and numbers join those in `frozen.py` before 2019 is scored, and a run that finds
  another stops, as for the Elos.

On 2019:

- Once. One setting of Plackett-Luce is scored, the one chosen on 2012 to 2018. No second variant is
  scored on 2019 whatever the result. A fault found afterwards is corrected and recorded here, as
  for the Elos.
- The comparison is Plackett-Luce minus the Elo by terrain, on the log loss of the winner, on the
  same stages with an earlier stage as C2, with the same fields and cuts. The interval resamples
  whole editions, 10,000 times, seed 0.
- Plackett-Luce beats the Elo by terrain when the mean difference is below 0. It is called not
  distinguishable when the interval holds 0, as for C1 and C2.
- Given beside it, deciding nothing: the differences against the reference and the global Elo, the
  Brier score and the calibration slope of the top 10 with its interval, the stages with a
  confirmed type alone, the finishes without an empty place among the first ten, each tier, and
  the other group.
- The lines of the models already in `reports/eval_2019.md` must come out unchanged when
  Plackett-Luce is added to it, and the run stops if they do not.

What follows:

- Below 0: Plackett-Luce is retained as the third level, for the simulator and the test season. The
  Elo by terrain stays as the ablation. If the interval holds 0 it is written that it is retained
  on a difference not distinguishable from 0.
- Not below 0: the Elo by terrain stays the retained model and the result of Plackett-Luce is
  recorded as it is. The size of the uncertainty of the ratings, which the Elo cannot give, is then
  to be set another way before the app shows it.
- If the difference on all the stages and on the confirmed types alone do not have the same sign,
  the question goes back to scoping, as for C2.
- The retained model is written in an entry of its own, and committed, before the test season is
  read. The hash of that commit is cited in `reports/eval_2021.md`.

Rejected:

- Requiring the interval to exclude 0, for the reason given for C1 and C2: with about 220 stages a
  model that helps a little would be dropped.
- Keeping Plackett-Luce for its uncertainty when it does not beat the Elo by terrain. That
  uncertainty has no check yet, and the model is kept for its forecasts.
- Scoring several variants on 2019 and keeping the best: 2019 would become a season to tune on, and
  the figure of the winner would no longer be a test.

What this does not give: the author of Plackett-Luce has read the 2019 results of the Elos, so its
design is not independent of them even though nothing is tuned on 2019. Its forecasts share the
history and the fields of the Elo by terrain, so the difference is a paired one and may well be
small.

## 2026-12-09: The Plackett-Luce rating

Written before the model is coded or run. "When Plackett-Luce is kept" says when it is retained;
this says what it is. It uses the mechanism of "The Elo by terrain", so that the two differ in how a
finish is read and nothing else.

A rider has a rating `r` with a variance `a`, and for each of the five classes a deviation `d` with a
variance `b`. A new rider has `r` and every `d` at 0, `a` at `v` and every `b` at `rho` times `v`.
`v` is the variance, in units of log strength, that a rider is given before any finish.

Between two finishes of a rider, after `n` days and with a half-life of `H` days, `f = 2^(-n/H)`:
`r` and every `d` become `f` times themselves, `a` becomes `v - (v - a) f^2` and each `b` becomes
`rho v - (rho v - b) f^2`. This is a rating that drifts back to 0 with a variance that grows back to
its prior, one clock per rider, as in the Elo. There is no decay without a half-life.

A finish is read as follows. Its `n` classified riders have the strength `s = r + d` of its class,
or `s = r` when it has none. The log likelihood of its first `K` places is

    sum over riders i with rank <= K of: s_i - log( sum over riders j with rank >= rank_i of exp(s_j) )

Riders behind place `K` are in every sum and in no term of their own. Tied riders are given the
same sum, which is Breslow's rule and needs no order between them. `K` is the places read, or every
place.

- The prior of `s_i` is a normal of mean `r + d` and variance `V = a + b`; without a class, of mean
  `r` and variance `a`.
- The new strengths are the mode of the likelihood times that prior, found by Newton's method. The
  function is concave, so the mode is unique. The variance of each `s_i` is the diagonal of the
  inverse of minus the second derivative at the mode (Laplace). The covariances between riders are
  dropped, as in the Elo.
- With `t = (mode of s_i) - (r + d)` and `W` the variance of `s_i`, the two parts take their share
  of the change in proportion to their variances: `r` gains `(a / V) t` and `d` gains `(b / V) t`.
  Their variances become `a b / V + (a / V)^2 W` and `a b / V + (b / V)^2 W`. A finish without a
  class changes `r` and `a` alone, `r` becoming the mode and `a` its variance `W`. The covariance
  between `r` and `d` that the finish creates is dropped.
- A finish of fewer than two riders is not read. Riders not classified are not updated.
- The log strength of a forecast is beta times `r + d` of the class, or times `r` without a class,
  after the same decay. The variances do not enter it, so the probability of winning stays exact,
  as for the Elo.
- With `rho` at 0 the deviations stay at 0, and the model is the global one.

What it changes from the Elo: the likelihood is that of the places read taken in order, not counted
duels; the size of a step comes from `v` and from what the finish says, not from a setting of its
own; and the variance has a scale, a log strength to the square. That scale is not checked against
anything. Before the app shows an uncertainty, it has to be.

Not the plan of the vision. § 4.3 has a MAP estimate over the whole history with weights in time
and a Laplace approximation. This model takes the Laplace approximation finish by finish, and the
past enters through the normal that summarises each rider, with the covariances dropped. It is an
approximation of that estimate. Rejected:

- A fit over all the history, run again after each finish: a stage has to know the stages before
  it, which is the group that decides, and a refit over thousands of riders for each of about 5,000
  finishes, for each setting, takes hours.
- A fit run again from time to time: a stage would not see the stages of its own edition run since.

Settings, written before the first run, on the rules of "How a model may pass the synthetic
peloton" and "The grids of the Elo by terrain":

- On the peloton: every place read and no half-life. `v`: 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64.
  `rho`: 0, 0.25, 1, 4. Between exact ties, the smallest `rho`, then the smallest `v`. The
  setting is chosen on seeds 100 to 104 among those with a `rho` above 0, and its verdict is read
  on seeds 0 to 4. A failure stops the work before real races and Plackett-Luce is not scored.
  If the setting chosen on real races has a `rho` of 0, the global model is also run on pelotons
  without deviation by class, as for the global Elo.
- The same pelotons are run with the setting chosen on real races, which reads fewer places. That
  figure decides nothing.
- On real races: places 1, 3, 10, 20 and every place; `v` 0.25, 1 and 4; half-lives of 180, 365,
  730 and 1,460 days, and none; `rho` 0, 0.25, 1 and 4: 300 settings. One setting serves both
  groups. It is the one with the lowest log loss of the winner on the stages with an earlier stage
  of 2012 to 2018, beta being fitted for each; between exact ties, the smallest `rho`.
- The lists are widened as for the Elo by terrain: `v` times or divided by 4 and `rho` times 4 where
  the best is at an end, one place below 3, the half-life halved below 180 or doubled above 1,460,
  until it is inside or at a natural end.
- The grid may be cut for time before its first full run, if the cut is recorded here. A cut never
  follows a result.
- The second number for the top 10 is fitted for the chosen setting alone.
- Beta is given with the setting. A model whose strengths are in log odds and well scaled has it
  near 1; far from it says that `v` is wrong, and nothing more.

Tests before real races: with `rho` at 0 the deviations stay at 0; the gradient at the mode is
zero; for two riders with a prior variance `V`, every place read, the mode is `x` and `-x` with
`x (1 + exp(2 x)) = V` (0.337 for `V` = 1); a rider who wins gains and one who loses falls; ties give
the same result in either order; every forecast of the replay is the same to the last bit.

Checked before this entry was written, on two riders with `V` = 1: the Newton mode meets that
equation, ties in either order agree to 1e-16, and the Laplace variance of the winner is 0.846
against 0.868 by numerical integration, its mean 0.337 against 0.363. The approximation is a few
percent off on a finish of two riders; how far it is off on real fields has not been measured.

## 2026-12-09: The Plackett-Luce rating passes the synthetic peloton

`reports/plackett_luce_settings.md`, from the grid written in "The Plackett-Luce rating": 36
settings, every place read, no half-life, on seeds 100 to 104.

- Their lowest Spearman correlation goes from 0.6685 to 0.9658. Without deviations by class the best
  is 0.6712, as for the Elo: the classes are what the peloton asks for.
- The written rule picks a prior variance of 0.5 and a `rho` of 1.
- With that setting alone, the lowest correlation over the classes is 0.9658, 0.9622, 0.9668, 0.9709
  and 0.9588 on seeds 0 to 4, against the 0.9 asked. C5 is met for Plackett-Luce, at the first
  attempt and with a first run that has not been repeated.

What this says: the update is not broken and the classes are told apart, with every place read. It
does not say that the setting needed on real races will pass. That one reads fewer places, and the
Elos did not pass C5 there. The same pelotons are to be run with it once it is chosen, and the
figure decides nothing. The report does not list the other settings, so how far the peloton tells
them apart is not known.

The run took 42 minutes, 14 seconds for each of the 185 peloton runs, in one process.

## 2026-12-10: The setting of the Plackett-Luce rating on real races

`reports/plackett_luce_settings.md`, from the grid and the rules written in "The Plackett-Luce
rating", on the stages with an earlier stage of 2012 to 2018.

- The search scored 640 settings in four rounds. To the 300 written down, the widening added a
  half-life of 2,920 days (60 settings), then a prior of 16 and a half-life of 5,840 days (200),
  then a half-life of 11,680 days (80). The best setting then lay inside every list. The grid was
  not cut.
- The best setting has a `rho` of 0.25, reads 10 places, with a prior of 4 and a half-life of 5,840
  days: log loss of the winner 3.7432, beta 1.064. On the same finishes the reference has 4.0944,
  the floor 5.0044, the global Elo 4.0528 and the Elo by terrain 3.8200.
- These figures are in sample, and each is the best of many settings. They say nothing yet of which
  model forecasts better: that is decided on 2019, by the rule of "When Plackett-Luce is kept".
- Without deviations (`rho` 0) the best is 4.0327. With them, the settings with a `rho` of 0.25,
  1 and 4 lie within about 0.06 of each other. Half-lives from 1,460 to 11,680 days lie within 0.02 of
  each other for the two best rows: the data ask for little forgetting, and do not say how little.
- Beta is 1.064, close to 1. This fits the prior of 4 without checking it: the best settings have
  betas from 0.88 to 1.17 with priors of 1 and of 4, so beta does not fix the prior.
- With that setting the synthetic pelotons give 0.7080, 0.7147, 0.8035, 0.7854 and 0.7924, all
  under 0.9. As for the two Elos, the setting chosen on real races reads fewer places than the
  check asks for. This decides nothing.

A dead end before this run. Two earlier runs, in 11 processes, gave no result: one was stopped after
more than ten hours, the other after a night. Each process opened one thread per core for its
matrices. On 11 peloton runs, 11 processes on one thread each took 14 seconds; with no limit, they
had not finished after 5 minutes. The processes now run on one thread each, and each score is
written to a cache as soon as it is known. Neither stopped run wrote a score, so nothing was seen
before this run.

Next: the second number for the top 10, fitted for this setting alone; the setting and its numbers
in `frozen.py`; the replay; then the single score on 2019.

## 2026-12-10: The setting and numbers of Plackett-Luce are fixed

Before 2019 is scored, as "When Plackett-Luce is kept" asks.

- The setting chosen on 2012 to 2018 is in `frozen.py`: a prior of 4, 10 places read, a half-life
  of 5,840 days and a `rho` of 0.25. A run that finds another setting in the code stops.
- Its numbers, fitted on 2012 to 2018 with the setting alone: beta 1.064, and 0.801 for the top 10.
  The reference, fitted in the same run, gives back its fixed numbers (0.939 and 0.634), so the
  run read the same finishes as the Elos.
- The search scored 640 settings, against 600 for the Elo by terrain.
- `check_numbers` now checks the numbers of Plackett-Luce when it is scored, and those of the
  reference and the two Elos in every run. A model with no fixed numbers stops the run.
- Replay: on 50 finishes of 2012 to 2018 drawn with seed 0, the forecasts computed on the tables
  cut at the time of each finish are the same as those of the full run.

A dead end, the same as before. The first replay ran in one process with no limit on threads; it was
stopped after 80 minutes, with 6 hours 49 minutes of processor time and no result. In 10 processes
on one thread each it took just over 2 minutes.

Next: the single score of Plackett-Luce on 2019.

## 2026-12-11: Plackett-Luce is retained, on a difference not distinguishable from 0

`reports/eval_2019.md`, section "Plackett-Luce", scored once by the rule of "When Plackett-Luce is
kept", with the setting and numbers fixed in `frozen.py` (`fb2ec35`) and the code of `875a926`. The
lines of the reference and the two Elos came out unchanged; the run checks them against the report
already written before it writes anything.

After the run, one heading of the report was changed by hand, "## Calibration of the top 10,
plackett_luce" to "###", so that the table sits inside the section of Plackett-Luce. The code was
changed the same way in `117cfa9`, committed before the report. No figure changed.

- Plackett-Luce minus the Elo by terrain, log loss of the winner on the 220 stages with an earlier
  stage of 2019: -0.0540, 95% interval -0.1127 to +0.0055. The mean is below 0, so Plackett-Luce is
  retained as the third level, for the simulator and the test season, on a difference not
  distinguishable from 0. The Elo by terrain stays as the ablation.
- On the 118 stages with a confirmed type alone: -0.0519 (-0.1305 to +0.0354), the same sign. The
  question does not go back to scoping.
- Given beside it, deciding nothing:
  - the 210 stages without an empty place among the first ten: -0.0520 (-0.1147 to +0.0155);
  - against the reference: -0.3704 (-0.5096 to -0.2291); against the global Elo: -0.3368 (-0.4782
    to -0.1915);
  - the Brier score of the top 10 against the Elo by terrain: -0.0011 (-0.0017 to -0.0007), an
    interval that excludes 0;
  - the calibration slope of the top 10: 1.02 (0.95 to 1.09) on the stages with an earlier stage;
  - each tier: first -0.0574 (-0.1230 to +0.0086), second -0.0486 (-0.1655 to +0.0676);
  - the one-day races and first stages: -0.1587 (-0.2716 to -0.0530).
- As for the Elo by terrain, the riders given over 0.7 for the top 10 finish there less often than
  said: 0.711 for a mean of 0.824 on the stages with an earlier stage.

What this does not give. The difference that decides is small and its interval holds 0: on 2019
alone Plackett-Luce is not shown to differ from the Elo by terrain in forecasting the winner. The
mean favours it, and so does every line beside it. Since it is now retained on 2019, its difference
there is no longer an unbiased estimate of the one to expect: it is likely too favourable. Its
author had read the 2019 results of the Elos. The setting used has not passed C5, so nothing follows
about the deviation of a given rider; the app is to say so beside the ratings by terrain. The
uncertainty of its ratings, one reason to want it, has no check yet. C4, the calibration slope, is
decided on the test season.

On the test season the difference with the Elo by terrain is given with its interval. Whatever its
sign, the retained model does not change.

The retained model for the test season is therefore Plackett-Luce, with the setting and numbers of
`frozen.py`. The hash of the commit of this entry is to be cited in `reports/eval_2021.md`.

Before the test season is read, still to write: which numbers and which class digest the 2021 run
checks, with Plackett-Luce among the models checked in every run and a digest of its code, the order of the checks in `scripts/evaluate_test.py`, a rehearsal of that chain on 2019,
the rule for the identity of riders, and the 2021 dates, types and spellings taken without reading
any result.

## 2026-12-11: What is fixed before 2021 is read

Asked by the review of the Plackett-Luce work, before anything of the test season is read. The
checks are in `frozen.py`; a run that finds anything else stops.

- The models checked in the run of the test season are the reference, the two Elos and
  Plackett-Luce (`TESTED`). Each must be scored with the numbers fixed for it. A run that leaves the
  retained model out, or scores it under another name, stops. The other runs still check the
  reference and the two Elos, and Plackett-Luce when they score it.
- The digest of the terrain classes now also covers 2010 to 2020, as the forecasts of 2021 learn
  from 2020. The digest up to 2019 is unchanged.
- The code that forecasts and scores is fixed by a digest: `ratings/plackett_luce.py`,
  `ratings/elo.py`, `ratings/points.py`, `forecasts.py` and `evaluate.py`, as they were when
  Plackett-Luce was retained (`0d4b1ab`), with line endings made the same. Before, a change to the
  model that moved beta by less than 0.0005 would have passed. A test fails as soon as one of these
  files changes, so the simulator is to be written beside them; changing them means changing the
  digest, and saying so here.
- Left out: `eval_report.py`, which the run of 2021 will reuse for its tables. What it fits is
  checked by the numbers.

Still open before 2021 is read: the digest of the 2021 stage types, once they are taken without
reading any result; the order of the checks in `scripts/evaluate_test.py`, tested; a rehearsal of
that chain on 2019; the rule for the identity of riders; the 2021 dates and spellings.

## 2026-12-11: How the 2021 pages are taken

The run of the test season needs the 2021 race names in the catalogues, and the dates and types of
the 2021 editions. Both are taken now, before the test, without reading any 2021 result.

- Names. A second exception to the frozen season, beside the audit: `season_2021_names` reads the
  same metadata columns as the audit and keeps the race and its class, nothing else. The names the
  catalogues do not know are added to them by hand, from the name alone. Otherwise a name missing
  from a catalogue would stop the test run after it had started to read 2021.
- Pages. The types come from the Wikipedia pages as they are today, the rule of the seasons the
  models learn from and of 2019. Those pages hold the results; they are kept in `data/raw/`, never
  printed, and no winner is read from them before the test. The stage lists that match the
  standings, which need the winners, are built in the test run only.
- Of the 63 races of the scope in 2021, 10 had a name the page titles did not know and 6 of those
  are one-day races the catalogue did not know. Seven are new names of races already listed and
  take their titles and class: Presidential Tour of Turkey, Benelux Tour (formerly BinckBank Tour),
  Clásica de San Sebastián (hilly), E3 (cobbles), Tour de Wallonie, Kuurne-Brussels-Kuurne (flat),
  Classic Brugge-De Panne (flat). Three are new to the scope: the Boucles de la Mayenne, a stage
  race; the Grand Prix de Wallonie, classed hilly for its climb to the citadel of Namur; and
  Tro-Bro Léon, run on farm tracks and classed cobbles, the class of the races decided on rough
  roads.
- Collection. `python -m cycling_ratings.ingest.pages_2021` asks for the pages of the 2021 editions
  and calendars only, through a collector that refuses any other season when 2021 is asked, and
  stores them apart from the past seasons. 62 of the 63 editions have a page (the Faun-Ardèche
  Classic has none, as in 2020), and 6 of the 8 calendar titles exist. Only counts were printed.
- Dates, by the rule of the past seasons, unchanged: the infobox of the edition page, or else a
  season page. 57 editions are dated by their page, 5 by a season page. The Tour of Norway has none:
  its infobox writes the span with spaces around the dash, which the rule does not read, and no
  season page dates it. The rule is not changed for it, since a change would also move the dates of
  the seasons already scored; its stages stay out of the test, as an edition without dates does.
- Types announced in a type column, the winner column not read: 220 stages in all 30 stage races
  (83 hilly, 63 flat, 50 mountain, 23 time trials, 1 team time trial). The test run classes its
  stages from its stage lists, by the rule of the past seasons, which needs the winners; this table
  fixes beforehand what the pages announce. `terrain/stage_types_announced_2021.csv` and
  `terrain/editions_2021.csv`, under CC BY-SA.
- The revision written before the start was taken for the 29 pages that give types and have a
  date: 28 existed. They give the confirmed types of the test, a figure beside the result as in 2019.
- Fixed in `frozen.py`: a digest of the two tables and of the two lists of revisions read, checked by
  every run. `ingest/wikitext.py`, which reads the pages and has not changed since `0d4b1ab`, joins
  the code whose digest is fixed.

## 2026-12-11: What adding a season changes to the seasons before it

Measured before the run of the test season is written, without any row of 2021. That run builds
the tables with 2021 added to the seasons already built; the question is whether the tables of the
earlier seasons stay the same.

- Built again from the file and the cached pages, 2010 to 2020 give the tables written, row for row:
  731 editions, 2,576 finishes, 362,465 results.
- Built on 2010 to 2019 alone and compared with the written tables cut at 2019, editions and
  finishes are the same (686 and 2,403). Of the 338,423 results, 5 rows differ, and only by the
  name of a rider: two riders get the year of birth added to their identifier once 2020 brings a
  rider of the same name and country with another age (Matthew Rice of Australia, Jacob Madsen of
  Denmark). No rider is split or merged, and no row moves to another rider.

So adding a season has renamed riders, one for one, and changed nothing else. The rule for the run
of 2021 is decided from this in an entry of its own.

## 2026-12-11: Who is who in the run of the test season

Decided from the measure above, before the run is written.

- The run builds the tables of 2010 to 2021 in one pass, with the code that built the tables of
  2010 to 2020. Riders are found by the same rule: a name and a country, split by age.
- The tables of 2010 to 2020 that come out must be those written: the same editions, the same
  finishes and the same results, where a rider may only be renamed, one for one. Any other
  difference stops the run before anything is scored.
- Rejected: keeping the riders of 2010 to 2020 fixed and attaching the 2021 rows to them by a new
  rule. That rule would be new code, seen first on the test season, when adding a season was
  measured to rename riders and do nothing else.
- Not known yet: whether a renaming can change the order of riders tied on a rank, and with it the
  last bits of a forecast. The rehearsal of the run on 2019 answers it.

## 2026-12-11: The run of the test season, rehearsed on 2019

`cycling_ratings.test_season` prepares the run. Before any row of the test season is read, in this
order and tested so: the report must not exist yet; the working tree must be committed, with the
commit that retained Plackett-Luce in its history; the frozen inputs, classes, code and 2021 pages
must be those fixed; and the numbers of the four models, fitted on 2012 to 2018, must be those of
`frozen.py`. Only then are the tables built with the test season, from cached pages only (a request
to Wikipedia stops the run), and compared with the tables written for the seasons before, as "Who
is who in the run of the test season" asks. `scripts/evaluate_test.py`, the only caller of
`load_test_season`, is written with the report, in one piece.

Rehearsed on 2019 in place of the test season, with the tables built on 2010 to 2019 and the
numbers fitted again: 2 riders of 2010 to 2018 are renamed, as measured; the tables of the stages
with an earlier stage and of the one-day races and first stages, with their differences and
intervals, and the lines of Plackett-Luce in its groups, are those of `reports/eval_2019.md` to the
last digit (8 parts of 8). A renaming leaves the forecasts as they were. The rehearsal took 18
minutes.

## 2026-12-11: How the test season is read

Written before the code that scores the test season, and before any of its results is read. The
run is `scripts/evaluate_test.py`; what it checks before it reads the season is in "The run of the
test season, rehearsed on 2019".

What is judged: the stages with an earlier stage of the dated editions of 2021, with the fields,
cuts and metrics of "How forecasts are evaluated". The retained model is Plackett-Luce, with the
setting and numbers of `frozen.py`; the commit that retained it, `babfcac`, is cited in the report
with the commit the run was made from.

- C3. Plackett-Luce minus the reference, on the log loss of the winner and on the Brier score of
  the top 10, each with its 95% interval resampling whole editions, 10,000 times, seed 0. C3 is
  met when both means are below 0 and both intervals exclude 0. When both means are below 0 and an
  interval holds 0, it is written not distinguishable. Otherwise it is not met.
- C4. The calibration slope of the top 10 of Plackett-Luce, on the same stages, between 0.8 and
  1.2, decided by the figure and given with its interval.
- Ablation, deciding nothing: the Elo by terrain minus the global Elo, the gain of the ratings by
  terrain, and Plackett-Luce minus the Elo by terrain, on both metrics. The floor is given beside
  every model.
- Given beside, deciding nothing: the stages with a confirmed type alone; the stages without an
  empty place among the first ten; each tier; the one-day races and first stages; each terrain
  class; the calibration table of the top 10 of every model.
- Coverage: the date of the last finish of the season, and the editions left out for want of a date
  or of a page, by name.

Checks made after the season is read and before anything is scored. Each stops the run:

- the tables of 2010 to 2020 come out as written, up to riders renamed one for one;
- 50 finishes of 2021, drawn with seed 0 as for 2019, are forecast the same by every model once
  everything unknown at their date is removed;
- every stage of 2021 classed from its stage list has the class that
  `terrain/stage_types_announced_2021.csv` fixed beforehand. Measured on 2019 and 2020 with the
  pinned pages, without any row of 2021: the two readers give the same class to the 388 stages
  classed from a stage list that the type column also gives, and 3 classed stages have no type in
  that column. A stage of 2021 classed but not announced is counted, not stopped on.

Confirmed types. The type of a stage is confirmed when the last revision of its page before the
start of its edition announces the same class, as for 2019; a class taken from the `discipline` of
the results file counts as confirmed. The comparison needs no result: it is made now, from the
announced table and the revisions already taken, and fixed in
`terrain/stage_types_before_start_2021.csv`, under the digest of the 2021 pages. Of the 220
announced types, the revision before the start announces the same for 205 and another for 6; 9
have no revision before the start. Only these counts were read.

If a check stops the run, or the run fails, after the season is read: the fault is corrected, the
correction and what was seen are written here, and the run is made again. The report says so.
Whatever the result, it is written as it comes: no model, setting or number changes, and no other
variant is scored on 2021.

## 2026-12-11: What a review of the run of the test season changed

A review of the run, before it was launched and without any result of 2021. Its
verdict: one fault that would have written a wrong but plausible report, and checks that could pass
without checking anything.

- The fault. The staging dated editions by the calendars of 2010 to 2020 only, so the 5 editions of
  2021 that `terrain/editions_2021.csv` dates by a calendar (Faun-Ardèche Classic, Ronde van
  Vlaanderen, Volta a la Comunitat Valenciana, Volta ao Algarve, Vuelta a Andalucia) would have had
  no date, and left both the test and the history of the forecasts after them. The rehearsal on
  2019 could not show it, since the calendars of 2019 were read. The calendars of the test season
  now date its races, and only its races: a race of an earlier year is never dated by them, so the
  tables of 2010 to 2020 cannot change when the season is added.
- Added checks, each stopping the run before anything is scored: the editions of 2021 and their
  dates must be those of `terrain/editions_2021.csv`; at least one stage must match a type of the
  announced table; at least one stage must have a confirmed type.
- The report gives the counts behind the class check (stages classed from a stage list, those
  matched to an announced type, those without one, and announced types without such a stage) and
  behind the confirmed types (205 the same, 6 changed, 9 without a revision before the start, and
  how many of those confirmed are found among the stages). It says that the announced table was
  fixed before the run from the pages as they are today, not before the races.
- Moved before the season is read, since they need none of its results: the page titles of every
  race, the class of every one-day race in the catalogue, and every page in the cache. They read the
  race names and classes of 2021, as the audit and "How the 2021 pages are taken" already do.
- Coverage. The file has no date of its own for a finish, so the report gives the last edition of
  the season and the day it ends by its page, in place of the date of the last finish that "How the
  test season is read" asked for.
- The report has room to say that a run was made again, as "How the test season is read" requires
  if a check stops a run after the season is read.

The whole run, corrected, was rehearsed again on 2019 (`python -m cycling_ratings.eval_2021`, 31
minutes): every check passed, 2 riders were renamed, the 244 stages classed from a stage list all
have the class their pages announce, and the 15 figures compared with `reports/eval_2019.md` are
the same to the last digit, among them Plackett-Luce minus the reference (-0.3704, -0.5096 to
-0.2291) and its calibration slope (1.02, 0.95 to 1.09). On 2019, which decides nothing, C3 and C4
would be met. The rehearsal writes to `data/`, never to `reports/`.

## 2026-12-13: A first run of the test season stopped at the staging checks

The first run of `scripts/evaluate_test.py`, made from `f953889`, passed every check made before the
season is read, read the season, built the tables of 2010 to 2021, and stopped at their validation:
the schema of the staging tables accepted editions from 2010 to 2020 only. Nothing was scored and
no report was written.

What was seen: the error message, which names the column `year` and gives its value, 2021, for five
editions. No standing, rider, class or figure was printed, and none was looked at.

The correction, by the rule of "How the test season is read": the bound of `year` in
`staging/checks.py` goes from 2020 to the test season. The staging of the past seasons cannot build
2021 since `read_history` refuses it, so no table written before changes. The rehearsal on 2019 did
not meet the bound, and no other bound at 2020 was found in the code the run uses. The script
passes a note about this first run to the report, which prints it in a section "Runs", and the run
is made again from the commit of this correction.

## 2026-12-13: What the test season gave

`reports/eval_2021.md`, from `320f74a`, written once by the second run of `scripts/evaluate_test.py`
(the first stopped before scoring, see the entry above), with the setting and numbers of `frozen.py`
and Plackett-Luce retained at `babfcac`. On the 184 stages with an earlier stage that were scored (1
more was left out, its winner being outside the field):

- C3 is met. Plackett-Luce minus the reference: log loss of the winner -0.3807 (-0.5544 to -0.1965),
  Brier score of the top 10 -0.0078 (-0.0090 to -0.0067). Both intervals exclude 0.
- C4 is met. The calibration slope of the top 10 of Plackett-Luce is 1.03 (0.97 to 1.10), within
  0.8 to 1.2.
- Ablation, deciding nothing. The Elo by terrain minus the global Elo: -0.1787 (-0.3409 to -0.0109)
  on the log loss. Plackett-Luce minus the Elo by terrain: -0.0627 (-0.1073 to -0.0208), where on
  2019 the interval held 0. On the 174 stages with a confirmed type alone, the same signs and
  intervals: -0.4026 against the reference, -0.0775 against the Elo by terrain.
- Where it is less clear. On the 62 one-day races and first stages, Plackett-Luce minus the
  reference is -0.1967 on the log loss, with an interval from -0.4741 to +0.0971, and its slope is
  0.93 (0.83 to 1.05). In the second tier, its difference with the Elo by terrain is -0.0610 (-0.1602
  to +0.0373). Among the riders given 0.7 or more for the top 10 it finishes there 73.6% of the
  time for a mean of 0.810 on the stages with an earlier stage, as on 2019.

What this does not give. The results of 2021 were public before the choices were fixed: what
separates them from the choices is the guard and the order of the commits, not the data. The Tour
of Norway, which has no date, is out of the test, and the file has no date for a finish. The
setting used has not passed C5 on real races, so nothing follows about the deviation of a given
rider by terrain, and the uncertainty of the ratings has no check yet.

## 2026-12-13: What a review of the test season added

A review of the test season, after the report was written and committed as it came.
It found no contamination: the numbers and setting are those fixed before, the correction of the
first run touched no model, number or file under a digest, and nothing was chosen after 2021. It
found claims in "What the test season gave" that said too little. They are put right here; the
report is not changed.

- Where the gain comes from. Plackett-Luce minus the Elo by terrain is -0.0627 on 184 stages, that is
  -11.5 in sum over the stages; by class, from the table of the report: flat -2.1, hilly -1.0,
  mountain -0.4, individual time trials -8.0. About 70% of the gain is in 17 time trials, and the
  interval that excludes 0 rests largely on them. Against the reference the sum is -70.0: flat -26.9,
  hilly +7.9, mountain -24.0, time trials -27.0, so about 39% in the time trials. On the 69 hilly
  stages, the largest class, Plackett-Luce is worse than the reference (3.9220 against 3.8082) and
  than the global Elo (3.6995). On the hilly stages of 2019 the Elo by terrain was slightly worse than
  the reference (3.8959 against 3.8840) and better than the global Elo (3.9427). The gain of the ratings by terrain
  is in flat, mountain and time trials, not in hilly.
- The season is partial. The file was extracted on 2021-10-08 and its last edition ends on
  2021-09-21; Paris-Roubaix, Il Lombardia and the Tour Down Under have no row, for a reason the
  audit did not establish. The test covers January to September 2021, 62 dated editions, and not the
  autumn.
- The one-day races and first stages are not a forecast with a field known before the start: their
  field is the riders classified in the finish, so they are conditional on finishing and use
  information posterior to the start. Their 62 finishes are given as such. The interval of the log
  loss against the reference holds 0, and the slope of 0.93 (0.83 to 1.05) is compatible with 1 and with 0.8.
  What the product aims at, the classics with a field before the start, is not evaluated.
- Over-confidence at the top. Riders given 0.7 or more for the top 10 finish there 73.6% of the
  time for a mean of 0.810 on the stages with an earlier stage (144 riders), 69.5% for 0.819 in the
  one-day group (59), and on 2019 71.1% for 0.824. The Elo by terrain does the same (0.726 for 0.789).
  It is the same direction on two seasons, which makes chance an unlikely reading; the slope of 1.03
  does not see it, since it sums up mostly the mass of low probabilities.
- The confirmed types alone are 174 stages of 184. The line removes 10 stages: it says that almost
  all the types are confirmed, and is not a sensitivity analysis of its own. "The same signs and
  intervals" in the entry above reads: the same signs, with intervals that still exclude 0.
- The lines "No stage is classed otherwise" and "0 have no type in it" of the report are statements
  of the run, written in the code of `eval_2021.py`, not counts. The "no type" outcome is read by the
  same code for 2019 and for 2021 (`announced_types(page).get(stage_number(label))` is empty), but
  not on the same stages: for 2019 on the stages classed from a stage list, where 30 had no type in
  a type column before the start, for 2021 on the types a type column announces today, where none
  can lack one by construction except for the page of the revision. The two figures are not
  comparable and the 0 is not a finding.
- Corrections of wording. The error of the first run gave five examples of the failing value 2021,
  not five editions. `babfcac` only rewords the entry of `0d4b1ab` that retained Plackett-Luce, which
  carries the digest of the code: the report cites the second, the decision is the first.
- Not said before. The disqualifications are retroactive (see "Two things the data cannot undo"). The
  test is one season. The reference is a points ranking, not an expert or a market. Against the
  Elo by terrain the gain of Plackett-Luce on the Brier score of the top 10 is -0.0007, and the Brier
  gain over the reference is that of the ratings by terrain: the global Elo is at +0.0002. A rider is
  identified by name, country and age, and two namesakes of the same age and country arriving in 2021
  would not be seen. One winner outside the field is left out for every model alike.

For the README and the model card: a single, partial season whose results were public, where
Plackett-Luce beats a points ranking; a gain by terrain concentrated in flat, mountain and time
trials; a global calibration that holds with favourites above 0.7 over-estimated by 7 to 12 points
on two seasons; criteria that hold for stage races with an earlier stage and not for the classics;
C5 not passed on real races, so no claim on the deviation of a rider by terrain, and the uncertainty
of the ratings not validated; CC BY for the UCI results and CC BY-SA for the Wikipedia tables.

## 2026-12-13: The race simulator

Written before the code of `simulate_race.py`. The engine of the draws, `simulate.draw_orders`, was
checked on the synthetic peloton (C5, frequencies). What is decided here is how a race is built from
the ratings.

- One model. The simulator uses Plackett-Luce with the setting of `frozen.py`, and takes the model
  of the forecasts: it learns the editions that ended before the start of the race, as the forecasts
  do, and nothing else.
- Two scales, as in the evaluation. The probability of winning and the stage wins use the beta of
  the winner, 1.064; the podium, the top 10 and the median place use the beta of the top 10, 1.064
  times 0.801, which C4 checked. The numbers are those of `frozen.NUMBERS`, rounded to three decimals;
  the evaluation used the unrounded ones, and the difference is below 0.0005 on a beta. The app says
  which probability comes from which scale.
- A stage race. Its field is the riders classified in the first stage, the rule of the forecasts for
  the stages with an earlier stage and the one the vision gives for replaying a race. The ratings
  are those of the start and nothing is learnt during the race. Every stage is drawn on its own with
  the class of its terrain; a stage without a class takes the global rating. No withdrawal, fatigue,
  team tactics or general classification: these are the limits of the vision, shown in the app.
- Outputs. For a finish: the probability of winning, exact; the probability of the podium and of the
  top 10, the median place and the interval from the 10th to the 90th percentile of the place, from
  the draws. For a stage race: the stage wins expected, by rider and by team; the probability of at
  least one stage win; the stage that suits each rider best, by the probability of winning it. Next
  to them the real stage wins, when the race is over.
- The uncertainty of the ratings is an option, off by default and shown as not validated, since C5
  has not passed on real races. A draw takes, for each rider, an error of the rating, shared by all
  the stages, and an error of the deviation of each class, shared by the stages of that class, from
  the variances the model keeps and taken as independent. The model is not changed: the variances
  are read by a subclass in the simulator.
- Draws. 1,000 to 10,000, with a seed that is shown, so that the same seed gives the same table. A
  stage winner is the largest Gumbel score, an exact draw of the model.
- Checks. The simulated stage wins converge to the sum of the exact probabilities of the stages, and
  the probability of at least one win to one minus the product of the failures; the table does not
  change when the results that were not known at the start are changed. They are tests, on a small
  synthetic race, and the simulator is shown on a stage race of 2020, the buffer season, never on 2021
  before the 2021 tables of the app are decided.
- Left to the phase of the app: the tables the app reads, and the Tour de France of 2021, which needs
  a reader of 2021 beside `scripts/evaluate_test.py`.

## 2026-12-13: What a second review of the card, the README and the simulator changed

A review of `model_card.md`, `README.md`, the figure and the simulator, after they were
committed. It found no wrong number and nothing in the models; it found sentences that said more or
less than the reports. Nothing under a digest, no frozen number and no report changed.

- "No calibration and no advantage" for the one-day group was wrong. On the 62 finishes the Brier
  gain over the reference excludes 0 (-0.0035, -0.0058 to -0.0012), the log loss gain holds it, and
  the slope of 0.93 (0.83 to 1.05) is compatible with 1 and with 0.8. The group is conditional on
  finishing, so it neither shows nor refutes the model. The card, the README and the sentence above
  in "What a review of the test season added" are reworded.
- The README asked about one-day races and answered for stages with an earlier stage. It now says
  that for one-day races with a field known before the start there is no answer yet.
- The 70% is the share of what Plackett-Luce adds to the Elo by terrain that lies in 17 time trials,
  not of the gain over the reference, which is about equal in flat, mountain and time trials.
  The Elo by terrain already holds 84% of the log loss gain over the reference and 91% of the Brier
  gain; Plackett-Luce adds -0.06 and -0.0007. Both documents say so.
- The three missing races are not alike. Checked on the English Wikipedia pages of the races:
  Paris-Roubaix was run on 2021-10-03, before the extraction of the file on 2021-10-08, and its
  absence stays unexplained; Il Lombardia was run on 2021-10-09, after it; the 2021 Tour Down Under
  was cancelled. The earlier "for a reason the audit did not establish" covered all three and was
  true of one.
- That the slope hides the over-confidence at the top because it rests on the mass of low
  probabilities is a hypothesis, not tested, and the shares of favourites have no interval. Said so.
- C4 checked the top-10 beta on forecasts that update the ratings after each stage; the simulator
  does not update, so its places are not covered, its stage wins were never compared with the real
  ones beyond showing both, and its field (the classified of the first stage) is known only after
  the start. Said in the card and the README. The criteria C1 to C5 are now defined in the card.
- Not said before: the second tier, where Plackett-Luce minus the Elo by terrain holds 0 (-0.0610,
  -0.1602 to +0.0373); the hilly stages, where Plackett-Luce is worse than the global Elo; that the
  reference is weak; a command for the tuning of Plackett-Luce.
- The figure coloured as better a gap of -0.01 against the Elo by terrain, which has no interval and
  is far inside any plausible noise. Only gaps beyond 0.05 are coloured now, the legend says that the
  bars are means over classes of unequal size, and the paths no longer depend on the working
  directory. 0.05 is a display threshold, not a test.
- The tests of the simulator now use two scales far from each other (1.3 and 0.5), so that using the
  beta of the winner for the podium, or the reverse, fails; the podium is checked against its exact
  marginals; the strongest rider is strictly placed above the weakest; the non-leak test also
  changes the ranks of the first stage; the error of a class is checked to be shared by its stages
  against what independent errors would give. Each of these was checked to fail when the behaviour
  it guards is broken. One change to the code: a real win by a rider outside the field is counted
  and shown instead of dropped by the join.
- Checked, no change: with the two betas, the probability of the podium stays above that of the win
  for a leader of the field on a grid of gaps (0 to 8) and field sizes (5, 20, 150).

Confirmed by the author from the terminal history of the run: the message of the first run of the
test season held five examples of the value 2021 and nothing else.

Not done here: the figures of Plackett-Luce are not yet reproduced by a versioned script and a make
target for the tuning.

## 2026-12-14: The app shows the finish of a race, not riders moving along a route

The results file holds no position during a race, no split time and no profile of a route, and the
model draws finishing orders without any time. A race played along a course would be invented. The
file does hold the finish time or gap of each classified rider, which the staging tables do not keep
yet.

Decided, for the first version of the app:

- Three pages: a race, a stage race replayed, reliability and method.
- The race page has three views, each labelled for what it is: the forecast before the start; one
  draw of the model, an order of finish with no time; the real finish, riders set at their official
  gaps.
- Left to a later version: the rider page, the rankings by terrain, the free scenario, removing a
  rider and the display of the uncertainty.

Rejected: riders moving along a course, a drawn profile, and gaps in seconds on a simulated draw.

Seen on 2012 to 2019 with a throwaway script, on standings that only approximate the finishes of
the staging tables: the times agree with the order among the first 20 in 96% of them, and 3.9% of
riders carry a time that contradicts their rank. Both are measured again on the staging tables
before anything is shown.

Not decided here: a second reader of 2021, which the app needs to show the Tour de France of that
season.

## 2026-12-14: What the first version of the app holds

Follows "The app shows the finish of a race, not riders moving along a route", and closes what
that entry left open.

- The race page shows the finish line in three views, labelled model, simulated and observed.
  A second page replays a stage race. No rider moves along a course.
- The rider page and the rankings by terrain go to a later version.
- The Tour de France of 2021, and the second reader of 2021 it needs, go to a later version.
  The app covers 2012 to 2020 and says why: the results of 2021 are read by
  `scripts/evaluate_test.py` only. The report of that test is shown.
- The first version is the published repository, the gaps at the finish, the tables of the app,
  the race, stage race and reliability pages, the README and the close: about ten working
  sessions, tagged v1.0 before 2027-01-31. If time runs short, a shorter version goes online
  first: the gaps, the tables, a first race page with the observed finish, and the README.

## 2026-12-14: How the gap of a rider is read

Written after the approximate measure on 2012 to 2019 given in "The app shows the finish of a race"
(96% of finishes agreeing with the order among their first 20, 3.9% of riders contradicting it) and
before anything is measured on the finishes of the staging tables. The thresholds below were chosen
with those two figures in mind.

What `result` says:

- It is a time or a gap behind the winner. A leading apostrophe and surrounding spaces are removed.
- A time is `h:mm:ss` or `m:ss`, also written with `h`, `'` and `''`, or with dots, as the
  restoration of rows already reads them. Decimals after the seconds are dropped. A fraction of a
  day (`0.` and at least five digits) is turned into seconds and rounded.
- A gap is `+` followed by one of these forms, or by a plain number of seconds (`+00`, `+99`).
- Anything else is unread: empty, `NA`, `LAP`, a number without `+`, any other text.
- The gap of a full time is that time minus the time of the winner. Without a time read for the
  winner, full times give no gap; gaps written with `+` still do.

Times that contradict the ranking:

- A negative gap contradicts it.
- Among the others, the riders kept are the largest set whose gaps never decrease in the order of
  the ranking and, among sets of that size, the one with the greatest total of gaps: the defect seen
  is the winner's time carried far down the order. There is only one such set. Every rider outside
  it is marked as contradicting. No gap is corrected or interpolated.
- Riders tied on a rank do not contradict each other.

How good a finish is:

- `usable`: every rider of ranks 1 to 10 has a gap, and at least 95% of its riders do.
- `insufficient`: under 50% of its riders do.
- `check`: everything else.

Limit: the rule follows the majority. In a finish where the wrong times outnumber the right ones,
the right ones are set aside. When that reaches the first ten riders, the finish is not `usable`.

## 2026-12-15: What the gaps read on the staging tables

Measured with the rules of "How the gap of a rider is read", unchanged since they were written.
Seasons 2010 to 2020, 362,465 results in 2,576 finishes; the table is in `reports/staging_qc.md`.

- 96.1% of the results have a gap, 2.9% contradict the ranking, 1.0% are unread. The restored rows
  change none of these shares at one decimal: 1,706 of the 1,712 are read, 5 contradict, 1 is
  unread.
- 2,399 finishes are `usable`, 79 `check`, 98 `insufficient`. All 98 are in 2017 to 2020 (38, 19, 20
  and 21), none before.
- Of the 2,573 finishes listing at least 20 riders, 95.1% (2,448) give a gap to every rider of ranks
  1 to 20, against 96% in the approximate measure. This count is stricter than that one: an unread
  text counts against a finish, not only a contradiction.
- The `insufficient` finishes come from texts the rules do not read, not from contradictions. In
  them: 1,278 times written with `"` as the mark of seconds (`5h55'28""`), 1,265 bare numbers (`0`,
  `'00`), 600 times mixing marks (`3:31'54`), 237 other texts (for instance `+ 00:00:50`, a space
  after the plus sign) and 92 `LAP`. Over all finishes, 1,324 bare numbers are unread.
- Not changed: the rules and thresholds stand as written. Reading those forms would be a change
  made after seeing these counts, to be decided and recorded as such. Those forms are 3,380 of the
  3,472 unread texts of the `insufficient` finishes; the effect on their quality was not measured.
  A bare number such as `0` can be a gap of 0 or an unmarked time, which the rules left unread on
  purpose.

## 2026-12-15: A short public version goes online first

Changes one point of "What the first version of the app holds": the shorter version was what would
go online if time ran short. It is now the first step, whatever the time left.

- Step one, online around 2027-01-11: the gaps at the finish, the tables of the app, a race page
  with a table of forecast against result and the observed finish, and the README with a link to the app and a short animated capture.
- Step two, tagged v1.0 before 2027-01-31: the model and simulated views of the race page, the
  stage race page, the reliability page and the close.
- Until step one is online, work that does not serve it waits.
- A natural-language query mode, which would turn a question into parameters of the simulator, is
  deferred to V2. The first version holds no code, no dependency and no key for it.

Unchanged: the content of v1.0, the seasons covered (2012 to 2020) and the absence of 2021 results
from the app.

## 2026-12-15: Gaps written without a plus sign, and four more forms of text

Corrects "What the gaps read on the staging tables" and changes the rules of "How the gap of a rider
is read" after the counts of that entry were seen. Both changes are made for that reason, and
decided by Alban on 2026-12-15.

What the earlier entry got wrong: it said the 98 `insufficient` finishes come from texts the rules do
not read, "not from contradictions". Of the 98, 71 have more than half of their riders marked as
contradicting the ranking, 26 have more than half unread and 1 has neither. In the 71 the gap of each
rider is written without a `+` (the winner at `6:31:40`, the next riders at `0:00:10`), so it was read
as a full time under the winner's and set aside.

Tried in memory on the staging tables of 2010 to 2020 before any change to the code, nothing written:

| Reading | `usable` | `check` | `insufficient` |
| --- | --- | --- | --- |
| The rules as written | 2,399 | 79 | 98 |
| The four forms below only | 2,416 | 79 | 81 |
| The four forms and the gaps without a plus | 2,477 | 89 | 10 |

No finish that is `usable` under the rules as written changes quality. Of the 98, 77 become `usable`
and 11 `check`. One `check` finish becomes `usable`.

The rules added:

- Four more forms of text are read: `"` as the mark of seconds (`5h55'28""`, `22'25""`); minutes and
  seconds after a colon (`3:31'54`, read as hours, minutes and seconds); a space after the plus sign
  (`+ 00:00:50`); a fraction of a day in scientific notation (`8.0185185185185193E-2`).
- Gaps without a plus: in a finish whose winner has a time, if more than half of the full times read
  after the winner are under the winner's, each of those times is a gap, not a full time. A time under
  the winner's cannot be a time of arrival. The other times of that finish are left as they are.
- Still unread: bare numbers (`0`, `'00`, `15`), `LAP`, `NA`. A bare number can be a gap of 0 or an
  unmarked time, which is why the rules leave it.
- The thresholds of quality are not changed.

What the trial showed, to be checked again on the staging tables once written:

- 84 finishes have some full time under the winner's. In 77 of them it holds for more than 95% of the
  times read, in 4 for 56% to 70%, in 2 for 25% and 34%, in 1 for under 5%. The rule converts the 81
  above one half and leaves the other 3.
- In the 81 finishes, 58 of 10,287 riders still contradict the ranking after the conversion.
- 10 finishes stay `insufficient`: 9 with bare numbers behind a winner's time, and the Grand Prix of
  Argovie 2018, written entirely as `LAP`.

Limit: the rule follows the majority. In the 4 finishes where 56% to 70% of the times are under the
winner's, the times above it are read as full times; whether they are was not checked.

## 2026-12-15: What the gaps read on the staging tables, with the added forms

Follows "Gaps written without a plus sign, and four more forms of text", measured again on the
staging tables of 2010 to 2020 (`reports/staging_qc.md`). The trial in memory is confirmed to the
unit: 2,477 `usable`, 89 `check`, 10 `insufficient`.

- 99.1% of the results have a gap (96.1% before), 0.5% contradict the ranking (2.9%), 0.4% are
  unread (1.0%). Restored rows change none of these shares at one decimal.
- The 10 `insufficient` finishes are 9 in 2017 and 1 in 2018, as in the trial.
- Finishes listing at least 20 riders in which ranks 1 to 20 all have a gap: 98.2% (2,526 of 2,573),
  against 95.1% before and 96% in the approximate measure.
- The terrain classes and the frozen inputs are unchanged: `check_inputs` passes on the rebuilt
  tables. No file under the fingerprint of `frozen.py` was touched.
- The quality of a finish says how many riders have a gap, not that the gap is right. The 1,907
  riders who still contradict the ranking are listed as such, with no gap, and left for the app to
  show apart.

## 2026-12-16: Two readings of the gaps were wrong

A review of the reading of the gaps found gaps marked `ok` that are wrong, in two places. Both are
corrected, after the counts had been seen, and decided by Alban on 2026-12-16. The figures of "What
the gaps read on the staging tables, with the added forms" counted these gaps as read.

- `+N.00` means N seconds. It was read with the form of a time written with a dot, so `+6.00` gave 6
  minutes. 694 results are written `+N.00` with N above 0, in 16 finishes: 536 of them had a wrong
  gap marked `ok`. Every gap written with a dot in the file ends in `.00`. A full time written with a
  dot is still read as minutes and seconds.
- In six finishes of 2017, gaps of minutes and seconds are written with a field too many (`01:04:00`
  after `56`, for 64 seconds) or as a fraction of a day of the same value. 232 results had a gap of
  more than 0 marked `ok`, all but one of 1,000 seconds or more. No gap above 0 is given to anyone in
  these finishes; their gaps of 0 are kept. They are `2017-santos-tour-down-under-04`, `-05`, `-06`
  and `2017-tour-of-oman-01`, `-02`, `-03`.

The six are named one by one rather than caught by a new rule, which would be guessed from six cases.
Limit: another finish with the same defect and smaller gaps would not be seen. The review looked at
the finishes where some full time is under the winner's, not at all of them.

## 2026-12-16: The gaps after the two corrections

Measured again on the staging tables of 2010 to 2020 (`reports/staging_qc.md`).

- 99.1% of the results have a gap (359,073), 0.5% contradict the ranking (1,640), 0.5% are unread
  (1,752).
- 2,490 finishes are `usable`, 74 `check`, 12 `insufficient`: the six finishes named above, and six
  others, five with bare numbers and the Grand Prix of Argovie 2018.
- Finishes listing at least 20 riders in which ranks 1 to 20 all have a gap: 98.6% (2,538 of 2,573).
- `check_inputs` passes on the rebuilt tables.

## 2026-12-16: What the tables of the app hold

Written before the tables are built and decided by Alban on 2026-12-16. The app reads these tables
and nothing else. `make marts` writes them into `app/data/`, which is committed; `/data/` stays
ignored.

They cover the dated finishes of 2012 to 2020. The seasons 2010 and 2011 are learnt from and not
shown.

- `finishes.parquet`, one row per finish: race, season, split, tier, stage, group
  (`later_stage` or `conditional`), size of the field, quality of the gaps.
- `riders.parquet`, one row per finish and rider: name, team, chance of winning, chance of the top
  10, median place, real place, gap in seconds, status of the gap, restored row.
- `wikipedia.parquet`, one row per finish: start and end of the edition, terrain, where the
  terrain comes from, place of the stage in the list read from its page.

The forecasts are those of Plackett-Luce as frozen, with the fields of "How forecasts are
evaluated":

- The chance of winning is exact, the log strengths being multiplied by 1.064.
- The chance of the top 10 and the median place come from the same 10,000 draws, at 1.064 times
  0.801, seeded by the finish as in the evaluation. A rider given more than 0.5 for the top 10 so
  has a median place of 10 or better.
- A rider classified at a finish and not in its field is listed with no forecast. A rider of the
  field who is not classified has a forecast and no place; their team is the one of the finish the
  field comes from.

Splits. The setting and the numbers of the model were chosen on 2012 to 2018, so what is shown for
those seasons is in sample. `split` says so (`dev`), and the app has to say it too. 2019 was scored
once. 2020 only updates the ratings: nothing is chosen or scored on it.

Licences. `finishes.parquet` and `riders.parquet` come from the UCI race results (CC BY 4.0).
`wikipedia.parquet` holds what comes from Wikipedia, in a file of its own under CC BY-SA 4.0.

Checks. The run stops if a setting, a terrain class or the code of the models is not what is frozen.
The numbers are read from `frozen.py`, none is fitted, so there is no fitted number to compare.
Before the tables are accepted:

- two runs give the same files to the byte;
- the log loss and the Brier score of 2019, computed from the tables alone, are within 0.001 of
  those of `reports/eval_2019.md`, in both groups;
- the files weigh less than 10 MB in all.

Left for later: the race cards and the places of a stage race, to the stage race page; distances
and towns, after the short version.

## 2026-12-16: The tables of the app, once built

The three checks of "What the tables of the app hold" pass.

- Two runs of `make marts` give the same files to the byte.
- 2019, from the tables alone: log loss 3.4763 and Brier score 0.0540 on the 220 stages with an
  earlier stage, as in `reports/eval_2019.md`; 2.9222 and 0.0657 on the 79 one-day races and first
  stages, where the report gives 2.9223 and 0.0657.
- 3.70 MB in all, 3.66 MB of it for the riders.

They hold 2,181 finishes and 313,509 rows: 313,175 riders of a field, 7,571 of them not classified,
and 334 riders classified outside the field. The gaps of 2,100 finishes are `usable`, 69 `check`,
12 `insufficient`.

A test keeps the committed tables in line with the report of 2019 and under the size limit.

## 2026-12-16: What a review of the tables changed

A review of the tables of the app found nothing later than the start in the forecasts, and three
defects around them. Corrected before the tables were published, and decided by Alban on 2026-12-16.

- The stage label is read from the stage list of Wikipedia, and was in `finishes.parquet`, under
  CC BY. `stage` moves to `wikipedia.parquet`.
- The team of a classified rider was read from the result of the finish forecast: in 13 finishes,
  66 riders of a field had another team than before the start. Every rider of a field now has the
  team of the finish the field comes from. A rider outside the field keeps that of the result.
- The rows were sorted by the real place, so the 2,598 groups of riders with the same chance of
  winning were listed in the order of the finish. The rows of a finish are now sorted by rider.

What the app has to say, which the tables alone do not:

- A forecast of a `conditional` finish, one-day race or first stage, is given among the riders who
  finished. It is labelled so, not shown as a forecast made before the start.
- A rider outside the field is there because of the result: they are not listed in a view of what
  was known before the start.
- A rider with no place has no place in the file, whatever the reason: they are not said to have
  abandoned.

Rebuilt with the three corrections: the two runs give the same files to the byte, the figures of
2019 are those of "The tables of the app, once built", no rider of a field has another team than
before the start, and the files weigh 3.49 MB in all.

## 2026-12-16: What the first race page shows

The race page, then `app/app_pages/course.py`, reads `app/data/` and nothing else; what it shows is prepared by the pure
functions of `course.py`, which are tested on their own.

- Two tabs: the forecast, then the forecast beside the result. The first lists the riders of the
  field only, without place or gap, so that nothing of the result is in it. A single table was the
  other choice; a rider outside the field would then have stood in the view of what was known before
  the start.
- The page opens on `2019-tour-de-france-05`, the first mountain stage of the 2019 Tour: a season on
  which no setting was chosen, a race and a terrain named in advance. The forecast of that stage was
  not looked at when it was picked.
- One sentence says where the forecast had the winner, ahead of the tables.
- 2019 is not presented as a neutral test: it decided that Plackett-Luce was kept over the Elo by
  terrain.
- The page says when a finish has a place that no rider of the file holds. 754 of the 2,181 finishes
  have one, 178 of them among the first ten. Added after the page was first read on screen.
- The page puts `src/` on the path itself. The documentation of the host does not say whether it
  installs the project, and finding out by a failed deployment was not worth two lines.

## 2026-12-16: What a review of the race page changed

The review found nothing later than the start in the view of the forecast, on any of the 2,181
finishes. It found statements and a display that were wrong or incomplete, corrected before the
page was published and decided by Alban on 2026-12-16.

- The default stage of "What the first race page shows" was wrong for its purpose. The class of
  `2019-tour-de-france-05` is mountain as built, but its page announced it as hilly before the start
  (`reports/stage_type_revisions_2019.md`). The page now opens on `2019-tour-de-france-11`, the first
  mountain stage of that Tour announced as one before its start. This was changed after the forecast
  of the first choice had been seen on screen (the winner 35th of 176, with 0.8%); the forecast of
  the new one was not looked at before it was fixed.
- The page did not say that stage types are read from Wikipedia as it is now. It does.
- The tables wrote 0.00% for 1,186 riders of 426 finishes. Chances are written with three
  significant figures.
- "First stage" covered 36 finishes labelled stage 2 to 7, the first of their race in the file.
- The limit on hilly stages said more than was measured: it is the chance given to the winner, on
  2021.
- 2021 was read by two runs, the first stopped by the staging checks, and scored once. The page and
  the README say scored.

Left as is: the sentence on the winner and the notices stand above both tabs. They give results, but
in a part of the page that is not presented as known before the start.

## 2026-12-16: How the finish line is drawn

The race page draws the observed finish: each classified rider at their official gap behind the
winner. `finish_line.py` prepares groups, positions and labels; the component in `app/components`
only draws them.

- The dots do not move. Play sweeps a clock from the line to the far end, and a dot fills when the
  clock reaches its time, so that a paused picture is exact. Dots running to the line would have
  been an animated race, and would have piled up on it.
- The road is linear over the first 120 seconds, on three fifths of its width, and linear again on
  the rest up to the last rider; the break is marked. A finish within 120 seconds is linear
  throughout. One linear scale crushed the front of mountain stages.
- A group is the riders of one official time, with no threshold. A group too large for one column
  extends behind its place; its mark on the axis stays at the exact time.
- Colour is the rank the forecast gave the rider, in three steps of one hue (1 to 3, 4 to 10,
  beyond), checked for both themes. A rider outside the forecast field is a grey ring.
- Riders whose time contradicts the ranking, or cannot be read, are listed under the road. The 12
  finishes with most gaps missing have no road.
- The page puts its own folder on `sys.path`: after a page test, the processes of a pool run the
  script again without it, and four tests of the tuning failed.

Seen in a browser on stages 1, 13 and 20 of the 2019 Tour: the number of dots at each time matches
the table, no two dots overlap, and a finish of 198 riders in one time fits. A phone was emulated by
its width only; no real phone was tried.

## 2026-12-16: What a review of the finish line changed

The review found nothing of the result in the forecast, and no rider lost or drawn twice by the
component itself. It found a scale and statements that were wrong, corrected before the page was
published and decided by Alban on 2026-12-16.

- The road was broken as soon as the last rider was more than 120 seconds behind. Below 200 seconds
  the three fifths given to the first two minutes then stretched the rest, on 84 finishes, the
  opposite of what the page said. It is now broken only beyond 200 seconds. This replaces the rule
  of "How the finish line is drawn".
- The caption spoke of a broken axis under roads that had none, and did not say that a large group
  extends behind its mark.
- The clock rounded to the nearest second, and could show a time before its riders had arrived. It
  rounds down.
- The share of times that contradict the ranking counted the unreadable ones as read. It is among
  the times read; the figure shown stays 0.5%.

Found and not corrected: one rider, Josu Zabala, has two identifiers, with Portugal and with Spain as
country, on 23 finishes of 2017 and 2018. Each of the two is in the forecast field, so the field of
those finishes counts one rider too many, and the road draws two dots. The two seasons are among
those the settings were chosen on. Joining them changes the staging tables and published figures: it
is left for a change of its own.

## 2026-12-17: What the public page shows, and what reproduces Plackett-Luce

The README is cut for a reader with five minutes. "Where it breaks" keeps the five limits that change
how the answer reads; the stage types written after the races, the retroactive disqualifications and
the simulator without team tactics are in `model_card.md`. The rider counted twice on 23 finishes of
2017 and 2018 is named in the card and not in the README; what they change in the figures was not
measured. The
animation and the screenshot are taken from the online app, on the finish it opens on.

The chance given to the winner, 3.0% against 2.1%, is new in the README. It is the exponential of
minus the log loss of `reports/eval_2021.md`, and reads nothing else.

Plackett-Luce has two targets. `make ratings-plackett-luce` runs the search of its setting.
`make check-plackett-luce` computes again the log loss on 2012 to 2018, the two fitted numbers and
the replay of 50 finishes, which came from a run that left no script. It stops on a figure that
differs from the one published. The figures of 2019 already came out of `make eval`. Those of 2021
cannot be computed again, since the test season is read once: a test checks that the README and the
card quote its report.

Earlier entries called the reviews of the work independent readings. They now say reviews: nothing
in the repository shows who made them.

Run once on 2026-12-17 with no earlier score read, `make ratings-plackett-luce` scored the 640
settings again and wrote `reports/plackett_luce_settings.md` without a change.

## 2026-12-17: What a review of the public page changed

The review found the figures right and nothing of the result in a forecast. It found sentences of the
shortened README and of `docs/reproducing.md` that said more than the reports, and a check that could
agree with itself.

- 2019 chose no setting and no number, but it did decide which model is kept. Both documents say so.
- "These shares have no interval" had been dropped from the favourites. It is back.
- On hilly stages the Brier score of the top 10 is slightly below the reference's. "Nothing is
  gained" is now about the winner alone.
- "No forecast sees its future" left out the stage types read later and the retroactive
  disqualifications. They are named beside it.
- `make check-plackett-luce` compared the log loss with the report that
  `make ratings-plackett-luce` writes again. It now holds 3.7432 itself, and a test checks that the
  committed report gives the same.

The animation says which stage it shows. Not changed: the search still writes its report before it
stops on another setting, which `docs/reproducing.md` now says, and several secondary figures of the
README are not covered by a test.

## 2026-12-17: The forecast and the draw on the race page

Written before the code of `forecast_views.py`, and decided by Alban on 2026-12-17. The race page
gets the two views of "What the first version of the app holds" that were left: the forecast before
the start and one draw of the model. No model, setting or table changes.

- Strengths. They are not in `app/data/`, and need not be: the chance of winning is the softmax of
  1.064 times the strengths, so 0.801 times its logarithm gives the strengths at the scale of the
  top 10, up to a constant. Checked before this entry on the finish the page opens on: 100,000
  draws give back the published chances of the top 10 within 1.1 points.
- One scale for a draw. The table gives the chance to win at the scale of the winner, and the top
  10 and the median place at 0.801 times it. An order of finish can follow one only. It follows the
  scale of the top 10, the rule for places of "What the tables of the app hold", so the places, the
  top 10 and the median agree with the table. The share of the draws a rider wins then differs from
  the chance to win of the table, lower for a favourite: over the 2,181 finishes the largest
  difference of a finish has a median of 3.9 points and reaches 22. The page shows both and says why.
  Rejected: the scale of the winner, which would make the draws disagree with the top 10; two draws,
  one per scale, which would be two different finishes under one name.
- Seed. It starts at 1 for every finish, fixed before any draw is looked at; a new draw adds 1. The
  order shown is the first of the 10,000 draws of its seed.
- What the views read. The chances, the names and the team before the start of the riders of the
  field, never a column of the result, and no time is sent to them. For a one-day race or a first
  stage the field is the riders who finished, and both views say that chances are given that the
  rider finishes.
- What is drawn. The forecast view puts the riders in the order of their chance to win, the axis
  being a rank. The draw puts them in the order drawn. Neither has a time.
- Check. Only the chance to win has an exact value at the scale of the draws. Over 10,000 draws at
  seed 1, the share of draws each rider wins is within one point of it, on three finishes named in
  advance: the one the page opens on, the largest field (`2013-giro-d-italia-01`) and the finish
  with the strongest favourite. Over all 2,181 finishes a few could exceed one point by chance.
- The page still opens on the observed finish, which the README shows.

A phase of visual layout, 5 bis, is added after this one. The integration plan had none, and the
online page shows its drawing below the first screen of a phone. It changes the theme and the order
of the page, not what the page says.

## 2026-12-17: What a review of the forecast and the draw changed

The review found nothing of the result in either view, and the strengths given back exactly up to a
constant. It found statements that said more than what is done, and one of them was a defect.
Corrected before the views were published, and decided by Alban on 2026-12-17.

- The seed did not go back to 1 when the finish changed, against "It starts at 1 for every finish"
  of "The forecast and the draw on the race page". It does now; a change of view keeps it.
- A share of the draws below the chance to win of the table holds for the favourite only. The second
  favourite wins more draws than the table says on 8 of the 2,181 finishes, the third on 19.
- The axis of the two views is the order of the list, not the rank: riders of equal chances, on
  1,061 finishes, stand one after the other. None of them is among the first ten.
- The team is not always read before the start. For a one-day race or a first stage, the tables take
  it from the row of the finish itself (`marts.py`). It says nothing of the order or the time.
- The one-point check compares the draws with the same multiple it applies, so it checks the draws,
  not the agreement with the tables. That is what the check of the chances of the top 10 does.
- Beside each other, the figures of the draws and those of the tables come from different draws.
  The page says that small differences are chance.

Left to the phase of layout: the sentence on the winner stands above the view of the forecast.

## 2026-12-19: The layout of the race page

Two layouts were built on a copy of the app and photographed on a phone and a desktop screen, one
with the key figures above the drawing and one with the drawing first. Alban kept the first. It
answers the question of the page before the drawing; on a real phone, whose browser bars take some
height, the foot of the drawing can fall below the first screen, which the second would have avoided.

- The key figures follow the view: the winner with what the forecast gave under the observed finish,
  the favourite under the forecast, the first of the draw under the draw. The result is no longer
  written above the forecast.
- One line under the figures, above the drawing, says what the season is worth and what is wrong
  with the finish itself. The full notices are folded under "About these figures". For a one-day
  race, or a stage with no earlier stage in the file, the line starts with the field: the riders
  who finished, known only after the start. The frame around the figures went so that the drawing
  stays on the first screen of a phone for the race shown first; on a one-day race, a first stage
  or the simulated view it starts there and ends below.
- The road of the observed finish names the winner and, where they are on the road, the riders the
  forecast ranked 1 to 3, with "forecast" written beside the rank: a bare number beside a finish
  reads as a place.
- The tables draw the two chances as bars and leave the team to the column menu.
- The theme is set in `.streamlit/config.toml`, light and dark, with no font or library loaded from
  elsewhere. Text on its backgrounds has a contrast of at least 13 to 1, the accent at least 4.5.

Unlike what "The forecast and the draw on the race page" announced, this phase also changes some of
what the page says: the figures above the drawing, and the names on the road.


## 2026-12-20: The stage race page

Written before the code.

- A second page, "Stage race", for the stage races of 2012 to 2020. It puts what the race simulator
  gives at the start of a race next to what happened: the stage wins expected and real, by team and
  by rider, the chance of at least one, the stage that suits each rider, and, stage by stage, the
  real winner with the chance given at the start. A cursor cuts the race after a stage: the stages
  are drawn alone, so the first ones do not depend on those after.
- The page calls `simulate_race` as it is: 10,000 draws, seed 0, no uncertainty of the ratings.
- One table more, `app/data/cards.parquet`: the log strength at the start of the race of each rider
  of the field, for each stage. It holds no terrain class, which stays in `wikipedia.parquet` under
  its own licence. The field, the teams and the real winners are read from `riders.parquet`. A card
  takes no variance of the ratings, the page never drawing with it.
- The cards of all the races are built in one pass over the seasons, and `race_card` is that pass
  for one race. It so learns the editions in the order of the forecasts, by end, start and name,
  where it took them by end date alone. Measured on the races of 2012 to 2020, the log strengths of
  a card move by at most 6.4e-5 for the Tour of 2012, 5.5e-3 for the Tour of 2019 and 2.5e-3 for the
  Tour of 2020; no figure published in the README, the model card or the reports comes from the
  simulator. The 252 cards take 165 seconds in one pass, where one race alone took 10 seconds.
- The page shows the wins expected as the sum of the chances of the stages, which is exact, and not
  as the mean of the draws. For the Tour of 2019 it gives the `stage_wins_exact` of
  `python -m cycling_ratings.simulate_race` for the teams (1.914948 for Jumbo-Visma), and the same
  chances of at least one as the command, the draws being the same.
- Checks: the wins expected add up to the number of stages, whatever the cut; two runs of
  `make marts` give the same files to the byte; the three tables there before are unchanged; the
  four files weigh 4.39 MB in all, 0.90 MB for the cards.
- Not in the page: a race drawn stage by stage, the uncertainty of the ratings, withdrawals, the
  general classification, the Tour of 2021.

### What a review of the stage race page changed

The review found no leak: a card holds only what ended before the start of the race, and the real
places feed the column "Real" and nothing else. It asked for four changes, made before the push.

- The limits say that the field, the riders classified in the first stage, is known only after that
  stage, so a rider who did not finish it has no chance in any stage.
- On a page of 2019 races, the notice says that the forecasts scored were those of the race page,
  not these.
- "These chances are not those of the race page" is true from the second stage on: the first stage
  has the same field and nearly the same strengths. The limit on the favourites of the top 10 is
  removed, the page showing no top 10 chance.
- A test compared the cut race with a call of the same function. It now checks that adding a stage
  to the cut only adds wins to the earlier ones, and that the added wins sum to 1.

The chances of at least one come from the draws and are known to about 0.5 points near 50%, where
the wins expected are exact; the page says so. Computing them exactly, as one minus the product of
the chances of the stages, is left for later: the page would no longer be what `simulate_race`
gives.


## 2026-12-21: The reliability page

Written before the code.

- A third page, "Reliability", says what the model is worth and where it breaks. Every figure on it
  is a cell of `reports/eval_2021.md` (or, for 2019, of `reports/eval_2019.md`): nothing is
  recomputed, no model is fitted or tuned, and no result of 2021 is read, only the report that
  `scripts/evaluate_test.py` wrote once.
- The figures reach the page through `app/data/reliability.parquet`, so that the app keeps reading
  `app/data/` and nothing else. One row per cell: the report, the section, the group, the row, the
  column, the value and its interval (or the text of the cell, for a rule). `python -m
  cycling_ratings.reliability` writes it from the two reports alone, in seconds, and `make marts`
  calls it after the other tables. Reading the Markdown of the reports at run time was the other
  choice: it makes the app depend on where the reports are on the host, and the page parse
  Markdown at each visit.
- A test reads the cells of the reports its own way and checks every row of the table against
  them, and that the page shows no figure that is not a row of the table.
- From top to bottom: the four limits, then the comparison of the models on the 184 stages with an
  earlier stage of 2021 (the floor, the reference, the Elo, the Elo by terrain, Plackett-Luce), the
  criteria C3 and C4 with their bounds, the calibration of the top 10, the method, why 2021 is not
  on the race pages, and the sources, which are those of the other pages.
- The four limits, in this order, are those of "Where it breaks" in the README that can be said in
  two lines: one season and a partial one; on hilly stages the winner is not better given than by
  the points ranking; the favourites are over-estimated; the one-day races and first stages are not
  judged. They are visible without scrolling at 375 x 812 and at 1280 x 800. The fifth, that nothing
  is claimed on one rider on one terrain, goes with the other limits of the model card under "More
  limits".
- The calibration is drawn for Plackett-Luce and the reference on the stages with an earlier stage
  of 2021: mean probability against share observed, by band, with the diagonal. The table of the
  same figures is in a second tab. The 2019 figures of the top band are quoted in the limit on the
  favourites, not drawn: 2019 chose the model and is not a second test.
- The page says, above the table, that 2021 was scored once, and that Plackett-Luce was retained in
  2019 on the sign of a difference whose interval holds 0.
- Not in the page: the table by terrain class beyond the hilly line (it follows the classes of
  Wikipedia, which are under CC BY-SA and stay in the reports; `reliability.parquet` holds only the
  hilly row of that table), the figure of the README, the Tour of 2021, any recomputation.
- The numbers 0.71 and 0.80 (strengths given back by a synthetic peloton) come from
  `reports/plackett_luce_settings.md`, not from the two reports: the page gives the limit without
  them and points to the model card.

### The reliability page, once built

- `python -m cycling_ratings.reliability` writes `app/data/reliability.parquet` (6.3 kB, 252 cells
  of the two reports) in under a second; two runs give the same bytes, and a test compares the
  committed file with what the reports give. `make marts` calls it last. A new version of Polars
  may change the bytes: the test then says to regenerate the file.
- At 375 x 812 the four limits end at 788 px, at 1280 x 800 at 378 px, in the light and the dark
  theme. The page has no horizontal scroll; the console shows only the two 404 of Streamlit
  (`_stcore/health`, `host-config`) at a direct access to a sub-page.
- The heading "Where it breaks" was dropped to keep the four limits in view on a phone: the
  limits carry their own titles.

### What a review of the reliability page changed

The review found no leak and no figure that differs from its cell. Three points were important and
are corrected, with the minor ones below.

- The first limit said that the file stops on 21 September 2021 and that two races are not in it,
  as if the date explained both. It now says what the model card says: Paris-Roubaix has no row for
  a reason not established, Il Lombardia came after the extraction. It also says that the results of
  2021 were public before the choices were fixed.
- The decision said that the table by class stays in the reports, and the parquet held all of it.
  The parquet now holds only the hilly row, the one the page quotes.
- The one-day limit is titled "not judged" (the reports score these finishes apart), and says
  "on a field known before the start" where it says they neither show nor refute the model.
- The page gives the gain of Plackett-Luce over the Elo by terrain on all the stages, with its
  interval, before the second tier; it says that the retention of 2019 followed a rule written
  before the score; the diagonal is "Given = observed", not "Calibrated"; a line under the chart
  says season, group and that the bands have no interval.
- Tests: the section of a report is cut by another method than the module's; the legend of the
  slopes, the gain over the Elo by terrain and every calibration table (row for row) have their own
  test. The test of every number is a net, not a proof: it accepts any figure of the table at any
  precision, the specific tests carry the proof.
- Left: the percentage next to a probability in the favourites limit (the model card does the
  same); the paths of `make marts`, which need the root of the repository.

## 2026-12-21: Closing version 1.0

What version 1.0 is, and what was checked before it was tagged. No model, setting, file under the
fingerprint of `frozen.py` or source file changed in this step, and no result of 2021 was read
beyond the report written once.

### What it holds

- An app of three pages: the race (the forecast, one draw of it, the real finish), the stage race
  (the wins expected at the start beside the real ones) and the reliability page (the figures of the
  two reports, and where they break). The test season is not on the race pages, and the reliability
  page says why.
- The README, the model card and the reports. Every figure of the README is read from a report by a
  test: the table, the differences and their intervals, the calibration of the favourites, the number
  of stages by class and the values of the figure by class. The stages scored, the finishes of the
  one-day group and what their intervals hold are now in the same tests.
- The package version is 1.0.0, in `pyproject.toml` and `uv.lock`.
- The GIF and the capture of the README were taken from the app online, after its last change: they
  show the menu of the three pages, the selectors and the view chosen.

### What was checked

- A clone of the repository, with the lock file enforced (`UV_LOCKED=1`): `make setup`, `make lint`
  and `make test` pass (852 tests), and `make app` serves three pages without an error.
- `make marts`, run twice on the tables of the working copy, gives the bytes of the committed
  tables of `app/data/`, `reliability.parquet` included.
- The longer commands were not run again for the release. Their last full runs, each with an
  identical report, are in the entries above: `make ratings`, `make ratings-plackett-luce`,
  `make check-plackett-luce` and `make eval`. `make audit` and the script of the test season were
  left alone: the first counts rows of 2021, the second cannot be run twice.
- No working note, plan or session journal is tracked, and no token is in the tree.

### What is left out of version 1.0

A rider page, rankings by terrain, the Tour de France of 2021, a question mode, the uncertainty of the
ratings and an animated race. The stage race of 2021 is not shown because the test season is read once.

### Known and left as they are

- The dates of Paris-Roubaix and of Il Lombardia of 2021 are in the model card and the README, and
  in no report: no test checks them.
- In the capture of the README, a long rider name of the table is cut, as it is in the app.
- The commits carry a university address that is not attached to the GitHub account.

## 2026-12-21: The scenarios of the game

Written before the code of `game.py`. Version 2 adds a game for the general public to the app: the
visitor picks a rider, watches the last kilometres of a scenario drawn from the model, then compares
it with the real finish. This entry covers the scenarios only; nothing changes in the app yet.

"The app shows the finish of a race, not riders moving along a route" rejected riders moving along a
course, a drawn profile and gaps in seconds on a simulated draw. Alban lifts that on 2026-12-21, for
the game only. The reason given then still holds, so the game will say on screen that it is a
simulation and keep the scenario apart from the real finish. The race page does not change.

- Order of finish. It is drawn in two steps. The winner is drawn with the chance to win of the
  table. The other places follow the scale of the top 10: 0.801 times the logarithm of that chance,
  plus Gumbel noise, sorted.
- Why not the rule of the race page. There, a draw follows the scale of the top 10 alone ("The
  forecast and the draw on the race page"), and the page shows both figures and says why they
  differ. The game says one number before the race, and the rider has to win that often: on the
  stage to the Tourmalet the favourite is given 7.0% and wins 5.3% of the draws of the race page.
  That page keeps its rule.
- What the two steps cost. Measured before this entry on 120 finishes up to 2019, 10,000 draws each:
  the share of wins is within 1 point of the chance shown; the share of top 10 is at worst 3.5
  points from that of the tables, and the largest difference of a finish has a median of 1.9 points.
- Gaps. The model gives no time. Each scenario borrows the gaps of one real finish drawn at random,
  the rider placed k-th taking the gap of its k-th classified rider. A finish lends its gaps if it has
  the same terrain class, is a stage with an earlier stage, belongs to a race that ended before the
  start of the race played, has at least 10 classified riders, and has all its gaps read, starting
  at 0 and never decreasing. 257 finishes lend to the stage to the Tourmalet. Behind the last place
  of the finish that lends, its last gap is repeated.
- Limit of the gaps. They do not depend on who wins: a sprinter can win alone in the mountains.
- Check of the gaps. For 2016, 2017 and 2018 and for each of flat, hilly and mountain, the median of
  the season falls between the quartiles of the seasons before it, for the size of the first group
  and for the gap of the 10th. These figures were seen before the rule was written: they describe
  the finishes that lend, they are not a blind test of the rule.
- Draws. 10,000 per race and seed, from which the podiums and top 10 are counted; the first 200 are
  the scenarios. Nothing of the real finish is read to draw them.
- What can be played. Stages with an earlier stage, on flat, hilly or mountain terrain. Riders start
  one by one in a time trial; in a one-day race or a first stage the field is known only afterwards.
- The first three races, all of the Tour of 2019, on which no setting was chosen but which decided
  that this model was kept. They show the model right and wrong: showing only its successes would
  mislead.

| Stage | Finish | Terrain | Real winner | Rank and chance given |
|---|---|---|---|---|
| 14 | Tourmalet | mountain | Thibaut Pinot | 1st, 7.0% |
| 11 | Toulouse | flat | Caleb Ewan | 2nd, 11.8% |
| 8 | Saint-Etienne | hilly | Thomas De Gendt | 72nd, 0.3% |

- What is staged. The moves and the gaps shown before the line, the scenery and the slope: no data
  holds them. They will lead to the order and the gaps of the scenario. No crash, puncture or
  failure will ever be given to a rider: these are real people, and nothing in the data says it.

### What a review of the scenarios changed

The review found nothing of the real finish in a scenario, and a draw that does what is written
above. The rule does not change. What the entry left out:

- Lending is not neutral. A finish with one doubtful gap lends nothing, and those are more often the
  bunched ones, so the game shows a little too many scattered finishes on flat and hilly stages.
  Below, the first group is the median number of riders at a gap of 0 that is read.

| Terrain, for the Tour of 2019 | Lend, of all | First group, lending | First group, left out |
|---|---|---|---|
| mountain | 257 of 273 | 1 | 1 |
| flat | 211 of 348 | 57 | 82 |
| hilly | 375 of 453 | 2 | 12 |


- Races of every length and level lend. In the mountains the 10th classified rider is at a median of
  about 125 seconds on the 40 stages of the Tour that lend, and 68 seconds on all 257: the gaps
  borrowed for a stage of the Tour are usually smaller than its own.
- The last gap is repeated for about two lenders in three (65% for the Tourmalet, 69% for Toulouse,
  71% for Saint-Etienne), and then for a median of 25, 33 and 37 riders. That last group is an effect
  of the rule: in the three real finishes one or two riders of the field are not classified.
- The check of the gaps tells terrains apart and little more. With the gap of the 10th of the season
  halved or doubled, its nine cases still hold; divided by four or tripled, six of nine do.
- On the 1,153 stages up to 2019 that can be played, and not a sample of 120, the share of wins is
  within 0.8 points of the chance shown, and the share of top 10 at worst 3.7 points from that of the
  tables, with a median of 1.9 for the largest difference of a finish.

In the entry above, two wordings were corrected: the gap borrowed is that of the k-th classified
rider, which is not always place k, and what the game says on screen is still to be built. The tests
now count the wins on what `game()` returns: before, the rule of the race page would have passed
them. A race with no finish to borrow from is refused with its name.

Left for the next step: the chance shown holds over the draws, not over the 200 scenarios of one
seed, so each visit needs its own seed.

## 2026-12-22: The final of the game

Written before the code of the page. The game opens on the stage to the Tourmalet: the visitor picks
a rider, watches the end of a scenario as television would show it, and reads the result. Only the
scenarios existed so far.

- What each side computes. Python gives the riders, their chances, the counts, the scenarios, the
  real finish and the seed, once. The browser holds the screens, the movement, the drawing, the
  texts and the layout of the result. It computes no figure of the model again, except to round a
  chance to a number out of 100 and to add up those of the riders given less than 1 in 100.
- One component holds the whole visit and never calls the server back. It keeps the first data it
  receives, so a page that runs again with another seed does not replace the game being played.
- The game is the first page of the app. The race page moves to `/course` and does not change.
- Several files, one script. Streamlit loads the script of a component as an isolated module, where
  an import of a file beside it does not work. Python joins the files in the order of their
  dependencies and drops the import lines; Node reads the same files with their imports. A package
  built with Vite, which the guide of Streamlit advises for several files, is rejected: the host is
  not known to install the project, and it would add npm to a project that has no build step.
- The movement is a pure function of the scenario, the rider chosen, the distance and the share of
  the final already ridden. Each rider stays in the group, slides to its back, then loses time until
  the exact gap of the scenario is reached on the line. The last to finish are the first to drop.
  The speed only changes the clock.
- A rider loses at most 30 seconds per kilometre watched, on average over the final. The loss comes
  after the rider drops, so it is faster there: up to about 70 seconds per kilometre over 500
  metres. What is beyond the 30 already exists at the start. This value is staging and comes from no
  data. The other option was to start everyone together: a rider would then lose five minutes in one
  kilometre, which nobody who follows cycling would believe. The cost, measured on ten seeds of the
  stage to the Tourmalet: the favourite starts behind in 70% of the scenarios at 1 km, 33% at 5 km
  and 16% at 10 km, hence 5 km by default.
- What a prototype showed, on the three races, 200 scenarios and three distances: the order and the
  gaps are exact on the line in the 304,200 cases, each rider of the field chosen in turn. Over
  1,800 finals of 601 moments, no rank, gap or position contradicts another and no gap shrinks.
- The start gives the winner away only where the gaps do. Among the riders still together, the
  winner to be leads as often as chance has it: 11 to 17% of the finals at 5 and 10 km. At 1 km it
  is 36 to 46% on the Tourmalet, because there the winner is more than 30 seconds ahead in 22% of
  the scenarios and so starts alone. These shares and those of the favourite above changed with the
  finishes that lend: see "Gaps lent by the grand tours only".
- Not to be taken for the real race. The word simulation stays in the picture during the whole
  final, and a line under it says what comes from the model and what is staged. The real finish
  appears nowhere before the result, which sets it apart from the scenario under its own date and on
  another background. The last gap of a scenario may be repeated by the rule of the scenarios: when
  it is not zero it is never written, only the place is.
- Seed. Each visit draws its own from 1 to 999,999 and keeps it; `?seed=` in the address replays a
  game. The scenarios are played in order and every start moves on by one, even with another rider,
  so that nobody replays a scenario whose winner they know.
- Small chances. Under 0.01 the game says "less than 1 chance in 100" and shows no dot for a win.
  139 of the 165 riders of the Tourmalet are in this case and win 24 scenarios in 100 between them,
  so the result that announces a surprise also says how often one comes.
- The dots are rounded on running totals, so that they add up to 100. A share can then be one dot
  away from its own rounding.
- The JavaScript is tested from pytest, which calls Node. Nothing is added to the dependencies. The
  tests are skipped without Node, and fail without it on the continuous integration.
- What drawing it and trying it changed:
  - The clock is a pure function beside the movement, so that its length, its pause and its longest
    step are tested. A step lasts a tenth of a second at most: a tab brought back or a slow phone
    resumes the final where it was.
  - Every rider has the same skin tone. A first version varied it with the number of the rider;
    these are real people, and the data say nothing of their looks.
  - The camera shows the first five and pulls back for the rider chosen. It gives up between 8 and
    11 bicycle lengths, where everyone would be too small to see, and a label at the edge then gives
    the place and the gap.
  - The scenery follows the share of the final ridden and not the seconds watched, so that a change
    of speed does not make it jump.
  - A visitor whose system asks for less movement is offered the result first, and the final beside
    it.
  - In a desktop browser slowed four times, the median time between two pictures was 8 ms on both
    sizes. The final was then tried on one phone, by the author, over the home network: nothing had
    to be changed. That is one trial, without measurements.
  - Kept after the trial: 30 seconds per kilometre at most, and 5 km by default.
- What an independent review changed. The result did not say that the scenario is simulated or where
  its gaps come from, and a visitor who asks for less movement never read it: a line under the two
  finishes now says so. The chance of the rider is now said to be that of the model.
- Not to be put online with the Tourmalet alone. The favourite of the model won there, and the game
  would only show a success. It waits for Toulouse and Saint-Etienne.

## 2026-12-22: Gaps lent by the grand tours only

Until now a scenario borrowed its gaps from any earlier stage on the same terrain, whatever the
race. The entry on the scenarios already said that the gaps of a stage of the Tour came out too
small. From now on only stages of the Tour, the Giro and the Vuelta lend. The rest of the rule is
unchanged, and so are the chances, the orders, the podiums and the top 10.

- How the rule was chosen. The idea came from the data: the entry on the scenarios had already
  compared the 10th classified on stages of the Tour and on all of them, over seasons that include
  those below. So this is a check on the seasons that suggested the rule, not an independent test.
  Three rules were set before reading a score: every race, the races of the first tier, the grand
  tours. Each was asked for the gaps of the 271 stages of a grand tour from 2014 to 2018, with the
  finishes over before the start of the race. The score is the CRPS of log(1 + gap), averaged over
  the 2nd, 5th, 10th, 20th and 50th classified: 0 would be a perfect forecast. The intervals are at
  95%, over 10,000 draws of the 15 editions; they do not count that the best of three rules was
  kept, and 15 editions are few. Each place is scored alone: neither the size of the groups nor the
  link between the gaps of one finish is judged.

| Finishes that lend | All 271 | Mountain, 85 | Hilly, 98 | Flat, 88 |
|---|---|---|---|---|
| every race, the old rule | 0.697 | 0.599 | 1.043 | 0.406 |
| first tier | 0.685 | 0.595 | 1.024 | 0.396 |
| grand tours | 0.665 | 0.539 | 0.997 | 0.417 |
| first tier less every race | -0.011 [-0.018, -0.005] | -0.004 [-0.007, -0.001] | -0.019 [-0.035, -0.003] | -0.010 [-0.019, -0.002] |
| grand tours less every race | -0.032 [-0.062, -0.001] | -0.060 [-0.111, -0.014] | -0.045 [-0.112, +0.020] | +0.011 [+0.001, +0.021] |
| grand tours less first tier | -0.020 [-0.049, +0.008] | -0.056 [-0.105, -0.013] | -0.027 [-0.077, +0.027] | +0.021 [+0.008, +0.033] |

- What it gains. The mountains, where the 10th classified is typically at 119 seconds with the grand
  tours and 67 with every race, against 109 in the finishes that came. On hilly stages the gain is
  not certain, and on flat ones the rule is worse.
- Why it is kept. Over all the stages the grand tours and the first tier cannot be told apart, and
  the first tier is better than every race on each terrain. The choice rests on the mountains and on
  having one rule: a rule per terrain would be picked on the figures of this table.
- The gain is not steady. Season by season the difference with every race is -0.001 in 2014, -0.076,
  -0.085, -0.025, then +0.028 in 2018, and 5 of the 15 editions go the other way. The interval over
  all the stages barely leaves out 0: no overall gain is claimed.
- Nor is it shown for the first places, which the game writes most. The difference is -0.056
  [-0.093, -0.018] for the 10th classified and -0.057 [-0.093, -0.021] for the 20th, but -0.002
  [-0.043, +0.042] for the 2nd and -0.022 [-0.055, +0.010] for the 5th. In the mountains the typical
  gaps still come closer: 20 seconds for the 2nd, against 9 with every race and 18 in the finishes
  that came; 50 for the 5th, against 34 and 43.
- The score is hard on small samples, and the grand tours lend fewer finishes: 23 at least on the
  flat, against 46. Corrected for that, the difference on the flat is +0.003 [-0.007, +0.013].
- What is not known. The rule was not tried on 2019, the season that judged the model and that the
  game plays.
- What can be played. Only stages of a grand tour: the rule was measured on nothing else.
- What it removes. The check "the median of a season falls between the quartiles of the seasons
  before it" fails with the grand tours in two of its nine cases, both in 2016: the first group on
  the flat (67 riders, upper quartile 62) and the 10th on hilly stages (70 seconds, upper quartile
  67). It had been found to tell terrains apart and little more. The tests now hold the scores above
  instead. They would see a change of the data or of the code, not gaps that are hard to believe.
- What can be replayed. The tests replay the scores of the three rules. The other figures of this
  entry come from measurements made once, whose scripts are not in the repository.
- Fewer finishes lend, and the last gap is repeated less. The figures below replace those of the two
  entries on the game.

| Stage | Lend, of all | Were | Last gap repeated | Were |
|---|---|---|---|---|
| Tourmalet | 118 of 122 | 257 | 38% | 65% |
| Toulouse | 77 of 136 | 211 | 38% | 69% |
| Saint-Etienne | 126 of 136 | 375 | 27% | 71% |

- What the visitor sees on the Tourmalet, over ten seeds. Wider gaps leave more riders behind before
  the final starts:

| Kilometres watched | Favourite starts behind | Was | Winner to be leads at the start | Winner starts alone |
|---|---|---|---|---|
| 1 | 80% | 70% | 51% | 32% |
| 5 | 47% | 33% | 18% | 3% |
| 10 | 26% | 16% | 13% | 0% |

## 2026-12-22: Three races, three terrains, three views

The game only knew the stage to the Tourmalet, seen from the side of the road. It now offers the
three races of the showcase: the Tourmalet, where the favourite of the model won, Toulouse, where the
second one did, and Saint-Etienne, where the model gave the winner less than 1 chance in 100. Each
race has the scenery of its terrain, and the final can be watched as on television, from a
helicopter or on a map.

- The most a rider loses per kilometre watched depends on the terrain: 30 seconds in the mountains,
  as before, 15 on hilly roads and 12 on the flat. One rule gives the three: a rider dropped takes at
  most a sixth more time than the first over the final. It rests on assumed speeds of the first, 20,
  40 and 50 km/h. They are orders of magnitude: the data hold finishes and no speed, so nothing here
  comes from them. This is staging, and the line under the final says so.
- The other option was 30 seconds everywhere: simpler, and with more suspense at Saint-Etienne. On
  the flat a rider dropped would then ride at 35 km/h behind a bunch at 50. The price of the choice
  is paid at Saint-Etienne: at 5 km the favourite starts behind in 30% of the scenarios and not 17%.
  Measured on ten seeds, 2,000 scenarios per race. "At worst" is where the loss is the fastest, about
  2.3 times its average:

| Terrain, loss per km | Speed of a rider dropped, average then at worst | Favourite starts behind at 1, 5 and 10 km | Winner starts alone |
|---|---|---|---|
| Mountain, 30 s | 17 then 14 km/h | 80, 47, 26% | 32, 3, 0% |
| Hilly, 30 s | 30 then 23 km/h | 49, 17, 7% | 16, 1, 0% |
| Hilly, 15 s, kept | 34 then 29 km/h | 59, 30, 17% | 29, 4, 1% |
| Flat, 30 s | 35 then 25 km/h | 1, 0, 0% | 0% |
| Flat, 12 s, kept | 43 then 36 km/h | 4, 1, 0% | 0% |

- The rest of the pack is drawn in grey. At Toulouse 86% of the scenarios end with at least eight
  riders in the time of the winner; with nine riders in the picture, a bunch sprint looked like a
  breakaway. The place and the gap of a rider in grey on the line are those of the scenario. Where
  they are before the line is staged, like the rest. They are never named: only the first eight and
  the rider chosen are.
- Riders of the pack ride several abreast, 0.3 of a bicycle length apart. The rider chosen follows
  the same rule when they finish beyond the eighth place, so that they cross the line among the
  riders in grey at their exact place.
- The scenery and the map are invented. They follow the terrain of the stage and not its road, and
  the line under the final says that they are staged.
- The three races are sent together: 1.0 MB of JSON and 0.4 s of computing on a desktop, against
  0.35 MB for one. Sending each when it is asked for would save 0.65 MB, but the component would have
  to call the server back, which it never does. So the browser holds the real finishes from the
  start: nothing shows them before the result, but its developer tools do.
- The result says what the model gave the real winner before the start. Without it nothing showed
  that the model was wrong at Saint-Etienne, and the race was picked for that. The sentence is left
  out when the forecast did not know the winner.
- The place names and the dates are written by hand and were read again on the Wikipedia page of the
  edition: 13 July for Saint-Etienne, a hilly stage, 17 July for Toulouse, a flat one, and 20 July
  for the Tourmalet, a mountain one.
- What a prototype showed. Over 1,800 finals, 200 scenarios at three distances on the three races,
  the pack reaches the exact gaps on the line, no rider in grey passes another, and the rider chosen
  finishes among them at their place. In a desktop browser slowed four times, two pictures were 8 ms
  apart with the three views, whatever the race.
- What it does not prove: that three views stay smooth on a phone, or are large enough there. That
  waits for a trial.
- How the views share one final. Each frame computes one moment, and the three views draw it. The
  large view is drawn at every frame, each small one at one frame in three. Swapping two
  views moves neither the page nor the clock, and the choice is kept from one scenario to the next.
  The ranking and the word simulation are written over the large view, whichever it is; a small one
  only names the rider chosen.
- Before the line, the place written for a rider chosen who finishes beyond the eighth can contradict
  the gaps of the pack: they lose time before the count of the riders who pass them catches up.
  Over three seeds, with riders who finish between the 9th place and the 68th, this happens in 8 to
  13% of the finals at 5 km and 16 to 28% at 10 km, for 5.4 seconds at most at normal speed, and
  never at 1 km. On the line the place is exact. It is kept: the
  riders in grey are not named, and a place read from their gaps would have to be tested again.
- Distances are not on one scale. Television and the helicopter tighten a gap, on the line too: one
  minute is about 15 bicycle lengths there, and 330 metres on the map in the mountains. The gap
  written is the one to read.
- A gap on the map is a distance at the assumed speed of the terrain: 5.5, 11 and 14 m/s. Everyone is
  on it, and a rider too far behind for the road drawn waits at its foot. That is not rare. When the
  first reaches the line at 5 km, 59% of the riders are still there on the Tourmalet, about 50% at
  Saint-Etienne and 11% at Toulouse; at 1 km, 89, 78 and 35%. The line under the final says so.
- What drawing them and trying them changed:
  - With the bars of a phone browser showing, the large view is 228 pixels high, and the ranking
    covered names and riders. A name now takes the first place around its rider that nothing covers,
    and the road seen from above sits lower in a short view. At 320 by 568 the ranking still covers
    part of the view.
  - On the map, a mark of the distance left may go under the name of the rider chosen when a short
    view leaves no other place: 3 moments out of 240 on the flat, with the wide letters of the tests.
  - Turning the phone stretched the views under the buttons. The prototype had the same defect.
  - In a desktop browser slowed four times, at twice the resolution, the median time between two
    pictures was 8.3 ms and the 95th percentile 8.4 ms, on the three races and both sizes. The
    computer was plugged in. On battery, before the two new views existed and at the plain
    resolution, it was 17 ms on the Tourmalet and 25 at Toulouse, for a limit set at 20. The three
    views were not measured on battery.
  - The three races were then tried on one phone, by the author, over the home network: nothing had to
    be changed. That is one trial, with one overall answer and without measurements. Kept after it:
    the three views together, 12 and 15 seconds per kilometre, and the pack in grey.
- What an independent review changed. The line under the final did not say what the map does with a
  gap, nor that the stage lending the gaps came earlier. This entry gave a wrong size for the data,
  left out the measure on battery and said that the views could not contradict each other.

## 2026-12-22: Polars is loaded by a thread that never ends

On Windows the server of the app stopped at once, with an access violation (0xC0000005) inside
Polars, after 90 to 180 openings of a page. The game was not the cause: the race page stopped the
same way, on this branch and on `main`.

- The cause is mimalloc 3.3.2, the memory allocator that Polars 2.2.0 carries on Windows. It takes
  the thread that loads Polars for the main one. Streamlit runs a page in a thread that ends, and the
  first page that needs Polars loads it. Once Windows gives the address of that thread to a later
  one, the first use of Polars there reads a null pointer. The defect is known:
  [pola-rs/polars#31525](https://github.com/pola-rs/polars/issues/31525), where a comment gives this
  explanation.
- Checked without Streamlit, on 5,000 threads run one after the other, five times each:

| Polars is loaded by | Runs stopped |
|---|---|
| a thread that ends | 5 of 5, at the first thread given its address |
| the main thread | 0 of 5 |
| a thread kept alive | 0 of 5 |

- `app/streamlit_app.py` therefore starts a thread that loads Polars and then waits for ever. The
  price is 17 lines and one idle thread.
- Checked on the server, three pages opened at a time. "Address reused" counts the page threads given
  the address of the first one that needed Polars:

| Page | Openings | Address reused | Server |
|---|---|---|---|
| Game, before | 177 | not followed | stopped |
| Game, before, second run | 501 | never | running |
| Race, before | 156 | once | stopped there |
| Race on `main` | 165 | once | stopped there |
| Game, after | 501 | twice | running |
| Race, after | 501 | twice | running |

- The second run is why openings alone prove nothing: without the change, the server lasts as long as
  the address is not reused.
- Set aside: the tables shared between threads by `st.cache_resource` and the reading of the parquet
  files. The check without Streamlit stops with neither, and the app now runs with both.
- Rejected: going back to Polars 1.41.2, the last version tried that does not stop. The versions tried
  from 1.42.0 to 2.2.0 all do. It would undo a major version for a defect of one system. No fixed
  version was out on this date.
- On Linux, where the app is hosted, the source of Polars 2.2.0 picks another allocator, jemalloc, so
  this defect should not occur there. This was read, not tried.
- No test covers it. The thread can go once Polars carries mimalloc 3.4.1 or later.

## 2026-12-22: Two languages, a font, small screens and screen readers

The game works on three races and three views, in French, on a screen that is tall enough, for
someone who sees the picture. This entry says how it is finished. It is written before the code, from
a prototype that is thrown away. "Before" is the game at `4226f8c`.

- French stays the language by default. A button at the top of each screen switches to English and
  back, and `?lang=en` in the address opens the game in English. The button is hidden during the
  final, where a phone has no height to spare. Switching keeps the game being played.
  - Rejected: following the language of the browser. The game was designed to open in French, and a
    link that asks for English is enough to send it to someone who does not read French.
- Barlow Condensed is used for the titles, the names on the cards and what is written in the picture.
  The rest keeps the font of the app, and the other pages do not change. It is free (SIL Open Font
  License 1.1) and narrow, so a name takes less room at the same size. Two files of 22 kB, the weights 600
  and 700, are kept in the repository with the licence and sent with the component: a visitor's
  browser asks no other site for them. If the font does not load, the game shows the system one.
  - Rejected: the font of the app everywhere. It needs no file, but it is wider and says nothing of
    a race on television.
- The sentence under the final gets shorter: "A simulation, not the real race. The finishing order
  comes from the model, the gaps on the line from a mountain stage of an earlier grand tour.
  Everything else is staged."
  - It no longer lists what is staged, nor says that a gap on the map is a distance at an assumed
    speed and that riders too far behind wait at the foot of the road. This partly undoes what a
    review had asked for in the entry on the three views. Both points move to the page that explains
    the model, which is one link away from the home screen and from the result.
  - Rejected: keeping the long sentence. It takes six lines on a phone, and at 320 by 568 it ends
    40 pixels below the screen.
- When the large view is less than 220 pixels high, the ranking keeps the first three riders and the
  one chosen, and the map loses its marks of the distance left, which stays written in the corner.
  - Rejected: leaving short views as they are because they are rare. At 320 by 568 the ranking hid
    up to half of the picture.
- "Understand the model" is one page of five questions inside the game: what 7 chances in 100 means,
  where the chances come from, whether it works, where it is wrong, and what is invented in the
  final. It gives the figures of 2021 already published in the report, and no other.
  - Rejected: the same page without figures. It is shorter, and asks to be believed.

Heights in pixels, for the worst of the three races. "After" is the prototype, and English gives the
same heights as French. "End" is the bottom of the sentence under the views:

| Screen | End before | End after | Large view before | After | Ranking before | After |
|---|---|---|---|---|---|---|
| 375 x 812 | 795 | 740 | 343 x 375 | 343 x 375 | 20% of the view | 21% |
| 390 x 664 | 648 | 625 | 358 x 228 | 358 x 260 | 34% | 31% |
| 360 x 640 | 624 | 601 | 328 x 204 | 328 x 236 | 36% | 32% |
| 320 x 568 | 608, 40 too many | 547 | 288 x 148 | 288 x 164 | 51% | 36% |
| 1280 x 720 | 578 | 576 | 712 x 384 | 712 x 400 | 16% | 18% |
| 812 x 375, a phone on its side | 421, 46 too many | 402, 27 too many | 532 x 208 | 532 x 208 | 39% | 33% |

- On its side, a phone still has 27 pixels to scroll. This is accepted, as it was before.

Contrasts computed from the colours of the code, against 4.5 for a text and 3 for a sign (WCAG AA).
These are too low and will be corrected:

| Element | Light | Dark |
|---|---|---|
| Name in white on the colour of the rider, in the picture | 3.3 to 4.7, six colours in eight under 4.5 | the same |
| Dot "4th to 10th" on the page | 2.2 | 8.3 |
| Dot "Lower" on the page | 2.4 | 3.3 |
| Yellow card of the rider chosen on the page | 1.8 | 10.1 |

- The rider chosen is also told apart by the yellow alone, which a colour-blind reader may miss.
- A screen reader hears nothing during the final, neither the distance left nor the place. The two
  tables of the result have no name, and on a phone no headers. This was read in the accessibility
  tree of a browser, not heard.
- What the prototype does not prove: anything on a real phone or with a real screen reader; the font
  sent with the component, since the prototype asked Google for it; the links to the app online; and
  the size of the names in the views, since the prototype only enlarged the ranking.
- Counted again once the font and the short ranking were in, over 120 moments for television and the
  helicopter and 240 for the map, on the three races, with letters half as wide as they are high. In
  a browser the letters of the font measure 0.40 on average, and 0.50 for the widest name:
  - from 328 by 236 up, no name is under what is written over a view, and none hides a mark of the
    map. Two long names did, at the end of the road, until three places were added around the rider;
  - on a short view, a name of television still goes under the ranking in 4 moments of 120 at worst,
    at Toulouse on 288 by 164, and never on the helicopter or on the map.

### What was done about the contrasts, the screen reader and the explanation

- A test (`tests/test_game_contrast.py`) reads the colours from the code, in both themes, and asks
  4.5 for a text and 3 for a sign.
  - A name in the picture is white on the dark ink of the game (16.4), edged in 2 pixels of the colour
    of the rider, which stands out from the ink at 3.5 to 4.9. The rider chosen stays dark on yellow
    (9.0).
  - Each dot of the hundred has an edge that meets 3 on the page: the text colour for a win, the
    podium blue for the podium and for 4th to 10th, the quiet text colour for the others, without the
    transparency it had. On the dark page the podium blue gives 3.26, the lowest of them.
  - The card of the rider chosen has an edge in the colour of the text, 3 pixels thick, and a tick
    mark, so that the choice no longer rests on the yellow alone.
- During the final a screen reader is told, at most every 4 seconds of the final, the distance left,
  the place and the gap of the rider chosen: "2 km to go. Pinot 3rd, +0:12." The distance is the one
  at the moment it is said, to the kilometre, or to 100 metres in the last one, not the one of the
  fifth that was passed: an announcement held back by the 4 seconds would be wrong. Nothing is said at
  the line, where the result comes with its own heading. A 1 km final at the fastest speed lasts 6
  seconds and is still announced twice.
- The two tables are named after their title and keep their column headers, which are shown to
  nobody on a phone and read by a screen reader; the rider chosen is read as "(your rider)"; the
  hundred dots are a list named "Out of 100 races"; the large view is described by the sentence under
  it. This was read in the accessibility tree of a browser, and the announcements were read from the
  page while a final ran. It was not heard with a screen reader.
- "Understand the model" has the five answers planned. The figures of the third and the fourth are
  compared by a test with the report of the test season: 184 stages; 3.0, 2.1 and 0.7 chances in 100
  given on average to the winner, which are geometric means of the chance given (the exponential of
  minus the log loss of the winner) and are not called so on screen; 81 against 74 for the riders
  given 70 chances in 100 or more of the top 10. A test also checks that the model does no better
  than the reference on hilly stages, which the fourth answer says.
  - "Since 2010" in the second answer is the scope of the project (elite men, 2010 to 2021, the first
    two seasons settling the ratings), not the span of a figure.
- The last answer says that a gap on the map becomes a distance at an assumed speed and that riders
  too far behind wait at the foot of the road, which the shortened sentence under the final no longer
  does.

### What a review of the texts changed

An independent review of the texts against the reports found the figures exact and the wording too
firm or incomplete in a few places. Corrected:

- The "surprise" sentence said that the riders in that case win about N times in 100, as if observed.
  It is the sum of the chances the model gives them, and now says so.
- The last answer of the explanation says that the finishing order is drawn from the model's chances
  and that the gaps on the line are borrowed from another stage, which the short sentence under the
  final only implies.
- The third answer says the 184 stages are those that follow another stage of the same race, that
  the points ranking covers the last 12 months, and that the three stages of the game, from 2019,
  prove nothing alone.
- "The favourite nearly always loses" became "most of the time", "corrected for the terrain"
  "adjusted to", and the list of the dots is named "Out of 100 simulated races".

Not changed, left to the author because the text had been settled with the plan or because it costs a
line on a small phone:

- the heading of the result, "Pinot wins!", which says nothing of the scenario until the sentence
  under the tables; "In this scenario, Pinot wins!" would;
- the sentences under the final and under the result, which could say that the order is drawn at
  random from the chances and that the gaps are those of other riders;
- "too sure of the big favourites" rests on 144 cases without an interval, "it seems too sure" would
  be closer to the evidence;
- the second answer reads "men's professional races" and "the ratings of all the starters", where only
  the two top divisions are read and the field is that of the previous stage;
- "the final" for the last kilometres, which an English reader may take for "the finale".

## 2026-12-23: The home screen and the texts left open

The game becomes the first page a visitor sees, among them people who know neither cycling nor data.
It has to say what the project shows before it asks for a click. The author settled this and the
texts the review had left open.

- The home screen says, in this order: the title, the sentence on the 10,000 simulated races, the
  result of the project, the link to the explanation, the three races, the sources. The result reads:
  "A model that accounts for terrain forecasts stages better than points scored over the last 12
  months, except on hilly stages, and I show where it breaks."
  - It rests on the 184 stages of 2021 of `reports/eval_2021.md`: log loss of the winner 0.38 lower
    than that of the points ranking over all of them, lower on flat, mountain and time trial stages,
    and higher on hilly ones (3.92 against 3.81). A test fails if hilly is not the only class where
    the model does worse. The sentence says nothing of one-day races, which are not in this count.
  - The link stood under the three cards, about 575 pixels down on a phone. It moved up and is not
    repeated.
  - On screens of 375 by 664 and 360 by 640, in both languages, the first card ends at 470 pixels at
    most: result, link and one whole race are read without scrolling. No text had to be reduced.
- The heading of the result names the scenario: "In this scenario, Pinot finishes 6th". "Pinot wins!"
  alone could be read as the real race. It takes two lines on a phone, and three at 320 pixels for
  the longest names in English.
- Under the final and under the result, the game says that the order is drawn at random from the
  chances of the model and that the gaps come from other riders, on a stage of the same terrain of an
  earlier grand tour. On the five screens of the trials the sentence stays whole under the views, with
  21 pixels to spare at least.
  - "Other riders" is the rule and not a guarantee: the rider placed k-th takes the gap of the k-th
    of the stage that lends, who may by chance be the same person.
- "Too sure of the big favourites" gives way to what was seen: when the model announced more than a
  70% chance of the top 10, 81% on average, it happened in 74% of the 144 cases. The verdict had no
  interval behind it; the reader now has the three figures. The test compares the 144 too.
- "Men's professional races" becomes "men's races in the top two divisions", which is what was read.
  "Everyone in the race" stays, though the field is that of the previous stage.
- In English "the final" becomes "the finale" wherever a visitor reads it: the final is a match, the
  finale the end of a race.
- `/course` opens the race page without the game, for a reader who comes for the analysis. While the
  race page was the home page, this address answered "Page not found".

## 2026-12-23: Every stage of the grand tours

The game offered three stages of 2019. A visitor has to be able to find a stage they remember and
play it. The author settled the rules below before the code. They choose what is shown; they
evaluate nothing, and no setting of the model changes.

A stage is offered when:

- it is a road stage of a Tour, a Giro or a Vuelta, flat, hilly or mountain, with an earlier stage
  of its race, so that its field is known before the start;
- at least 10 earlier stages of the grand tours, of the same terrain, can lend it their gaps;
- its real first ten places are all in the file, with a gap that can be read for each;
- the forecast gave a chance to the rider who won it.

The result of a stage is read only to tell whether it is complete and whether its winner had a
forecast. The order of the first ten counts for nothing else.

Counted on the published tables:

| Stages | Count |
|---|---|
| Road stages of the grand tours with a terrain and an earlier stage, 2012-2020 | 482 |
| with 10 stages or more that can lend their gaps | 433 |
| with a complete real top 10 and a forecast for the winner | 371 |
| without 2012 | 366 |

2012 is left out because only 5 stages of one Vuelta would remain of it. The 366 stages are in 24
grand tours of 2013 to 2020: 114 of the Tour, 127 of the Giro, 125 of the Vuelta; 140 hilly, 130
mountain, 96 flat. At least 13 earlier stages lend to each.

The page no longer receives the races with its first load. It receives the list of the stages and
asks for one race when a visitor picks it; the server answers with what `game()` draws, unchanged.
On a trial on this computer, an answer took 1.0 s the first time and 0.17 s afterwards. Rejected:

- computing every race in advance and sending them all, about 130 MB to load or to store;
- drawing again in JavaScript, which would keep two engines to hold identical.

The list sent to the page holds no winner and no place.

Two things are said on screen:

- the settings of the model were chosen on 2012 to 2018, and 2019 chose it: on the 273 stages
  offered of 2013 to 2018, it may look better than it is. A forecast still reads the past only;
- 49 of the stages offered have, in their real first ten, a row that was missing from the file and
  was put back.

## 2026-12-23: The names of places and riders

Every stage brings in places and riders the three stages of the game did not show.

- Places are read on the cached page of each edition, by a module of their own: the reader of the
  stage tables is one of the frozen files. A name is shown up to its first parenthesis, comma or
  slash; `src/cycling_ratings/place_names.csv` holds the ones corrected by hand, and the French names
  of some cities. Other foreign names stay as English Wikipedia writes them.
- A rider is called by the surname in use, from a list written by hand: many Spanish and Latin
  American riders have two surnames in the file and are known by the first, which no rule tells from
  a surname such as "De Gendt". Where two riders of a stage share a name, the initial is added, then
  as many letters of the first name as tell them apart.
- "Boasson-Hagen", in the three stages already offered, is now written "Boasson Hagen". Nothing else
  changes in them: at the same seed their scenarios are identical.

## 2026-12-23: Picking a stage in the game

- The page asks for a race with the identifier of the stage and a request number that grows. It opens
  a race only if it is the last one asked for, so two quick clicks open the second. Leaving the
  screen gives up the request. After 15 seconds without an answer the page says so and the list
  stays usable; an answer that comes later opens nothing.
- A race already received opens at once. The request is sent all the same, so that the server writes
  the stage in the address: otherwise the address would name another stage than the one on screen.
- The address keeps `?stage=` after a return to the home screen, so reloading opens that stage again.
  Left as it is: clearing it takes one more exchange with the server, for a reload nobody has to
  make. A stage named in the address opens once: when the page runs again for another reason, the
  screen stays where it was.
- The question of a stage does not say which race it belongs to, and a stage at random comes
  unannounced: a line under the question gives the race, the terrain and the size of the field.
- The ribbon of the stages repeats what the lines say, so a screen reader skips it. Its colours reach
  3 to 1 against both backgrounds, which the light green of the landscapes does not.
- Grey stages are 135 of the 501: 62 with an incomplete finish or a winner without a forecast, 55
  first stages or time trials and 18 absent from the file, 13 of them team time trials. Two of the 18
  had no finish to give: stage 19 of the 2013 Giro and stage 19 of the 2019 Tour. None is left out for
  lack of stages that can lend their gaps, so the sentence on screen does not name that reason.

What the checks found, in Edge on this computer, running on its battery:

| | Three races | Every stage |
|---|---|---|
| Home screen ready, median of 6 | 2.1 s | 1.1 to 1.3 s |
| Received from the server by then | 1,176 kB | 266 kB |
| From the click to the choice of the rider | no exchange | 0.49 s the first time, 0.43 s afterwards |

- The 366 stages were each opened from the list and played to the result: the question, the race and
  the real winner on screen are those of the tables. Every edition fits screens of 320, 375 and 1280
  pixels in both languages.
- A tab of the browser crashed three times during these checks, each time as a stage was opened. The
  cause was not found: 608 more stages opened in a row, with the same clicks, did not bring it back.
- The page grows by about 2 MB for each stage opened, until it is closed. Part of it is the race, kept
  on purpose; the rest is Edge, which keeps the named radio buttons removed from a shadow tree, on an
  empty page too. Left as it is.
- The final is drawn as fast as before: a median of 25 ms between two pictures, processor slowed
  down 4 times, for this version and for the one with three races. On mains power this version
  takes 8.3 ms, as the older one did.

## 2026-12-23: What a review of the stage list changed

A second reading of the rules and of the sentences on screen, after the checks above. It found no
forecast and no lent gap that reads a stage of the same day or later, and nothing changes in the
model or in the list. Sentences changed, here and in the game.

- The rule on the winner. The first entry said that the order of the first ten changed nothing to the
  list. It does through the winner: 5 of the stages offered have, in their first ten, a rider without
  a forecast, and would be left out if that rider had won. A test now holds this case.
- The choice of the stages is not neutral, and works against the model. Of the stages of 2013 to 2019
  whose winner had a forecast, 320 are offered and 52 are not:

| | Stages | Mean chance of the winner | Log loss |
|---|---|---|---|
| Offered | 320 | 4.6% | 4.07 |
| Left out | 52 | 8.4% | 3.23 |

  Flat stages go most often: 45 of 141 over 2013 to 2020, against 10 of 150 hilly and 7 of 137
  mountain ones. An average over the stages of the game would therefore say less for the model than
  it deserves. The game gives none, and its explanation now says that its stages do not judge it.
- 2019. The explanation named the seasons of the settings only, though 47 stages of 2019 are offered,
  the three of the home screen among them. It now says that 2019 chose the model. The line under the
  result stays for 2013 to 2018. The rule for lending gaps was itself chosen on stages of 2014 to
  2018, 238 of which are offered.
- The places put back. The number counts the first ten, while the table shows five and the rider
  picked: on 20 of the 49 stages one of these places is below the fifth, and on 10 all of them are.
  The sentence now says "among the first ten", and that place and gap repeat an earlier stage of the
  race.
- "Its chances may look better than they are" could be read as the chance of one rider. The sentence
  now speaks of the model. "Knowing nothing of the finish", before the choice of the rider, was too
  much for the seasons that served to choose the settings: the chances are now said to come from the
  results known before the start.
- Grey stages. 3 of the 62 have a complete finish, but their winner is missing from the results of
  the stage before and has no forecast: stage 13 of the 2014 Tour, stage 17 of the 2019 Tour and
  stage 17 of the 2020 Vuelta. 9 second stages are grey because the file lacks the first. The
  sentence said "first stage or finish incomplete"; it now says "start of a race or incomplete data".

## 2026-12-23: The README opens on the game

- Two links come first: the game, in English, and the race page for a reader who wants the analysis.
  The address of the app alone now opens the game, so it no longer stands for the three pages.
- The animation shows one whole game, seed 482913, first scenario: the seed of the checks, not a
  scenario picked for its result. The rider chosen has the best chances, does not win in it and won
  the real stage. The frames come from the page itself; the finale is shown twice as fast as at the
  quickest speed of the game, and the caption says it is sped up.
- The capture of the race page goes: it showed the page the other animation already shows, under a
  menu of three pages that are now four. That animation is taken again for the same reason.
- No published figure changes. The new ones, the count of the stages and what the caption says, are
  tested against the tables.
