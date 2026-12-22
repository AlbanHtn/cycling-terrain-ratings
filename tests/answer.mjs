// Answers, in JSON, the calls read on the standard input: a name exported by the module given as
// argument, or a function below, followed by its arguments. A value that is no function is given.

import { readFileSync } from "node:fs"
import { pathToFileURL } from "node:url"

const module = await import(pathToFileURL(process.argv[2]))

// for each scenario and each rider chosen, [rider, rank, seconds] on the line
function ends(game, km) {
  return game.scenarios.map((scenario, salt) =>
    game.riders.map((_, chosen) =>
      module
        .stateAt(module.film(scenario, chosen, km, salt), 1)
        .map(({ rider, rank, seconds }) => [rider, rank, seconds]),
    ),
  )
}

const films = (game, km) =>
  game.scenarios.map((scenario, n) => module.film(scenario, n % game.riders.length, km, n))

// the states of each scenario from the start to the line, another rider chosen each time
function along(game, km, steps) {
  return films(game, km).map((riders) =>
    Array.from({ length: steps + 1 }, (_, step) =>
      module
        .stateAt(riders, step / steps)
        .map(({ rider, rank, seconds, offset }) => ({ rider, rank, seconds, offset })),
    ),
  )
}

// for each scenario, the farthest that one of its first `places` moves in one step
function farthest(game, km, steps, places) {
  return films(game, km).map((riders) => {
    const at = {}
    let most = 0
    for (let step = 0; step <= steps; step++) {
      for (const { place, offset } of module.stateAt(riders, step / steps)) {
        if (place > places) continue
        if (step) most = Math.max(most, Math.abs(offset - at[place]))
        at[place] = offset
      }
    }
    return most
  })
}

const own = { ends, along, farthest }

const answers = JSON.parse(readFileSync(0, "utf-8")).map(([name, ...given]) => {
  const found = own[name] ?? name.split(".").reduce((value, key) => value[key], module)
  return typeof found === "function" ? found(...given) : found
})
process.stdout.write(JSON.stringify(answers))
