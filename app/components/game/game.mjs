// The screens of the game and what leads from one to the next. The server gives the list of the
// stages, then one race each time a stage is asked for; everything else happens here.

import { drawBoard, gapOf } from "./board.mjs"
import { drawHelicopter } from "./helicopter.mjs"
import { drawMap } from "./map.mjs"
import { COLOURS, advance, announced, film, packAt, startClock, stateAt } from "./motion.mjs"
import { chances, comparison, dots, outcome, winnerGiven } from "./story.mjs"
import { extent, offered, reply } from "./story.mjs"
import { drawTelevision } from "./television.mjs"
import { TEXTS, described, lineOf } from "./texts.mjs"

const FAVOURITES = 8
const DISTANCES = [1, 5, 10]
const SPEEDS = ["normal", "fast", "ultra"]
const VIEWS = { television: drawTelevision, helicopter: drawHelicopter, map: drawMap }
// how long the server may stay silent, in milliseconds
const PATIENCE = 15000
const SVG = "http://www.w3.org/2000/svg"

// what is being played, by place in the page
const plays = new WeakMap()
// scenarios already started, by race and seed: coming back from another page does not replay one
const started = new Map()
// the races received, by race and seed: one is shown again without waiting
const received = new Map()
// the language being read, kept for the same reason; the page asks for one at the first opening only
let language = null

function element(tag, attributes = {}, ...children) {
  const node = tag === "svg" || tag === "path"
    ? document.createElementNS(SVG, tag)
    : document.createElement(tag)
  for (const [key, value] of Object.entries(attributes)) {
    if (key.startsWith("on")) node[key] = value
    else if (value === true) node.setAttribute(key, "")
    else if (value !== false && value !== null) node.setAttribute(key, value)
  }
  node.append(...children)
  return node
}

const title = (text) => element("h1", { tabindex: -1 }, text)

const button = (text, onclick, kind = "plain") =>
  element("button", { type: "button", class: kind, onclick }, text)

// landscapes drawn for the cards, not the profiles of the stages
const LANDSCAPES = {
  mountain: {
    far: "M0 150V104L52 70 96 92 168 30 214 74 262 48 330 96 400 66V150z",
    near: "M0 150V126L70 104 150 120 236 88 318 122 400 102V150z",
    road: "M28 150C120 138 250 146 262 130S150 116 172 104 262 98 240 89",
  },
  hilly: {
    far: "M0 150V96C60 60 120 62 180 88S300 50 400 84V150z",
    near: "M0 150V118C80 92 150 96 220 116S340 96 400 108V150z",
    road: "M20 150C110 142 170 118 230 126S310 118 330 104",
  },
  flat: {
    far: "M0 150V88C80 82 160 90 240 85S360 84 400 88V150z",
    near: "M0 150V104C120 98 260 106 400 100V150z",
    road: "M60 150C130 130 190 120 300 101",
  },
}

function landscape(terrain) {
  const layers = { sky: "M0 0H400V150H0z", ...LANDSCAPES[terrain] }
  return element(
    "svg",
    {
      viewBox: "0 0 400 150",
      preserveAspectRatio: "xMidYMax slice",
      "aria-hidden": "true",
      class: terrain,
    },
    ...Object.entries(layers).map(([layer, d]) => element("path", { d, class: layer })),
  )
}

function radios(name, legend, values, text, chosen, onchange) {
  const options = values.map((value) =>
    element(
      "label",
      {},
      element("input", {
        type: "radio",
        name,
        value,
        checked: value === chosen,
        onchange: () => onchange(value),
      }),
      element("span", {}, text(value)),
    ),
  )
  return element("fieldset", { class: "options" }, element("legend", {}, legend), ...options)
}

function footer(texts) {
  const part = (piece) =>
    typeof piece === "string"
      ? piece
      : element("a", { href: piece[1], target: "_blank", rel: "noopener" }, piece[0])
  return element(
    "footer",
    {},
    element("p", {}, texts.independent),
    ...texts.credits.map((line) => element("p", {}, ...line.map(part))),
  )
}

// a link in the page that leads to the explanation, and back to where it was asked from
const understand = ({ texts, show }) => button(texts.understand, () => show("about"), "link")

function home(play) {
  const { texts, listed, pick } = play
  const cards = play.showcase.map((id) => {
    const { terrain, riders } = listed.get(id).stage
    const stage = play.described(id)
    return element(
      "button",
      { type: "button", class: "card", onclick: () => pick(id) },
      landscape(terrain),
      element("strong", {}, stage.name),
      element("span", {}, texts.card(stage, texts.number(riders))),
    )
  })
  return [
    title(texts.title),
    element("p", { class: "lead" }, texts.promise(texts.number(play.draws))),
    element("p", { class: "claim" }, texts.claim),
    understand(play),
    element("div", { class: "cards" }, ...cards),
    element(
      "div",
      { class: "all" },
      button(texts.every, () => play.show("stages"), "primary"),
      button(texts.random, play.pickAny),
    ),
    element("p", { class: "which" }, texts.offered(...extent(play.editions))),
    footer(texts),
  ]
}

// one grand tour of one year: its stages in a ribbon, then a line for each that can be played
function stages(play) {
  const { texts, editions, tour, season } = play
  const { stages: all } = editions.find((one) => one.tour === tour && one.season === season)
  const playable = all.filter((stage) => stage.id)
  const picker = (name, values, text) =>
    radios(name, texts[name], values, text, play[name], (value) => {
      play[name] = value
      play.draw()
      // the button pressed was drawn again: the focus goes back to it
      play.root.querySelector(`input[name="${name}"]:checked`).focus({ preventScroll: true })
    })
  const distinct = (name) => [...new Set(editions.map((one) => one[name]))]
  const lines = playable.map((stage) =>
    element(
      "li",
      {},
      element(
        "button",
        { type: "button", onclick: () => play.pick(stage.id) },
        landscape(stage.terrain),
        element(
          "span",
          {},
          element("strong", {}, play.described(stage.id).name),
          element("small", {}, lineOf(texts, stage)),
        ),
        element("b", {}, element("span", { class: "unseen" }, `, ${texts.stage} `), stage.stage),
      ),
    ),
  )
  return [
    title(texts.pickStage),
    element(
      "div",
      { class: "pickers" },
      picker("tour", Object.keys(texts.tours), (value) => texts.tours[value]),
      picker("season", distinct("season"), String),
    ),
    element(
      "div",
      { class: "ribbon", "aria-hidden": "true" },
      ...all.map(({ terrain }) => element("i", { class: `${terrain ?? "none"}-bar` })),
    ),
    element(
      "p",
      { class: "key", "aria-hidden": "true" },
      ...["flat", "hilly", "mountain"].map((terrain) =>
        element("span", {}, element("i", { class: `${terrain}-bar` }), texts.terrains[terrain]),
      ),
    ),
    element("p", { class: "which" }, texts.absent(all.length - playable.length)),
    element("ul", { class: "stages" }, ...lines),
    element(
      "div",
      { class: "actions" },
      button(texts.random, play.pickAny),
      button(texts.home, () => play.show("home"), "link"),
    ),
  ]
}

function choice(play) {
  const { game, texts, stage } = play
  const chance = (rider) => texts.chance(chances(rider.p_win))

  const others = element(
    "select",
    { id: "another" },
    element("option", { value: "" }, texts.nobody),
    ...game.riders.slice(FAVOURITES).map((rider, index) => {
      const value = FAVOURITES + index
      const text = texts.option(rider.short, chance(rider))
      return element("option", { value, selected: value === play.chosen }, text)
    }),
  )
  const favourites = game.riders.slice(0, FAVOURITES).map((rider, index) => {
    const input = element("input", {
      type: "radio",
      name: "rider",
      value: index,
      checked: index === play.chosen,
      onchange: () => {
        play.chosen = index
        others.value = ""
      },
    })
    return element(
      "label",
      { class: "rider", style: `--colour: ${COLOURS[index]}` },
      input,
      element("strong", {}, rider.short),
      element("small", {}, rider.team),
      element("span", {}, chance(rider)),
    )
  })
  others.onchange = () => {
    // back on the empty line, the rider is the first favourite again
    play.chosen = others.value === "" ? 0 : Number(others.value)
    favourites.forEach((label, index) => {
      label.querySelector("input").checked = index === play.chosen
    })
  }

  return [
    title(stage.question),
    element("p", { class: "which" }, texts.card(stage, texts.number(game.riders.length))),
    element("p", { class: "lead" }, texts.chancesGiven),
    element(
      "fieldset",
      { class: "riders" },
      element("legend", {}, texts.favourites),
      ...favourites,
    ),
    element(
      "p",
      { class: "another" },
      element("label", { for: "another" }, texts.another),
      others,
    ),
    element(
      "div",
      { class: "settings" },
      radios("km", texts.distance, DISTANCES, texts.kilometres, play.km, (km) => {
        play.km = km
      }),
      radios("speed", texts.speed, SPEEDS, (speed) => texts.speeds[speed], play.speed, (speed) => {
        play.speed = speed
      }),
    ),
    element(
      "div",
      { class: "actions" },
      ...(reduced()
        ? [
            button(texts.seeFinish, () => play.launch(true), "primary"),
            button(texts.launch, () => play.launch(false)),
          ]
        : [button(texts.launch, () => play.launch(false), "primary")]),
    ),
  ]
}

// the system asks for less movement: the arrival is offered first
const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches

// the context of a canvas as large as its box, or null when it has none
function fitted(canvas) {
  const ratio = Math.min(window.devicePixelRatio || 1, 2)
  const width = canvas.clientWidth
  const height = canvas.clientHeight
  if (!width || !height) return null
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio)
    canvas.height = Math.round(height * ratio)
  }
  const context = canvas.getContext("2d")
  context.setTransform(ratio, 0, 0, ratio, 0, 0)
  return { context, width, height }
}

// The same moment in the three views. During the final the large one is drawn at every frame and
// each small one every third frame, in turn; without a turn, all of them are.
function paint(play, turn = null) {
  const { u, roll, seconds } = play.clock
  const { game, chosen, km, names, texts } = play
  const { terrain } = game
  const state = stateAt(play.film, u)
  const pack = packAt(game.scenarios[play.scenario], chosen, km, terrain, u)
  const moment = { state, pack, terrain, u, km, roll, seconds, names, texts }
  play.slots.forEach((canvas, slot) => {
    if (slot && turn !== null && turn % 3 !== slot) return
    const box = fitted(canvas)
    if (!box) return
    const { context, width, height } = box
    const shown = { ...moment, small: slot > 0 }
    const behind = VIEWS[play.views[slot]](context, width, height, shown)
    if (!slot) drawBoard(context, width, height, shown, behind)
  })
}

// what a screen reader is told of the rider chosen when a fifth of the final has been ridden: the
// distance left as it is then, to the kilometre, or to a hundred metres in the last one
function announce(play) {
  const { texts, km, names, clock } = play
  const mine = stateAt(play.film, clock.u).find((rider) => rider.mine)
  const away = km * (1 - clock.u)
  const left = texts.tv.mark(away >= 1 ? Math.round(away) : Math.round(away * 10) / 10)
  play.status.textContent = texts.heard(left, names[mine.rider], mine.rank, gapOf(texts, mine))
}

// the clock of the final: one frame after another until the line is crossed, then the result
function run(play) {
  let before = null
  let turn = 0
  const frame = (now) => {
    if (play.loop !== frame || play.screen !== "final" || !play.root?.isConnected) return
    const passed = before === null ? 0 : (now - before) / 1000
    play.clock = advance(play.clock, passed, play.km, play.speed)
    before = now
    if (play.clock.done) {
      play.show("result")
      return
    }
    const heard = announced(play.clock, play.last)
    if (heard) {
      play.last = heard
      announce(play)
    }
    paint(play, turn++)
    requestAnimationFrame(frame)
  }
  play.loop = frame
  requestAnimationFrame(frame)
}

function final(play) {
  const { game, texts, stage } = play
  // three places that do not move: what each shows is in play.views
  const large = element("canvas", {
    class: "view",
    role: "img",
    "aria-describedby": "final-note",
  })
  const small = [1, 2].map((slot) => {
    const canvas = element("canvas", { "aria-hidden": "true" })
    const name = element("span")
    const given = { type: "button", class: "small", onclick: () => swap(slot) }
    return { canvas, name, node: element("button", given, canvas, name) }
  })
  const label = () => {
    const [first, ...others] = play.views.map((view) => texts.views[view])
    large.setAttribute("aria-label", texts.view(first))
    small.forEach(({ name, node }, i) => {
      name.textContent = others[i]
      node.setAttribute("aria-label", texts.enlarge(others[i]))
    })
  }
  // drawn at once, so that it also shows while the final is paused
  const swap = (slot) => {
    const { views } = play
    ;[views[0], views[slot]] = [views[slot], views[0]]
    label()
    paint(play)
  }
  label()
  play.slots = [large, ...small.map(({ canvas }) => canvas)]
  const observer = new ResizeObserver(() => paint(play))
  for (const canvas of play.slots) observer.observe(canvas)

  const pause = button(play.clock.paused ? texts.resume : texts.pause, () => {
    play.clock = { ...play.clock, paused: !play.clock.paused }
    pause.textContent = play.clock.paused ? texts.resume : texts.pause
  })
  const skip = button(texts.skip, () => {
    play.clock = { ...play.clock, u: 1, paused: false }
    pause.textContent = texts.pause
  })
  const said = (speed) => texts.speeds[speed]
  const speeds = radios("speed", texts.speed, SPEEDS, said, play.speed, (speed) => {
    play.speed = speed
  })
  return [
    title(texts.watching(game.riders[play.chosen].short, play.km)),
    element(
      "div",
      { class: "views" },
      large,
      element("div", { class: "aside" }, ...small.map(({ node }) => node)),
    ),
    element("div", { class: "controls" }, pause, skip, speeds),
    element("p", { class: "note", id: "final-note" }, texts.note(stage)),
  ]
}

function hundred(texts, counts) {
  const marks = counts.flatMap((count, kind) =>
    Array.from({ length: count }, () => element("i", { class: `dot kind${kind}` })),
  )
  const legend = counts.map((count, kind) =>
    element(
      "li",
      {},
      element("i", { class: `dot kind${kind}` }),
      texts.share(texts.shares[kind], count),
    ),
  )
  return [
    element("div", { class: "dots", "aria-hidden": "true" }, ...marks),
    element("ul", { class: "legend", "aria-label": texts.hundred }, ...legend),
  ]
}

function finish(texts, kind, heading, rows, ...notes) {
  // the rider chosen is yellow; a screen reader is told so too
  const yours = element("span", { class: "unseen" }, ` (${texts.yours})`)
  const cells = (row) => [
    row.place ?? "",
    row.mine ? [row.short, yours.cloneNode(true)] : row.short,
    texts.tableGap(row),
  ]
  return element(
    "div",
    { class: `finish ${kind}` },
    element("h2", {}, heading),
    element(
      "table",
      { "aria-label": heading },
      element(
        "thead",
        {},
        element("tr", {}, ...texts.columns.map((text) => element("th", { scope: "col" }, text))),
      ),
      element(
        "tbody",
        {},
        ...rows.map((row) =>
          element(
            "tr",
            { class: row.mine ? "mine" : null },
            ...cells(row).map((cell) => element("td", {}, ...[cell].flat())),
          ),
        ),
      ),
    ),
    ...notes,
  )
}

function result(play) {
  const { game, texts, stage, chosen, scenario, launch, show } = play
  const drawn = game.scenarios[scenario]
  const rider = game.riders[chosen]
  const { place, winner, surprise, often } = outcome(game, drawn, chosen)
  const compared = comparison(game, drawn, chosen)
  const real = winnerGiven(game)
  const { restored } = game.real
  const under = [
    ...(real ? [texts.given(real.short, real.count)] : []),
    ...(restored ? [texts.restored(restored)] : []),
  ].map((said) => element("p", { class: "given" }, said))
  return [
    title(texts.outcome(rider.short, place)),
    ...(surprise ? [element("p", { class: "surprise" }, texts.surprise(winner, often))] : []),
    element("p", { class: "lead" }, texts.wouldWin(rider.short, chances(rider.p_win))),
    ...hundred(texts, dots(rider, game.draws)),
    element(
      "div",
      { class: "finishes" },
      finish(texts, "simulated", texts.scenario, compared.scenario),
      finish(texts, "real", texts.real(stage), compared.real, ...under),
    ),
    ...(stage.tuned ? [element("p", { class: "tuned" }, texts.tuned)] : []),
    element("p", { class: "note" }, texts.provenance(stage)),
    element("p", { class: "replay" }, texts.replay(stage.name, game.seed, scenario + 1)),
    element(
      "div",
      { class: "actions" },
      button(texts.again, () => launch(play.skip), "primary"),
      button(texts.change, () => show("choice")),
      button(texts.anotherStage, () => show("stages")),
      button(texts.home, () => show("home")),
      understand(play),
    ),
    footer(texts),
  ]
}

function about(play) {
  const { texts, show, from } = play
  const pages = texts.pages.flatMap(([name, address], index) => [
    index ? ", " : "",
    element("a", { href: address, target: "_blank", rel: "noopener", lang: "en" }, name),
  ])
  return [
    title(texts.understand),
    ...texts.about.flatMap(([question, said]) => [
      element("h2", {}, question),
      element("p", {}, said),
    ]),
    element("p", { class: "further" }, `${texts.further} `, ...pages, "."),
    element("div", { class: "actions" }, button(texts.back, () => show(from), "primary")),
  ]
}

const SCREENS = { home, stages, choice, final, result, about }

// A typeface named in the style sheet of the component is not taken: it lives in a shadow tree. It
// is given to the document instead, once. Without it the texts keep the font of the system; when it
// arrives during the final, the next picture takes it, since one is drawn at every frame.
let fonts = null
const loadFonts = () =>
  Promise.allSettled(
    Object.entries(FONTS).map(async ([weight, address]) => {
      const face = new FontFace("Barlow Condensed", `url(${address})`, { weight })
      document.fonts.add(await face.load())
    }),
  )

const keyOf = (id, seed) => `${id} ${seed}`

function start({ draws, editions, showcase }) {
  const listed = new Map(offered(editions).map((one) => [one.stage.id, one]))
  // the list opens on the grand tour of the home screen, then on the one of the last race opened
  const { tour, season } = listed.get(showcase[0]).edition
  const play = {
    draws,
    editions,
    showcase,
    listed,
    tour,
    season,
    texts: TEXTS[language],
    seed: null,
    // the stage awaited, the number of the last request, and what is said of it on the page
    wanted: null,
    turn: 0,
    notice: null,
    timer: null,
    // what sends a request to the server
    ask: null,
    // the race picked, its texts, the names of its riders and the rider chosen among them
    game: null,
    stage: null,
    names: [],
    chosen: 0,
    screen: "home",
    km: 5,
    speed: "normal",
    scenario: null,
    skip: false,
    clock: startClock(),
    // the last thing a screen reader was told during the final, and the place where it is told
    last: null,
    status: null,
    seen: null,
    from: "home",
    film: null,
    // the view in the large place, then in the two small ones; kept from one scenario to the next
    views: ["television", "helicopter", "map"],
    slots: [],
    loop: null,
    root: null,
  }

  play.described = (id) => {
    const { edition, stage } = listed.get(id)
    return described(play.texts, edition, stage)
  }

  // said to a screen reader and written on the page
  play.tell = (notice) => {
    play.notice = notice
    const said = notice ? play.texts[notice] : ""
    play.status.textContent = said
    play.seen.textContent = said
    play.seen.hidden = !notice
  }

  // nothing is awaited any more
  play.settle = (notice = null) => {
    clearTimeout(play.timer)
    play.wanted = null
    play.tell(notice)
  }

  play.draw = () => {
    const { texts } = play
    const other = play.root.querySelector(".language")
    play.root.lang = texts.language
    play.tell(play.notice)
    other.textContent = texts.other.name
    other.lang = texts.other.language
    // a phone has no height to spare during the final
    other.hidden = play.screen === "final"
    for (const section of play.root.querySelectorAll("[data-screen]")) {
      const shown = section.dataset.screen === play.screen
      section.hidden = !shown
      section.replaceChildren(...(shown ? SCREENS[play.screen](play) : []))
    }
    if (play.screen === "final") run(play)
  }

  // the screen is drawn again where it is: neither the page nor the focus moves
  play.speak = (asked) => {
    language = asked
    play.texts = TEXTS[language]
    if (play.game) play.stage = play.described(play.game.finish_id)
    play.draw()
  }

  play.show = (screen) => {
    // the explanation is read from the home screen or the result, and gives them back
    if (screen === "about") play.from = play.screen
    // leaving a screen gives up the stage asked for there
    play.settle()
    play.screen = screen
    play.draw()
    const heading = play.root.querySelector("h1")
    heading.focus({ preventScroll: true })
    heading.scrollIntoView({ block: "start" })
  }

  play.pick = (id) => {
    play.turn += 1
    const game = received.get(keyOf(id, play.seed))
    if (game) {
      play.open(game)
    } else {
      play.settle("loading")
      play.wanted = id
      play.timer = setTimeout(() => play.settle("silent"), PATIENCE)
    }
    // also when the race is here already: the server writes the stage in the address
    play.ask("asked", { stage: id, turn: play.turn })
  }

  play.pickAny = () => {
    const ids = [...listed.keys()]
    play.pick(ids[Math.floor(Math.random() * ids.length)])
  }

  play.open = (game) => {
    // a rider is a place in the list of one race: another race starts from its first favourite
    if (game !== play.game) play.chosen = 0
    play.game = game
    play.stage = play.described(game.finish_id)
    const { edition } = listed.get(game.finish_id)
    play.tour = edition.tour
    play.season = edition.season
    play.names = game.riders.map((rider) => rider.short)
    play.show("choice")
  }

  play.receive = (sent) => {
    play.seed = sent.seed
    const { game } = sent
    const key = game && keyOf(game.finish_id, game.seed)
    if (game && !received.has(key)) received.set(key, game)
    const todo = reply(play.wanted, play.turn, sent)
    if (todo === "open") play.open(received.get(key))
    if (todo === "unavailable") play.settle(todo)
  }

  // `skip`: go straight to the arrival, where the final would have led
  play.launch = (skip = false) => {
    const { game } = play
    const key = keyOf(game.finish_id, game.seed)
    const before = started.get(key) ?? 0
    started.set(key, before + 1)
    play.scenario = before % game.scenarios.length
    play.skip = skip
    play.clock = startClock()
    play.last = null
    const salt = game.seed * 1000 + play.scenario
    play.film = film(game.scenarios[play.scenario], play.chosen, play.km, salt, game.terrain)
    play.show(skip ? "result" : "final")
  }
  return play
}

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".game")
  language ??= data.language
  let play = plays.get(parentElement)
  if (!play) {
    play = start(data)
    plays.set(parentElement, play)
    // the stage named in the address is awaited like one that was picked, so it opens once
    play.wanted = data.game?.finish_id ?? null
  }
  play.ask = setTriggerValue
  if (play.root !== root) {
    play.root = root
    play.status = root.querySelector("[role=status]")
    play.seen = root.querySelector(".notice")
    root.querySelector(".language").onclick = () => play.speak(play.texts.other.language)
    play.draw()
    fonts ??= loadFonts()
  }
  play.receive(data)
}
