// What is read in what the server sends: the stages it offers, whether it answers a request, and what
// the result says of a scenario, of the rider chosen and of the real finish. The figures are those of
// Python: chances are only added up and rounded to a number out of 100.

// places listed on each side of the comparison
const LISTED = 5
const RARE = 0.01

// the stages that can be played, each with its edition
export const offered = (editions) =>
  editions.flatMap((edition) =>
    edition.stages.filter((stage) => stage.id).map((stage) => ({ edition, stage })),
  )

// how many of them there are, in the first and in the last season
export function extent(editions) {
  const seasons = editions.map((edition) => edition.season)
  return [offered(editions).length, Math.min(...seasons), Math.max(...seasons)]
}

// What to do of what the server sent, while the stage `wanted` is awaited since the request `turn`:
// "open" its race, say it is "unavailable", or nothing. The page also runs for other reasons, and
// then sends no race, or the one of the address again.
export function reply(wanted, turn, sent) {
  if (wanted === null) return null
  if (sent.game) return sent.game.finish_id === wanted ? "open" : null
  return sent.turn === turn ? "unavailable" : null
}

export const chances = (pWin) => (pWin < RARE ? 0 : Math.round(100 * pWin))

// the real winner and their chance before the start, or null if the forecast did not know them
export function winnerGiven(game) {
  const winner = game.riders.find((rider) => rider.name === game.real.top[0].name)
  return winner ? { short: winner.short, count: chances(winner.p_win) } : null
}

// out of 100 races: won, on the rest of the podium, in the rest of the top 10, beyond
export function dots(rider, draws) {
  const won = chances(rider.p_win)
  const podium = Math.max(won, Math.round((100 * rider.podium) / draws))
  const top10 = Math.max(podium, Math.round((100 * rider.top10) / draws))
  return [won, podium - won, top10 - podium, 100 - top10]
}

export function comparison(game, scenario, chosen) {
  const last = scenario.gaps.at(-1)
  const crossed = scenario.order.map((rider, index) => {
    const gap = scenario.gaps[index]
    return {
      place: index + 1,
      short: game.riders[rider].short,
      // the last gap may be repeated by the rule of the scenarios: it is not told
      seconds: gap === 0 || gap < last ? gap : null,
      mine: rider === chosen,
    }
  })

  const { name, short } = game.riders[chosen]
  const top = game.real.top.map((rider) => ({
    place: rider.place,
    short: rider.short,
    seconds: rider.gap_seconds,
    mine: rider.name === name,
  }))
  // beyond the first ten the tables of the game give a place and no gap
  if (!top.some((row) => row.mine)) {
    top.push({ place: game.real.places[chosen], short, seconds: null, mine: true })
  }

  const listed = (rows) => rows.filter((row, index) => index < LISTED || row.mine)
  return { scenario: listed(crossed), real: listed(top) }
}

export function outcome(game, scenario, chosen) {
  const winner = game.riders[scenario.order[0]]
  const rare = game.riders.filter((rider) => rider.p_win < RARE)
  return {
    place: scenario.order.indexOf(chosen) + 1,
    winner: winner.short,
    surprise: winner.p_win < RARE,
    // out of 100 races, those won by any of the riders given so little
    often: Math.round(100 * rare.reduce((sum, rider) => sum + rider.p_win, 0)),
  }
}
