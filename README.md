# Cycling Terrain Ratings

Before a one-day race or a stage starts, what is each rider's probability of winning, finishing on
the podium or in the top 10, given the terrain?

So far the answer covers stages that have an earlier stage in the same race, not one-day races.

Data: [UCI race results](https://doi.org/10.17632/mkzht8948x) by Jesse Korf (CC BY 4.0) and race dates and
stage types from [Wikipedia](https://en.wikipedia.org) (CC BY-SA 4.0). Nothing is scraped.

## The answer, so far

**[Play Le Dernier Kilomètre](https://cycling-terrain-ratings.streamlit.app/?lang=en)**, the game the
app opens on: pick a rider in one of 366 stages of the Tour, the Giro and the Vuelta, 2013 to 2020,
watch a finale drawn from the model, then set it beside the real race. The finale is a simulation,
and one game says nothing of how good the model is.

<img src="docs/figures/game.gif" width="400" alt="A game: the three stages of the home screen, the eight favourites of the stage to the Tourmalet with their chances, a simulated finale seen from the side, from above and on a map, then the scenario beside the real race.">

Stage 14 of the 2019 Tour de France, the finale sped up: Thibaut Pinot, given 7 chances in 100,
finishes 6th in this scenario, and won the real stage.

**[Go straight to the analysis](https://cycling-terrain-ratings.streamlit.app/course)**, three pages. *Race* gives, for a
finish of 2012 to 2020, what the model gave each rider and what happened (before 2019, in sample).
*Stage race* sets the stage wins expected at the start of a stage race beside the real ones.
*Reliability* gives the figures below and says where they break. The test season, 2021, is not on
the race pages: it was read once, and the page says why. The app is hosted on a free plan and
sleeps after 12 hours without a visit; the button on the page wakes it.

![The Observed view of the race page of the app, on stage 12 of the 2019 Tour de France: riders arrive on a road where distance is time behind the winner, coloured by the rank the forecast gave them.](docs/figures/finish_line.gif)

Stage 12 of the 2019 Tour de France: three riders arrive together, and the three the model had
given the best chances come 9 minutes 35 seconds later. Past two minutes the axis is broken.

A rating by terrain forecasts stages better than a ranking by the points of the last 12 months. The
model kept is a Plackett-Luce rating: one per rider plus a deviation for each of five terrain classes
(flat, hilly, mountain, individual time trial, cobbles). It was scored once on the 2021 season, on 184
stages:

| | Log loss of the winner | Brier score, top 10 |
| --- | --- | --- |
| Uniform floor | 4.98 | 0.0642 |
| Points ranking (the reference) | 3.88 | 0.0587 |
| Plackett-Luce by terrain | 3.50 | 0.0510 |

Lower is better in both columns. Before the start, the rider who went on to win had been given 3.0% on
average (geometric mean), against 2.1% with the points ranking and 0.7% if every rider had the same
chance. The reference is a points ranking, not an expert's or a market's forecast.

The difference with the reference is -0.38 on the log loss (95% interval -0.55 to -0.20) and -0.0078
on the Brier score (-0.0090 to -0.0067). The calibration slope of the top 10 is 1.03 (0.97 to 1.10).
Most of the gain is already in a simpler rating with the same split by terrain, an Elo: -0.32 of the
-0.38 on the log loss, and -0.0071 of the -0.0078 on the Brier score. Plackett-Luce adds -0.06 and
-0.0007.

![Log loss of the winner, Plackett-Luce minus the reference and minus the Elo by terrain, by terrain class, 2021. Below 0 favours Plackett-Luce. Against the reference: flat -0.55, hilly +0.11, mountain -0.49, time trial -1.59. Against the Elo by terrain: -0.04, -0.01, -0.01, -0.47.](docs/figures/gain_by_class.png)

Bars are means over classes of unequal size (49, 69, 49 and 17 stages), without an interval by
class. Gaps within 0.05 of 0 are grey.

## How I know

- **Seasons have one role each.** 2012 to 2018 chooses every setting and number, 2019 is scored once
  and decides which model is kept, 2020 only updates the ratings, and 2021 is read by a single script, `scripts/evaluate_test.py`,
  which refuses to write its report twice. A test checks that nothing else reads it.
- **No forecast reads a result dated after its start.** Before each score, a sample of finishes is
  replayed on tables cut at its date, and the run stops if a forecast changes. Two things do come
  from after a race: stage types are read from pages written later, and disqualifications are
  retroactive.
- **Every figure has something to beat.** The reference, the floor, and an interval that resamples
  whole editions. Each model is first tested on a synthetic peloton whose strengths are known.
- **Choices are written before they are used.** The setting and numbers kept are fixed in
  `src/cycling_ratings/frozen.py`. The decisions, dead ends included, are in `docs/decisions.md`, and
  the full figures in `reports/`.

## Where it breaks

- **One season, and a partial one.** The results file stops at 2021-09-21: Paris-Roubaix
  (2021-10-03) has no row, for a reason not established, and Il Lombardia (2021-10-09) came after the
  file was extracted. The results of 2021 were public before the choices were fixed.
- **On hilly stages the winner gets no more than with the points ranking.** In 2021 the log loss is below the reference's on flat,
  mountain and time trial stages, and above it on hilly stages, the largest class (69 stages). What
  Plackett-Luce adds to the Elo by terrain is concentrated: about 70% of it is in 17 time trials.
- **Favourites are over-estimated.** Riders given 0.7 or more for the top 10 finish there 74% of the
  time for a mean of 0.81 (144 riders in 2021), 70% for 0.82 among the one-day races and first stages
  of 2021, and 71% for 0.82 in 2019. These shares have no interval, and why the calibration slope
  does not show the gap was not tested.
- **One-day races are not evaluated**, although the question asks about them: their field in the data
  is the riders who finished, known only after the start. First stages of a race are in the same
  case. On these 62 finishes of 2021 the log loss gain over the reference holds 0 and the Brier gain
  does not, so they neither show nor refute the model.
- **Nothing is claimed on one rider on one terrain.** With the setting kept, a synthetic peloton gives
  back the strengths with a correlation of 0.71 to 0.80, where 0.9 was asked.

The [Reliability page](https://cycling-terrain-ratings.streamlit.app/reliability) of the app shows the first four beside the calibration table.
`model_card.md` gives the other limits, among them the second tier, where what Plackett-Luce adds
to the Elo by terrain is not distinguishable from 0, and a race simulator that knows no team tactics.

## Run it

Requires [uv](https://docs.astral.sh/uv/) and `make`. The app needs only the tables committed in
`app/data/`:

```
make setup
make lint
make test
make app
```

Rebuilding everything from the results file (727 MB) is described step by step in
[docs/reproducing.md](docs/reproducing.md). The 2021 report is the one exception: it was written once
and cannot be produced again.

## Notes

- Attribution: UCI race results, Jesse Korf, [doi:10.17632/mkzht8948x](https://doi.org/10.17632/mkzht8948x),
  CC BY 4.0. Stage types and race dates: English Wikipedia, CC BY-SA 4.0; the table of stage types
  in `terrain/` is published under the same licence, in its own folder, and so are
  `app/data/wikipedia.parquet` and `app/data/places.csv`, the towns of the stages.
- The model is described, with its limits, in `model_card.md`.
