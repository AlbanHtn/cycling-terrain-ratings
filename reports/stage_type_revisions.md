# Stage types before and after the races

Source: English Wikipedia, revisions of race pages (CC BY-SA 4.0). The rules are in `docs/decisions.md`, "How the revisions are compared". Written by `uv run python -m cycling_ratings.ingest.revision_check`.

50 typed first-tier stages of 2015 to 2019: 42 stages compared, 2 changed (4.8%), 7 without a type in the old revision, 1 without an old revision. Verdict: kept (at most 5% of changes, at least 30 stages compared).

Check of the reader used on old revisions: on the revisions read today, it gives the type of the table for 50 of the 50 stages, and for 713 of the 713 stages the sample is drawn from.

## Changed

| Edition | Stage | Type today | Type before | Old revision | Revision today |
| --- | --- | --- | --- | --- | --- |
| 2015-criterium-du-dauphine | 2 | flat | hilly | 665526595 | 1360097882 |
| 2016-tour-de-france | 2 | flat | hilly | 727896563 | 1330644520 |

## Without a type before the race

| Edition | Stage | Type today | Type before | Old revision | Revision today |
| --- | --- | --- | --- | --- | --- |
| 2018-amgen-tour-of-california | 1 | flat | - | 838630520 | 1335911269 |
| 2018-binck-bank-tour | 7 | hilly | - | 853090829 | 1335910921 |
| 2018-criterium-du-dauphine | 6 | mountain | - | 844052355 | 1360097893 |
| 2018-itzulia-basque-country | 3 | hilly | - | 816459261 | 1383809672 |
| 2018-tirreno-adriatico | 2 | flat | - | 829139822 | 1390097194 |
| 2019-paris-nice | 5 | itt | - | 886821708 | 1296268445 |
| 2019-volta-ciclista-a-catalunya | 5 | flat | - | 886821455 | 1199093695 |

## Without a revision before the race

| Edition | Stage | Type today | Type before | Old revision | Revision today |
| --- | --- | --- | --- | --- | --- |
| 2018-presidential-cycling-tour-of-turkey | 3 | hilly | - | - | 1296221426 |

## Same

| Edition | Stage | Type today | Type before | Old revision | Revision today |
| --- | --- | --- | --- | --- | --- |
| 2015-criterium-du-dauphine | 5 | mountain | mountain | 665526595 | 1360097882 |
| 2015-criterium-du-dauphine | 7 | mountain | mountain | 665526595 | 1360097882 |
| 2015-eneco-tour | 5 | hilly | hilly | 675314694 | 1372562619 |
| 2015-giro-d-italia | 3 | hilly | hilly | 661469427 | 1372585088 |
| 2015-giro-d-italia | 7 | flat | flat | 661469427 | 1372585088 |
| 2015-giro-d-italia | 11 | hilly | hilly | 661469427 | 1372585088 |
| 2015-giro-d-italia | 15 | mountain | mountain | 661469427 | 1372585088 |
| 2015-tirreno-adriatico | 3 | hilly | hilly | 650662557 | 1372828368 |
| 2015-tour-de-france | 2 | flat | flat | 669812250 | 1364977318 |
| 2015-tour-de-france | 8 | hilly | hilly | 669812250 | 1364977318 |
| 2015-tour-de-suisse | 1 | itt | itt | 666666791 | 1312689448 |
| 2015-vuelta-a-espana | 16 | mountain | mountain | 677225709 | 1364512190 |
| 2015-vuelta-a-espana | 21 | flat | flat | 677225709 | 1364512190 |
| 2016-tirreno-adriatico | 4 | hilly | hilly | 708737374 | 1199072686 |
| 2016-tour-de-france | 8 | mountain | mountain | 727896563 | 1330644520 |
| 2016-tour-de-pologne | 3 | hilly | hilly | 724633238 | 1334106352 |
| 2016-tour-de-romandie | 1 | flat | flat | 717127236 | 1356286477 |
| 2017-binck-bank-tour | 4 | flat | flat | 782363907 | 1344343706 |
| 2017-giro-d-italia | 1 | hilly | hilly | 778729925 | 1377731679 |
| 2017-giro-d-italia | 15 | hilly | hilly | 778729925 | 1377731679 |
| 2017-paris-nice | 8 | hilly | hilly | 768587236 | 1373819200 |
| 2017-santos-tour-down-under | 3 | hilly | hilly | 760433102 | 1373855177 |
| 2017-tour-de-france | 21 | flat | flat | 788306570 | 1388468381 |
| 2017-tour-de-pologne | 3 | mountain | mountain | 792630455 | 1296899388 |
| 2017-tour-de-romandie | P | itt | itt | 776787344 | 1373855355 |
| 2017-tour-de-romandie | 3 | flat | flat | 776787344 | 1373855355 |
| 2017-tour-de-romandie | 4 | mountain | mountain | 776787344 | 1373855355 |
| 2018-giro-d-italia | 7 | flat | flat | 839475370 | 1374191200 |
| 2018-giro-d-italia | 8 | mountain | mountain | 839475370 | 1374191200 |
| 2018-la-vuelta-ciclista-a-espana | 12 | hilly | hilly | 856406875 | 1383809689 |
| 2018-tour-de-france | 20 | itt | itt | 849145034 | 1386500620 |
| 2018-tour-de-suisse | 5 | mountain | mountain | 844723546 | 1296893320 |
| 2018-volta-ciclista-a-catalunya | 7 | hilly | hilly | 831131547 | 1312691295 |
| 2019-amgen-tour-of-california | 6 | mountain | mountain | 896609191 | 1374931174 |
| 2019-giro-d-italia | 7 | hilly | hilly | 896503537 | 1383809931 |
| 2019-giro-d-italia | 10 | flat | flat | 896503537 | 1383809931 |
| 2019-giro-d-italia | 21 | itt | itt | 896503537 | 1383809931 |
| 2019-la-vuelta-ciclista-a-espana | 4 | flat | flat | 912015420 | 1334273636 |
| 2019-tirreno-adriatico | 6 | flat | flat | 887445288 | 1199092084 |
| 2019-tour-de-france | 17 | hilly | hilly | 904981536 | 1383810098 |
