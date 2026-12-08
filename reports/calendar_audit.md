# Calendar and stage audit

Seasons 2010 to 2019. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0), at the revisions listed in `src/cycling_ratings/ingest/wikipedia_revisions.csv`. Definitions and thresholds are in `docs/decisions.md`, "How A1, A2 and A8 are measured". Written by `make audit`.

## Verdict: NO-GO

| Point | What is counted | Result | Threshold | Verdict |
| --- | --- | --- | --- | --- |
| A1 | One-day editions and identified stages with start and end dates | 99.3% (2419 of 2437) | 95% | GO |
| A2 | First-tier listed stages matched to an identified stage | 92.7% (1280 of 1381) | 90% | GO |
| A8 | First-tier listed stages with a type | 88.5% (1222 of 1381) | 90% | NO-GO |

## By tier

The second tier has no threshold.

| Point | First tier | Second tier |
| --- | --- | --- |
| A1 | 100.0% (1517 of 1517) | 98.0% (902 of 920) |
| A2 | 92.7% (1280 of 1381) | 53.7% (475 of 884) |
| A8 | 88.5% (1222 of 1381) | 69.2% (612 of 884) |

## By season

| Season | A1, all | A2, first tier | A8, first tier |
| --- | --- | --- | --- |
| 2010 | 100.0% (192 of 192) | 93.2% (123 of 132) | 63.6% (84 of 132) |
| 2011 | 100.0% (190 of 190) | 82.0% (109 of 133) | 67.7% (90 of 133) |
| 2012 | 100.0% (209 of 209) | 95.5% (128 of 134) | 70.9% (95 of 134) |
| 2013 | 99.5% (198 of 199) | 92.5% (124 of 134) | 82.8% (111 of 134) |
| 2014 | 99.0% (197 of 199) | 95.6% (129 of 135) | 95.6% (129 of 135) |
| 2015 | 99.1% (214 of 216) | 93.8% (121 of 129) | 100.0% (129 of 129) |
| 2016 | 95.9% (283 of 295) | 85.9% (110 of 128) | 100.0% (128 of 128) |
| 2017 | 100.0% (309 of 309) | 96.6% (143 of 148) | 100.0% (148 of 148) |
| 2018 | 99.7% (327 of 328) | 92.9% (143 of 154) | 100.0% (154 of 154) |
| 2019 | 100.0% (300 of 300) | 97.4% (150 of 154) | 100.0% (154 of 154) |

## What is left out

| Tier | Editions | Without a page | Dated by a season page | Undated | Stage races | Without a stage list | Where the rule finds no stage | Identified stages confirmed by the list |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| first | 302 | 1 | 3 | 0 | 146 | 1 | 0 | 94.5% (1280 of 1355) |
| second | 384 | 104 | 100 | 10 | 196 | 44 | 55 | 92.6% (475 of 513) |

First-tier stage races without a stage list, outside A2 and A8: Presidential Cycling Tour of Turkey 2017.

Undated editions: Rund um den Finanzplatz Eschborn-Frankfurt 2013, Japan Cup Cycle Road Race 2014, Rund um den Finanzplatz Eschborn-Frankfurt 2014, GP Nobili Rubinetterie-Coppa Papa Carlo-Coppa Città di Stresa 2015, Primus Classic  Impanis - Van Petegem 2015, Gran Premio Città di Lugano 2016, Nokere Koerse - Danilith Classic 2016, Omloop Het Nieuwsblad Elite 2016, Tour of Hainan 2016, Primus Classic 2018.

First-tier editions with listed stages that have no type: Eneco Tour 2010 (8 of 8), Tirreno-Adriatico 2010 (7 of 7), Tour Down Under 2010 (6 of 6), Tour de Romandie 2010 (6 of 6), Tour de Suisse 2010 (9 of 9), Volta Ciclista a Catalunya 2010 (6 of 7), Vuelta Ciclista al Pais Vasco 2010 (6 of 6), Eneco Tour 2011 (6 of 6), Tirreno-Adriatico 2011 (6 of 6), Tour Down Under 2011 (6 of 6), Tour de Romandie 2011 (6 of 6), Tour de Suisse 2011 (7 of 9), Volta Ciclista a Catalunya 2011 (6 of 7), Vuelta Ciclista al Pais Vasco 2011 (6 of 6), Tirreno-Adriatico 2012 (6 of 6), Tour Down Under 2012 (6 of 6), Tour de Romandie 2012 (6 of 6), Tour de Suisse 2012 (9 of 9), Volta Ciclista a Catalunya 2012 (6 of 7), Vuelta Ciclista al Pais Vasco 2012 (6 of 6), Santos Tour Down Under 2013 (6 of 6), Tour de Romandie 2013 (6 of 6), Volta Ciclista a Catalunya 2013 (5 of 7), Vuelta Ciclista al Pais Vasco 2013 (6 of 6), Vuelta Ciclista al Pais Vasco 2014 (6 of 6).
