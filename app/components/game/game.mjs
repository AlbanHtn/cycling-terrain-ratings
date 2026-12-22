// The screens of the game and what leads from one to the next. Everything happens here: the
// server gives the race once and is never called back.

import { COLOURS } from "./motion.mjs"
import { chances } from "./story.mjs"
import { TEXTS } from "./texts.mjs"

const FAVOURITES = 8
const DISTANCES = [1, 5, 10]
const SPEEDS = ["normal", "fast", "ultra"]
const SVG = "http://www.w3.org/2000/svg"

const games = new WeakMap()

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

// a mountain drawn for the card, not the profile of the stage
function landscape() {
  const path = (d, className) => element("path", { d, class: className })
  return element(
    "svg",
    { viewBox: "0 0 400 150", preserveAspectRatio: "xMidYMax slice", "aria-hidden": "true" },
    path("M0 0H400V150H0z", "sky"),
    path("M0 150V104L52 70 96 92 168 30 214 74 262 48 330 96 400 66V150z", "far"),
    path("M0 150V126L70 104 150 120 236 88 318 122 400 102V150z", "near"),
    path("M28 150C120 138 250 146 262 130S150 116 172 104 262 98 240 89", "road"),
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

function home({ game, texts, stage, show }) {
  const card = element(
    "button",
    { type: "button", class: "card", onclick: () => show("choice") },
    landscape(),
    element("strong", {}, stage.name),
    element("span", {}, texts.card(stage, texts.number(game.riders.length))),
  )
  return [
    title(texts.title),
    element("p", { class: "lead" }, texts.promise(texts.number(game.draws))),
    card,
    footer(texts),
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
  ]
}

const SCREENS = { home, choice }

function start(game) {
  const texts = TEXTS.fr
  const play = {
    game,
    texts,
    stage: texts.stages[game.finish_id],
    screen: "home",
    chosen: 0,
    km: 5,
    speed: "normal",
    root: null,
  }

  play.draw = () => {
    for (const section of play.root.querySelectorAll("[data-screen]")) {
      const shown = section.dataset.screen === play.screen
      section.hidden = !shown
      section.replaceChildren(...(shown ? SCREENS[play.screen](play) : []))
    }
  }

  play.show = (screen) => {
    play.screen = screen
    play.draw()
    const heading = play.root.querySelector("h1")
    heading.focus({ preventScroll: true })
    heading.scrollIntoView({ block: "start" })
  }
  return play
}

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector(".game")
  // the page may run again with another seed: the game being played keeps the data it began with
  const play = games.get(parentElement) ?? start(data)
  games.set(parentElement, play)
  if (play.root === root) return
  play.root = root
  play.draw()
}
