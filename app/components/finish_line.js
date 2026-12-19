// Draws one of three views of a finish. Observed, from cycling_ratings.finish_line.road: a group is
// the riders of one time, `at` its place on the road from 0 (the line) to 1. Model and simulated,
// from cycling_ratings.forecast_views: riders in the order of the list, never placed by time.
// Nothing is computed about the finish here.

const SVG = "http://www.w3.org/2000/svg"
const HEIGHT = 272
const ROAD_TOP = 20
const ROAD_HEIGHT = 222
const SPACING = 6
const RADIUS = 2.6
const MARGIN_LEFT = 44
const MARGIN_RIGHT = 14
const SWEEP_MS = 10000
const POINTING_REACH = 14
// the first riders of an order each have a lane and their name, the others share the rows below
const NAMED = 5
const LANE = 18
const ROW = 12
const ROW_STEP = 3
// room between a group and the name written beside it, and between two such names
const TAG_GAP = 10
const TAG_STEP = 14
const TAG_SLIDE = 10
// a name goes this much farther before it covers one more dot
const TAG_COVER = 100
const RANK_TICKS = [1, 10, 25, 50, 100, 150, 200]

const states = new WeakMap()

function element(name, attributes, parent) {
  const node = document.createElementNS(SVG, name)
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value)
  if (parent) parent.append(node)
  return node
}

// rows from the middle of the road outwards
function rowOffsets() {
  const count = Math.floor(ROAD_HEIGHT / SPACING)
  return Array.from({ length: count }, (_, turn) => {
    const step = Math.ceil(turn / 2) * (turn % 2 ? -1 : 1)
    return ROAD_TOP + ROAD_HEIGHT / 2 + step * SPACING
  })
}

// Each rider takes the first free row at the exact place of the group, then one column behind.
function place(groups, x) {
  const rows = rowOffsets()
  const taken = rows.map(() => Infinity)
  const dots = []
  for (const group of groups) {
    for (const rider of group.riders) {
      let cx = x(group.at)
      let row = -1
      while (row < 0) {
        row = taken.findIndex((left) => left - cx >= SPACING - 0.01)
        if (row < 0) cx -= SPACING
      }
      taken[row] = cx
      dots.push({ group, rider, cx, cy: rows[row] })
    }
  }
  return dots
}

function labels(svg, entries, y, width) {
  const used = []
  for (const { at, text } of entries) {
    const node = element("text", { x: at, y, "text-anchor": "middle" }, svg)
    node.textContent = text
    const half = node.getComputedTextLength() / 2
    const centre = Math.min(Math.max(at, half), width - half)
    node.setAttribute("x", centre)
    if (used.some(([from, to]) => centre - half < to + 6 && centre + half > from - 6)) node.remove()
    else used.push([centre - half, centre + half])
  }
}

// the ground of every view: the surface, the axis and, where riders cross it, the line
function ground(svg, width, crossed) {
  const line = width - MARGIN_RIGHT
  const bottom = ROAD_TOP + ROAD_HEIGHT
  svg.replaceChildren()
  svg.setAttribute("height", HEIGHT)
  svg.setAttribute("viewBox", `0 0 ${width} ${HEIGHT}`)
  element("rect", { class: "surface", x: 0, y: ROAD_TOP, width, height: ROAD_HEIGHT }, svg)
  element("line", { class: "axis", x1: 0, x2: line, y1: bottom + 6, y2: bottom + 6 }, svg)
  if (crossed) {
    const at = line + 5
    element("line", { class: "line", x1: at, x2: at, y1: ROAD_TOP, y2: bottom }, svg)
  }
  return { line, bottom, x: (at) => line - at * (line - MARGIN_LEFT) }
}

function mark(svg, { cx, cy, rider }, { radius, winner }) {
  const classes = ["dot", rider.band]
  if (rider.restored) classes.push("restored")
  if (winner) classes.push("winner")
  const side = RADIUS * 3.2
  const shape = winner
    ? element("rect", {
        x: cx - side / 2,
        y: cy - side / 2,
        width: side,
        height: side,
        transform: `rotate(45 ${cx} ${cy})`,
      })
    : element("circle", { cx, cy, r: radius })
  shape.setAttribute("class", classes.join(" "))
  shape.dataset.name = rider.name
  svg.append(shape)
  return shape
}

function drawObserved(svg, road, width) {
  const { bottom, line, x } = ground(svg, width, true)
  for (const group of road.groups) {
    const at = x(group.at)
    const tick = { class: "group-tick", x1: at, x2: at, y1: bottom + 1, y2: bottom + 11 }
    element("line", tick, svg).dataset.seconds = group.seconds
  }

  // where the scale of the road changes
  if (road.knots.length === 3) {
    const at = x(road.knots[1][1])
    for (const shift of [-3, 3]) {
      const slash = { x1: at + shift - 3, x2: at + shift + 3, y1: bottom + 11, y2: bottom + 1 }
      element("line", { class: "axis", ...slash }, svg)
    }
  }
  const ticks = road.ticks.map((tick) => ({ at: x(tick.at), text: tick.label }))
  labels(svg, ticks, HEIGHT - 8, width)
  const largest = [...road.groups].sort((a, b) => b.riders.length - a.riders.length)
  labels(svg, largest.map((group) => ({ at: x(group.at), text: group.label })), ROAD_TOP - 6, width)

  const dots = place(road.groups, x)
  for (const dot of dots) {
    dot.at = dot.group.at
    dot.node = mark(svg, dot, { radius: RADIUS, winner: dot.rider.place === 1 })
    Object.assign(dot.node.dataset, {
      seconds: dot.group.seconds,
      shift: (x(dot.group.at) - dot.cx).toFixed(1),
    })
  }
  // over its neighbours of the same time
  for (const dot of dots) if (dot.rider.place === 1) svg.append(dot.node)
  tags(svg, dots, width)
  return { dots, x, line }
}

// Each name is written at a spot free of other names, the one with the shortest leader and the
// fewest dots under it: beside its group, or anywhere along the road above or below it.
function tags(svg, dots, width) {
  const used = []
  const written = []
  const named = dots.filter((dot) => dot.rider.tag).sort((a, b) => a.cy - b.cy)
  const steps = Math.floor(ROAD_HEIGHT / TAG_STEP)
  for (const dot of named) {
    const text = element("text", { class: "name" }, svg)
    text.textContent = dot.rider.tag
    const long = text.getComputedTextLength()
    const column = dots.filter((other) => other.group === dot.group).map((other) => other.cx)
    const sides = [Math.min(...column) - TAG_GAP - long, Math.max(...column) + TAG_GAP]
    const along = Array.from(
      { length: Math.max(0, Math.floor((width - long) / TAG_SLIDE) + 1) },
      (_, step) => step * TAG_SLIDE,
    )
    const fitting = [...sides, ...along].filter((left) => left >= 0 && left + long <= width)
    if (!fitting.length) fitting.push(Math.max(0, Math.min(sides[1], width - long)))
    let best = null
    for (let turn = 0; turn <= 2 * steps; turn++) {
      const middle = dot.cy + Math.ceil(turn / 2) * (turn % 2 ? 1 : -1) * TAG_STEP
      if (middle < ROAD_TOP + TAG_STEP / 2 || middle > ROAD_TOP + ROAD_HEIGHT - TAG_STEP / 2) {
        continue
      }
      for (const left of fitting) {
        const taken = used.some(
          ([from, to, at]) =>
            left < to + 4 && left + long > from - 4 && Math.abs(middle - at) < TAG_STEP,
        )
        if (taken) continue
        const covered = dots.filter(
          (other) =>
            other.cx > left - RADIUS &&
            other.cx < left + long + RADIUS &&
            Math.abs(other.cy - middle) < TAG_STEP / 2,
        ).length
        const end = Math.min(Math.max(dot.cx, left), left + long)
        const cost = Math.hypot(end - dot.cx, middle - dot.cy) + TAG_COVER * covered
        if (!best || cost < best.cost) best = { left, middle, cost }
      }
    }
    const { left, middle } = best ?? { left: fitting[0], middle: dot.cy }
    used.push([left, left + long, middle])
    text.setAttribute("x", left)
    text.setAttribute("y", middle + 4)
    // from the end of the name that faces the dot, or from under or over a name that spans it
    const side = left + long < dot.cx ? -1 : left > dot.cx ? 1 : 0
    const ends = side
      ? { x1: side < 0 ? left + long + 2 : left - 2, y1: middle, x2: dot.cx + 3 * side, y2: dot.cy }
      : {
          x1: dot.cx,
          y1: middle + (dot.cy > middle ? 7 : -7),
          x2: dot.cx,
          y2: dot.cy + (dot.cy > middle ? -3 : 3),
        }
    dot.leader = element("line", { class: "leader", ...ends }, svg)
    // the dot stays over its leader
    svg.append(dot.node)
    dot.name = text
    written.push(text)
  }
  // no dot or leader of a later name crosses an earlier one
  svg.append(...written)
}

// The axis is the order of the list, on a square root scale that opens the front of the field.
function drawRanked(svg, view, width) {
  const simulated = view.view === "simulated"
  const { bottom, line, x } = ground(svg, width, simulated)
  const count = view.riders.length
  const along = (index) => Math.sqrt(index / Math.max(count - 1, 1))
  const ribbon = ROAD_TOP + NAMED * LANE + ROW
  const rows = Math.floor((bottom - ribbon) / ROW)

  const ticks = RANK_TICKS.filter((rank) => rank <= count).map((rank) => ({
    at: x(along(rank - 1)),
    text: rank === 1 ? (simulated ? "place 1" : "first") : String(rank),
  }))
  for (const { at } of ticks) {
    element("line", { class: "group-tick", x1: at, x2: at, y1: bottom + 1, y2: bottom + 11 }, svg)
  }
  labels(svg, ticks, HEIGHT - 8, width)

  const dots = view.riders.map((rider, index) => ({
    rider,
    index,
    at: along(index),
    cx: x(along(index)),
    cy:
      index < NAMED
        ? ROAD_TOP + LANE / 2 + 3 + index * LANE
        : ribbon + (((index - NAMED) * ROW_STEP) % rows) * ROW + ROW / 2,
  }))
  for (const dot of dots) {
    const radius = simulated ? RADIUS : 1.4 + 5 * Math.sqrt(dot.rider.p_top10)
    dot.node = mark(svg, dot, { radius, winner: simulated && dot.index === 0 })
  }
  for (const dot of dots.slice(0, NAMED)) {
    const { name, chance } = dot.rider
    const text = element("text", { class: "name", x: dot.cx - 9, y: dot.cy + 4 }, svg)
    text.setAttribute("text-anchor", "end")
    text.textContent = simulated ? name : `${name} · ${chance}`
    // squeezed rather than cut when a small field leaves a long name little room
    const room = dot.cx - 11
    if (text.getComputedTextLength() > room) {
      text.setAttribute("textLength", room)
      text.setAttribute("lengthAdjust", "spacingAndGlyphs")
    }
    dot.name = text
  }
  return { dots, x, line }
}

function draw(svg, data) {
  const width = svg.clientWidth
  const drawn = (data.view === "observed" ? drawObserved : drawRanked)(svg, data, width)
  const ends = { class: "cursor", y1: ROAD_TOP, y2: ROAD_TOP + ROAD_HEIGHT }
  return { ...drawn, cursor: element("line", ends, svg) }
}

// the road of a finish in one time is longer than its last rider
function clockText(at, knots, last) {
  let seconds = knots[knots.length - 1][0]
  for (let i = 1; i < knots.length; i++) {
    const [start, low] = knots[i - 1]
    const [end, high] = knots[i]
    if (at <= high) {
      seconds = start + ((end - start) * (at - low)) / (high - low)
      break
    }
  }
  // rounded down: no time is shown before the riders of that time are filled
  const whole = Math.floor(Math.min(seconds, last) + 1e-6)
  const minutes = Math.floor(whole / 60)
  const rest = String(whole % 60).padStart(2, "0")
  return `+${minutes}:${rest}`
}

function description(view, { group, rider, index }) {
  const forecast =
    rider.forecast === null
      ? "Not in the forecast field"
      : `Forecast rank ${rider.forecast}, ${rider.chance} to win`
  const lines = {
    observed: () => [
      `Place ${rider.place}, ${group.label.split(" ")[0]}`,
      forecast,
      rider.restored ? "Row put back" : null,
    ],
    model: () => [forecast, `${rider.top10} for the top 10`],
    simulated: () => [`Place ${index + 1} in this draw`, forecast],
  }
  return [rider.name, rider.team, ...lines[view]()].filter(Boolean).join("\n")
}

// what the clock says at `at`, and how a screen reader is told it
function reading(data, dots, at) {
  if (data.view === "observed") {
    const time = clockText(at, data.knots, data.groups.at(-1)?.seconds ?? 0)
    return [time, `${time} after the winner`]
  }
  const across = dots.filter((dot) => dot.at <= at + 1e-9).length
  return [`${across} of ${dots.length}`, `${across} of ${dots.length} riders across the line`]
}

function summary(data, dots) {
  const riders = dots.length
  if (data.view === "model") {
    return `Forecast: ${riders} riders, most likely winner ${dots[0]?.rider.name}`
  }
  if (data.view === "simulated") {
    return `One draw: ${riders} riders, first ${dots[0]?.rider.name}`
  }
  const winner = dots.find((dot) => dot.rider.place === 1)
  return (
    `Finish line: ${riders} riders in ${data.groups.length} groups` +
    (winner ? `, won by ${winner.rider.name}` : "")
  )
}

function isDark(root) {
  const probe = document.createElement("span")
  probe.style.color = "var(--st-background-color)"
  root.append(probe)
  const [red, green, blue] = getComputedStyle(probe).color.match(/\d+/g).map(Number)
  probe.remove()
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue < 100
}

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector(".finish-line")
  const svg = root.querySelector("svg")
  const button = root.querySelector(".play")
  const slider = root.querySelector(".clock")
  const output = root.querySelector(".time")
  const tip = root.querySelector(".tip")

  // the same finish keeps its clock when the page runs again
  const finish = JSON.stringify(data)
  let state = states.get(parentElement)
  if (state) state.stop()
  if (!state || state.finish !== finish) state = { finish, at: 1 }
  states.set(parentElement, state)
  root.dataset.mode = isDark(root) ? "dark" : "light"
  root.querySelector(".register").textContent = data.label
  // the forecast has no order of arrival to run through
  root.querySelector(".controls").hidden = data.view === "model"
  slider.setAttribute(
    "aria-label",
    data.view === "observed" ? "Time after the winner" : "Riders across the line",
  )
  for (const entry of root.querySelectorAll("[data-views]")) {
    entry.hidden = !entry.dataset.views.split(" ").includes(data.view)
  }

  let drawing = null
  let frame = null
  let pointed = null

  const show = () => {
    const x = drawing.x(state.at)
    drawing.cursor.setAttribute("x1", x)
    drawing.cursor.setAttribute("x2", x)
    drawing.cursor.style.display = state.at < 1 ? "" : "none"
    for (const dot of drawing.dots) {
      const coming = dot.at > state.at + 1e-9
      dot.node.classList.toggle("coming", coming)
      for (const node of [dot.name, dot.leader]) {
        if (node) node.style.visibility = coming ? "hidden" : ""
      }
    }
    slider.value = Math.round(state.at * 1000)
    const [shown, said] = reading(data, drawing.dots, state.at)
    output.textContent = shown
    slider.setAttribute("aria-valuetext", said)
  }

  const stop = () => {
    cancelAnimationFrame(frame)
    frame = null
    button.textContent = "Play"
  }

  const play = () => {
    if (state.at >= 1) state.at = 0
    button.textContent = "Pause"
    let before = null
    const step = (now) => {
      if (before !== null) state.at = Math.min(1, state.at + (now - before) / SWEEP_MS)
      before = now
      show()
      if (state.at < 1) frame = requestAnimationFrame(step)
      else stop()
    }
    frame = requestAnimationFrame(step)
  }

  const forget = () => {
    pointed?.node.classList.remove("pointed")
    pointed = null
    tip.hidden = true
  }

  const point = (event) => {
    const box = svg.getBoundingClientRect()
    const [px, py] = [event.clientX - box.left, event.clientY - box.top]
    let nearest = null
    let reach = POINTING_REACH
    for (const dot of drawing.dots) {
      const distance = Math.hypot(dot.cx - px, dot.cy - py)
      if (distance < reach) [nearest, reach] = [dot, distance]
    }
    forget()
    if (!nearest) return
    pointed = nearest
    nearest.node.classList.add("pointed")
    tip.textContent = description(data.view, nearest)
    tip.hidden = false
    const left = nearest.cx + 12
    const flipped = left + tip.offsetWidth > box.width
    tip.style.left = `${flipped ? Math.max(0, nearest.cx - 12 - tip.offsetWidth) : left}px`
    tip.style.top = `${Math.min(nearest.cy, HEIGHT - tip.offsetHeight)}px`
  }

  const redraw = () => {
    forget()
    drawing = draw(svg, data)
    svg.setAttribute("aria-label", summary(data, drawing.dots))
    show()
  }

  let width = 0
  const observer = new ResizeObserver(() => {
    if (svg.clientWidth && svg.clientWidth !== width) {
      width = svg.clientWidth
      redraw()
    }
  })
  observer.observe(svg)

  button.textContent = "Play"
  button.onclick = () => drawing && (frame === null ? play() : stop())
  slider.oninput = () => {
    if (!drawing) return
    stop()
    state.at = slider.value / 1000
    show()
  }
  svg.onpointermove = (event) => drawing && point(event)
  svg.onpointerdown = (event) => drawing && point(event)
  svg.onpointerleave = (event) => event.pointerType === "mouse" && forget()

  state.stop = () => {
    stop()
    observer.disconnect()
  }
  return state.stop
}
