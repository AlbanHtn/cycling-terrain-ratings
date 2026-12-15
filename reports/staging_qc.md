# Staging quality control

Seasons 2010 to 2020. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "What the staging tables keep", and are checked before the tables are written. Written by `make staging`.

## Tables

| Table | Rows |
| --- | --- |
| races | 731 |
| finishes | 2576 |
| results | 362465 |
| riders | 5006 |

## By season

Stages are counted by how the list of their edition confirms them.

| Season | Editions | Undated | One-day races | Stages by name | Stages by place | Stages unlisted | Results |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2010 | 56 | 0 | 28 | 131 | 7 | 23 | 27243 |
| 2011 | 59 | 0 | 28 | 127 | 6 | 27 | 27274 |
| 2012 | 61 | 0 | 28 | 146 | 4 | 29 | 30523 |
| 2013 | 61 | 1 | 28 | 141 | 9 | 14 | 28686 |
| 2014 | 63 | 2 | 29 | 156 | 7 | 0 | 28765 |
| 2015 | 72 | 2 | 35 | 157 | 8 | 6 | 29522 |
| 2016 | 74 | 4 | 39 | 208 | 21 | 26 | 41512 |
| 2017 | 77 | 0 | 40 | 218 | 6 | 44 | 43337 |
| 2018 | 84 | 1 | 45 | 228 | 12 | 42 | 42373 |
| 2019 | 79 | 0 | 44 | 239 | 5 | 12 | 39188 |
| 2020 | 45 | 0 | 26 | 143 | 4 | 0 | 24042 |

## Left out

Whole standings for the stage list and the running totals, single rows otherwise.

| Reason | Count |
| --- | --- |
| did not finish | 176 |
| listed twice | 20 |
| not in the stage list | 17 |
| running total | 17 |

Stages not tied to a listed stage: 227 of 2206.

## Terrain

Finishes by class. A finish without a class updates the global rating only.

| Season | Flat | Hilly | Mountain | Time trial | Cobbles | No class |
| --- | --- | --- | --- | --- | --- | --- |
| 2010 | 37 | 37 | 23 | 16 | 4 | 72 |
| 2011 | 30 | 34 | 21 | 15 | 5 | 83 |
| 2012 | 41 | 40 | 26 | 17 | 5 | 78 |
| 2013 | 44 | 48 | 30 | 15 | 6 | 49 |
| 2014 | 64 | 62 | 36 | 14 | 6 | 10 |
| 2015 | 51 | 81 | 36 | 15 | 6 | 17 |
| 2016 | 79 | 111 | 40 | 25 | 6 | 33 |
| 2017 | 79 | 119 | 40 | 20 | 6 | 44 |
| 2018 | 92 | 116 | 54 | 18 | 6 | 41 |
| 2019 | 90 | 124 | 47 | 21 | 6 | 12 |
| 2020 | 51 | 71 | 37 | 11 | 3 | 0 |

| Source of the class | Finishes |
| --- | --- |
| catalogue | 370 |
| discipline | 24 |
| none | 439 |
| stage list | 1743 |

Of 2558 dated finishes, 430 have no class.

## Places 1 to 20

Finishes in which every place from 1 to 20 is listed. A tie leaves a place empty and counts as a gap. 86.1% (2218 of 2576), under the 95% of A4: NO-GO.

| Tier | Kind | Finishes | Complete |
| --- | --- | --- | --- |
| first | one_day | 167 | 97.6% |
| first | stages | 1454 | 82.4% |
| second | one_day | 203 | 98.5% |
| second | stages | 752 | 87.4% |

By the position of the stage among the kept stages of its race:

| Stage | Finishes | Complete |
| --- | --- | --- |
| 1 | 302 | 91.1% |
| 2 | 298 | 92.3% |
| 3 | 277 | 89.5% |
| 4 | 263 | 89.4% |
| 5 | 238 | 83.2% |
| 6 | 185 | 80.5% |
| 7 | 119 | 84.9% |
| 8 | 524 | 71.4% |

## Restored rows

1712 rows restored, 660 of them in places 1 to 20. Without the restored rows: 75.8%.

Against the first riders of each stage as Wikipedia gives them, which the rule does not read:

| Count |  |
| --- | --- |
| Stages with a result table | 700 |
| Places both list that agree | 6761 of 6840 |
| Places the file lacks | 143 |
| Restored with the same rider | 110 |
| Restored with another rider | 0 |
| Left empty | 33 |

## Gaps at the finish

The gap of each rider is read from `result` by the rules of `docs/decisions.md`, "How the gap of a rider is read".

| Status | Results | Share | Share without the restored rows |
| --- | --- | --- | --- |
| ok | 348277 | 96.1% | 96.1% |
| contradicts_rank | 10596 | 2.9% | 2.9% |
| unreadable | 3592 | 1.0% | 1.0% |

Quality of the finishes: `usable` when each of the first 10 riders and 95% of all have a gap, `insufficient` under 50%, `check` otherwise.

| Season | Finishes | Usable | Check | Insufficient |
| --- | --- | --- | --- | --- |
| 2010 | 189 | 189 | 0 | 0 |
| 2011 | 188 | 185 | 3 | 0 |
| 2012 | 207 | 201 | 6 | 0 |
| 2013 | 192 | 185 | 7 | 0 |
| 2014 | 192 | 184 | 8 | 0 |
| 2015 | 206 | 201 | 5 | 0 |
| 2016 | 294 | 281 | 13 | 0 |
| 2017 | 308 | 263 | 7 | 38 |
| 2018 | 327 | 297 | 11 | 19 |
| 2019 | 300 | 268 | 12 | 20 |
| 2020 | 173 | 145 | 7 | 21 |

Finishes listing at least 20 riders in which every rider of ranks 1 to 20 has a gap: 95.1% (2448 of 2573). Without the restored rows: 95.1% (2448 of 2573).

## Riders

5006 riders, 6 of them told apart by birth year from another rider of the same name and country.
