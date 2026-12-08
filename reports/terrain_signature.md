# Winners by terrain class

Seasons 2010 to 2018. Sources: UCI race results (Jesse Korf, CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). The measure and its verdict were fixed before any winner was looked at: `docs/decisions.md`, "How winner signatures are measured" and "The verdict on a pair of classes drops its ratio". Written by `make staging`.

## On a synthetic peloton

Pelotons, out of 5, in which a pair comes out distinct, with as many finishes of each class as the real ones.

| First | Second | Without strengths by class | With them |
| --- | --- | --- | --- |
| flat | hilly | 0 | 5 |
| flat | mountain | 0 | 5 |
| flat | itt | 0 | 5 |
| flat | cobbles | 0 | 1 |
| hilly | mountain | 0 | 5 |
| hilly | itt | 0 | 5 |
| hilly | cobbles | 0 | 3 |
| mountain | itt | 0 | 5 |
| mountain | cobbles | 0 | 2 |
| itt | cobbles | 0 | 3 |

## Pairs of classes

1676 finishes with a class and one winner, 0 left out without. Same winner counts the couples of one finish of each class, from two editions, that one rider won; expected is its mean once the two classes are shuffled within season and tier. The column without main winners drops the 2 riders with most finishes of the pair and decides nothing. Cobbles against flat and hilly: one-day races only. A distinct pair with a ratio over 0.8 is also tried merged by the models.

| First | Second | Finishes | Same winner | Expected | Ratio | Ratio without main winners | p | Corrected p | Verdict | Merge to try |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flat | hilly | 517 / 648 | 2124 | 3400.3 | 0.62 | 0.63 | 0.0001 | 0.0010 | distinct | no |
| flat | mountain | 517 / 306 | 151 | 1867.6 | 0.08 | 0.13 | 0.0001 | 0.0010 | distinct | no |
| flat | itt | 517 / 155 | 77 | 1387.3 | 0.06 | 0.09 | 0.0001 | 0.0010 | distinct | no |
| flat | cobbles | 76 / 50 | 41 | 76.2 | 0.54 | 0.46 | 0.0001 | 0.0010 | distinct | no |
| hilly | mountain | 648 / 306 | 948 | 1300.3 | 0.73 | 0.75 | 0.0001 | 0.0010 | distinct | no |
| hilly | itt | 648 / 155 | 295 | 712.9 | 0.41 | 0.47 | 0.0001 | 0.0010 | distinct | no |
| hilly | cobbles | 165 / 50 | 64 | 122.4 | 0.52 | 0.39 | 0.0001 | 0.0010 | distinct | no |
| mountain | itt | 306 / 155 | 188 | 491.1 | 0.38 | 0.41 | 0.0001 | 0.0010 | distinct | no |
| mountain | cobbles | 306 / 50 | 25 | 133.6 | 0.19 | 0.23 | 0.0001 | 0.0010 | distinct | no |
| itt | cobbles | 155 / 50 | 95 | 203.0 | 0.47 | 0.13 | 0.0001 | 0.0010 | distinct | no |

## Classes

A class has winners of its own when all its pairs are distinct.

| Class | Finishes | Winners | Most wins | Pairs distinct | Winners of its own |
| --- | --- | --- | --- | --- | --- |
| Flat | 517 | 151 | Mark CAVENDISH (42), Marcel KITTEL (39), André GREIPEL (31) | 4 of 4 | yes |
| Hilly | 648 | 287 | Peter SAGAN (25), Alejandro VALVERDE BELMONTE (19), Philippe Marc Jacky GILBERT (16) | 4 of 4 | yes |
| Mountain | 306 | 144 | Vincenzo NIBALI (13), Joaquim RODRIGUEZ OLIVER (12), Christopher FROOME (11) | 4 of 4 | yes |
| Time trial | 155 | 66 | Tony MARTIN (20), Fabian CANCELLARA (12), Rohan DENNIS (11) | 4 of 4 | yes |
| Cobbles | 50 | 24 | Fabian CANCELLARA (7), Peter SAGAN (6), Greg VAN AVERMAET (5) | 4 of 4 | yes |

## What this does not show

- Riders choose their races, while the shuffle takes any rider as able to win any finish of the season and tier. Part of a difference may come from who starts.
- Form is not separated from terrain, and a race won again in a later season counts like any other couple. Cobbled races all fall within a few weeks of spring.
- Distinct does not mean far apart: the ratio says how far.
- Only winners are counted, nothing of the places behind them.
- Different winners do not show that ratings by class forecast better.
