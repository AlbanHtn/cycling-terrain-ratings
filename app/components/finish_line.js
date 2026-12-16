// Draws what cycling_ratings.finish_line.road gives: a group is the riders of one time, `at` its
// place on the road from 0 (the line) to 1. Nothing is computed about the finish here.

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

function draw(svg, road) {
  const width = svg.clientWidth
  const line = width - MARGIN_RIGHT
  const x = (at) => line - at * (line - MARGIN_LEFT)
  const bottom = ROAD_TOP + ROAD_HEIGHT
  svg.replaceChildren()
  svg.setAttribute("height", HEIGHT)
  svg.setAttribute("viewBox", `0 0 ${width} ${HEIGHT}`)

  element("rect", { class: "surface", x: 0, y: ROAD_TOP, width, height: ROAD_HEIGHT }, svg)
  element("line", { class: "axis", x1: 0, x2: line, y1: bottom + 6, y2: bottom + 6 }, svg)
  element("line", { class: "line", x1: line + 5, x2: line + 5, y1: ROAD_TOP, y2: bottom }, svg)
  for (const group of road.groups) {
    const at = x(group.at)
    const tick = { class: "group-tick", x1: at, x2: at, y1: bottom + 1, y2: bottom + 11 }
    element("line", tick, svg).dataset.seconds = group.seconds
  }

  // where the scale of the road changes
  if (road.knots.length === 3) {
    const at = x(road.knots[1][1])
    for (const shift of [-3, 3]) {
      const mark = { x1: at + shift - 3, x2: at + shift + 3, y1: bottom + 11, y2: bottom + 1 }
      element("line", { class: "axis", ...mark }, svg)
    }
  }
  const ticks = road.ticks.map((tick) => ({ at: x(tick.at), text: tick.label }))
  labels(svg, ticks, HEIGHT - 8, width)
  const largest = [...road.groups].sort((a, b) => b.riders.length - a.riders.length)
  labels(svg, largest.map((group) => ({ at: x(group.at), text: group.label })), ROAD_TOP - 6, width)

  const dots = place(road.groups, x)
  for (const dot of dots) {
    const { rider } = dot
    const classes = ["dot", rider.band]
    if (rider.restored) classes.push("restored")
    if (rider.place === 1) classes.push("winner")
    const side = RADIUS * 3.2
    const shape =
      rider.place === 1
        ? element("rect", {
            x: dot.cx - side / 2,
            y: dot.cy - side / 2,
            width: side,
            height: side,
            transform: `rotate(45 ${dot.cx} ${dot.cy})`,
          })
        : element("circle", { cx: dot.cx, cy: dot.cy, r: RADIUS })
    shape.setAttribute("class", classes.join(" "))
    Object.assign(shape.dataset, {
      seconds: dot.group.seconds,
      name: rider.name,
      shift: (x(dot.group.at) - dot.cx).toFixed(1),
    })
    svg.append(shape)
    dot.node = shape
  }
  // over its neighbours of the same time
  for (const dot of dots) if (dot.rider.place === 1) svg.append(dot.node)
  const cursor = element("line", { class: "cursor", y1: ROAD_TOP, y2: bottom }, svg)
  return { dots, cursor, x }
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

function description({ group, rider }) {
  const forecast =
    rider.forecast === null
      ? "Not in the forecast field"
      : `Forecast rank ${rider.forecast}, ${rider.chance} to win`
  return [
    rider.name,
    rider.team,
    `Place ${rider.place}, ${group.label.split(" ")[0]}`,
    forecast,
    rider.restored ? "Row put back" : null,
  ]
    .filter(Boolean)
    .join("\n")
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

  let drawing = null
  let frame = null
  let pointed = null

  const show = () => {
    const x = drawing.x(state.at)
    drawing.cursor.setAttribute("x1", x)
    drawing.cursor.setAttribute("x2", x)
    drawing.cursor.style.display = state.at < 1 ? "" : "none"
    for (const dot of drawing.dots) {
      dot.node.classList.toggle("coming", dot.group.at > state.at + 1e-9)
    }
    slider.value = Math.round(state.at * 1000)
    output.textContent = clockText(state.at, data.knots, data.groups.at(-1)?.seconds ?? 0)
    slider.setAttribute("aria-valuetext", `${output.textContent} after the winner`)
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
    tip.textContent = description(nearest)
    tip.hidden = false
    const left = nearest.cx + 12
    const flipped = left + tip.offsetWidth > box.width
    tip.style.left = `${flipped ? Math.max(0, nearest.cx - 12 - tip.offsetWidth) : left}px`
    tip.style.top = `${Math.min(nearest.cy, HEIGHT - tip.offsetHeight)}px`
  }

  const redraw = () => {
    forget()
    drawing = draw(svg, data)
    const riders = drawing.dots.length
    const winner = drawing.dots.find((dot) => dot.rider.place === 1)
    svg.setAttribute(
      "aria-label",
      `Finish line: ${riders} riders in ${data.groups.length} groups` +
        (winner ? `, won by ${winner.rider.name}` : ""),
    )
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
