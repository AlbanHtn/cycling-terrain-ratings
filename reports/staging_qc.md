# Staging quality control

Seasons 2010 to 2020. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "What the staging tables keep", and are checked before the tables are written. Written by `make staging`.

## Tables

| Table | Rows |
| --- | --- |
| races | 731 |
| finishes | 2576 |
| results | 360753 |
| riders | 5005 |

## By season

Stages are counted by how the list of their edition confirms them.

| Season | Editions | Undated | One-day races | Stages by name | Stages by place | Stages unlisted | Results |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2010 | 56 | 0 | 28 | 131 | 7 | 23 | 27136 |
| 2011 | 59 | 0 | 28 | 127 | 6 | 27 | 27141 |
| 2012 | 61 | 0 | 28 | 146 | 4 | 29 | 30369 |
| 2013 | 61 | 1 | 28 | 141 | 9 | 14 | 28559 |
| 2014 | 63 | 2 | 29 | 156 | 7 | 0 | 28675 |
| 2015 | 72 | 2 | 35 | 157 | 8 | 6 | 29414 |
| 2016 | 74 | 4 | 39 | 208 | 21 | 26 | 41337 |
| 2017 | 77 | 0 | 40 | 218 | 6 | 44 | 43190 |
| 2018 | 84 | 1 | 45 | 228 | 12 | 42 | 42026 |
| 2019 | 79 | 0 | 44 | 239 | 5 | 12 | 38945 |
| 2020 | 45 | 0 | 26 | 143 | 4 | 0 | 23961 |

## Left out

Whole standings for the stage list and the running totals, single rows otherwise.

| Reason | Count |
| --- | --- |
| did not finish | 176 |
| listed twice | 20 |
| not in the stage list | 17 |
| running total | 17 |

Stages not tied to a listed stage, and so without a type: 227 of 2206.

## Places 1 to 20

Finishes in which every place from 1 to 20 is listed. A tie leaves a place empty and counts as a gap. 75.8% (1952 of 2576), under the 95% of A4: NO-GO.

| Tier | Kind | Finishes | Complete |
| --- | --- | --- | --- |
| first | one_day | 167 | 97.6% |
| first | stages | 1454 | 70.5% |
| second | one_day | 203 | 98.5% |
| second | stages | 752 | 75.0% |

By the position of the stage among the kept stages of its race:

| Stage | Finishes | Complete |
| --- | --- | --- |
| 1 | 302 | 90.4% |
| 2 | 298 | 78.9% |
| 3 | 277 | 70.0% |
| 4 | 263 | 70.7% |
| 5 | 238 | 68.5% |
| 6 | 185 | 68.1% |
| 7 | 119 | 64.7% |
| 8 | 524 | 63.9% |

## Riders

5005 riders, 6 of them told apart by birth year from another rider of the same name and country.
