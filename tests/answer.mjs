// Answers, in JSON, the calls read on the standard input: a name exported by the module given as
// argument, or a function below, followed by its arguments. A value that is no function is given.

import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { pathToFileURL } from "node:url"

const module = await import(pathToFileURL(process.argv[2]))
const beside = (name) => import(pathToFileURL(join(dirname(process.argv[2]), name)))

// for each scenario and each rider chosen, [rider, rank, seconds] on the line
function ends(game, km) {
  return game.scenarios.map((scenario, salt) =>
    game.riders.map((_, chosen) =>
      module
        .stateAt(module.film(scenario, chosen, km, salt, game.terrain), 1)
        .map(({ rider, rank, seconds }) => [rider, rank, seconds]),
    ),
  )
}

const films = (game, km) =>
  game.scenarios.map((scenario, n) =>
    module.film(scenario, n % game.riders.length, km, n, game.terrain),
  )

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

// what is wrong with the riders in grey, from the start to the line: [fault, scenario, step]
function pack(game, km, steps) {
  const faults = []
  films(game, km).forEach((riders, n) => {
    const scenario = game.scenarios[n]
    const chosen = n % game.riders.length
    const before = {}
    for (let step = 0; step <= steps; step++) {
      const wrong = (fault) => faults.push([fault, n, step])
      const state = module.stateAt(riders, step / steps)
      const grey = module.packAt(scenario, chosen, km, game.terrain, step / steps)
      const named = new Set(state.map(({ place }) => place - 1))
      if (grey.length !== scenario.order.length - named.size) wrong("missing")
      const eighth = Math.max(...state.filter(({ place }) => place <= 8).map((r) => r.offset))
      if (!(grey[0].offset > eighth)) wrong("ahead")
      grey.forEach(({ index, seconds, offset }, i) => {
        if (named.has(index)) wrong("twice")
        if (i && !(offset > grey[i - 1].offset)) wrong("order")
        if (seconds < before[index]) wrong("shrinks")
        before[index] = seconds
        if (step === steps && Math.abs(seconds - scenario.gaps[index]) > 1e-9) wrong("line")
      })
      const mine = state.find((rider) => rider.mine)
      const passed = grey.filter(({ offset }) => offset < mine.offset).length
      if (step === steps && mine.place > 8 && 8 + passed !== mine.place - 1) wrong("rank")
    }
  })
  return faults
}

// seconds from the start of the final to the end of the line, the clock ticking by `step`
function elapsed(km, speed, step) {
  let clock = { u: 0, roll: 0, seconds: 0, paused: false, done: false }
  let time = 0
  while (!clock.done && time < 1000) {
    clock = module.advance(clock, step, km, speed)
    time += step
  }
  return time
}

// a context that records what is written, where and in what font, the centre of each circle, the
// colours asked for and how often it is drawn on; a letter is half as wide as it is high, more than
// in the font of the game
function recorder() {
  const written = []
  const circles = []
  const colours = new Set()
  let align = "left"
  let font = ""
  const size = () => Number(font.match(/([\d.]+)px/)[1])
  const measured = (text) => 0.5 * size() * String(text).length
  const target = {
    measureText: (text) => ({ width: measured(text) }),
    createLinearGradient: () => ({ addColorStop() {} }),
    fillText: (text, x, y) => {
      const left = x - measured(text) * { left: 0, center: 0.5, right: 1 }[align]
      written.push({ text, left, right: left + measured(text), y, size: size(), font })
    },
  }
  const seen = { calls: 0 }
  target.arc = (x, y) => {
    seen.calls++
    circles.push([x, y])
  }
  const context = new Proxy(target, {
    get: (found, name) => (name in found ? found[name] : () => seen.calls++),
    set: (_, name, value) => {
      if (name === "textAlign") align = value
      if (name === "font") font = value
      if (name.endsWith("Style") && typeof value === "string") colours.add(value)
      return true
    },
  })
  return { context, written, circles, colours, seen }
}

const DRAWN = { television: "drawTelevision", helicopter: "drawHelicopter", map: "drawMap" }

// what the picture of one moment of a final says in one of the views, and whether chance was asked
// for anything; a small view is drawn without the ranking
// what is announced to a screen reader over a whole final, the clock ticking by `step`; the clock
// is paused from `pause[0]` seconds on for `pause[1]` seconds. [[fifth, seconds], ...]
function announcements(km, speed, step, pause = null) {
  let clock = { u: 0, roll: 0, seconds: 0, paused: false, done: false }
  let last = null
  let time = 0
  const said = []
  while (!clock.done && time < 1000) {
    const held = pause && time >= pause[0] && time < pause[0] + pause[1]
    clock = module.advance({ ...clock, paused: held }, step, km, speed)
    time += step
    const now = module.announced(clock, last)
    if (now) {
      last = now
      said.push([now.fifth, now.seconds])
    }
  }
  return said
}

async function drawn(
  view,
  game,
  n,
  chosen,
  km,
  u,
  roll,
  size = [343, 300],
  small = false,
  language = "fr",
) {
  const draw = (await beside(`${view}.mjs`))[DRAWN[view]]
  const { film, packAt, stateAt } = await beside("motion.mjs")
  const { TEXTS } = await beside("texts.mjs")
  const { drawBoard } = await beside("board.mjs")
  const { terrain } = game
  const state = stateAt(film(game.scenarios[n], chosen, km, n, terrain), u)
  const moment = {
    state,
    pack: packAt(game.scenarios[n], chosen, km, terrain, u),
    terrain,
    u,
    km,
    roll,
    seconds: 4.2,
    names: game.riders.map((rider) => rider.short),
    texts: TEXTS[language],
    small,
  }
  const { context, written, circles, colours, seen } = recorder()
  const random = Math.random
  Math.random = () => {
    throw new Error("the drawing asked for chance")
  }
  let behind
  try {
    behind = draw(context, size[0], size[1], moment)
    if (!small) drawBoard(context, size[0], size[1], moment, behind)
  } finally {
    Math.random = random
  }
  return {
    texts: written.map(({ text }) => text),
    written,
    circles,
    colours: [...colours],
    calls: seen.calls,
    behind,
    mine: state.find((rider) => rider.mine),
  }
}

// the sizes of a large and of a small view, on a phone then on a screen
const SIZES = [
  [[343, 375], false],
  [[166, 90], true],
  [[712, 464], false],
  [[238, 226], true],
]

// draws a final from end to end on every size; how many pictures were drawn
async function sweep(view, game, km, steps) {
  let pictures = 0
  for (const [size, small] of SIZES) {
    for (let n = 0; n < game.scenarios.length; n += 20) {
      for (const chosen of [0, 7, 40, game.riders.length - 1]) {
        for (let step = 0; step <= steps; step++) {
          await drawn(view, game, n, chosen, km, step / steps, step / steps, size, small)
          pictures++
        }
      }
    }
  }
  return pictures
}

// the keys of a language with what kind of text each holds
async function shape(language) {
  const { TEXTS } = await beside("texts.mjs")
  const of = (value) => {
    if (typeof value === "function") return `function/${value.length}`
    if (Array.isArray(value)) return value.map(of)
    if (typeof value === "string") return "text"
    return Object.fromEntries(Object.entries(value).map(([key, held]) => [key, of(held)]))
  }
  return of(TEXTS[language])
}

// what a language says of a stage of the list; the texts hold functions, which JSON cannot give
async function described(language, edition, stage) {
  const { TEXTS, described: said } = await beside("texts.mjs")
  return said(TEXTS[language], edition, stage)
}

async function lineOf(language, stage) {
  const { TEXTS, lineOf: said } = await beside("texts.mjs")
  return said(TEXTS[language], stage)
}

const own = { shape, described, lineOf, ends, along, farthest, pack, elapsed, announcements, drawn, sweep }

const answers = await Promise.all(
  JSON.parse(readFileSync(0, "utf-8")).map(([name, ...given]) => {
    const found = own[name] ?? name.split(".").reduce((value, key) => value[key], module)
    return typeof found === "function" ? found(...given) : found
  }),
)
process.stdout.write(JSON.stringify(answers))
