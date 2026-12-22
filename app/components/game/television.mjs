// The final drawn as television would show it: a camera beside the front of the race, riders in
// profile on a road that climbs, the finish arch coming up. The same moment always gives the same
// picture: nothing here is left to chance, and nothing here moves a rider.
//
// moment = { state, u, km, roll, seconds, names, texts }
//   state    riders as `stateAt` gives them; `offset` is in bicycle lengths behind the first
//   u        share of the final ridden; roll: share of the crossing of the line, once u is 1
//   seconds  time watched, for the legs and the crowd
//   names    short name of each rider, by rider number; texts: one language of texts.mjs

import { COLOURS, ROLL_SECONDS, finalSeconds, noise } from "./motion.mjs"

const MINE = "#f2b705"
const INK = "#14212b"
// the riders are real people and the data say nothing of their looks: one tone for all of them
const SKIN = "#d3a27c"
const FACES = ["#e8bd9b", "#c68b62", "#8d5a3b"]
const CASUAL = ["#8e9aaf", "#cdb4db", "#ffc8a2", "#bde0a8", "#f3d98b", "#7aa5c9", "#d98b8b"]
const FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
// the scenery runs this share of the width per second of the final at normal speed
const PACE = 0.1
// turns of the cranks per second
const CADENCE = 1.4
const FIRST_LISTED = 5
// bicycle lengths behind the first up to which the camera follows the rider chosen
const REACH = 8

// from the farthest to the nearest; `speed` is the share of the road's scroll they follow
const RIDGES = [
  { speed: 0.04, base: 0.62, tall: 0.34, size: 7, colour: "#a9bfd3", seed: 1 },
  { speed: 0.12, base: 0.68, tall: 0.25, size: 10, colour: "#7f9fb0", seed: 4 },
  { speed: 0.3, base: 0.75, tall: 0.15, size: 14, colour: "#5c8467", seed: 8 },
]

const between = (x, low, high) => Math.min(high, Math.max(low, x))

function frameOf(width, height) {
  return {
    width,
    height,
    slope: (0.13 * height) / width,
    base: 0.74 * height,
    thick: 0.11 * height,
  }
}

// height of the top edge of the road at a given x
const ground = (frame, x) => frame.base - frame.slope * x

function roundBox(context, x, y, width, height, radius) {
  context.beginPath()
  if (context.roundRect) context.roundRect(x, y, width, height, radius)
  else context.rect(x, y, width, height)
}

function sky(context, { width, height }, scroll) {
  const gradient = context.createLinearGradient(0, 0, 0, height * 0.7)
  gradient.addColorStop(0, "#6aa9de")
  gradient.addColorStop(1, "#d6ebf7")
  context.fillStyle = gradient
  context.fillRect(0, 0, width, height)
  context.fillStyle = "rgba(255, 255, 255, 0.85)"
  const span = width * 1.6
  for (let k = 0; k < 4; k++) {
    const x = ((((noise(41, k) * span - scroll * 0.02) % span) + span) % span) - 0.3 * width
    const size = width * (0.07 + 0.06 * noise(43, k))
    context.beginPath()
    context.ellipse(x, height * (0.07 + 0.2 * noise(42, k)), size, size * 0.24, 0, 0, 2 * Math.PI)
    context.fill()
  }
}

function ridge(context, { width, height }, scroll, layer) {
  context.fillStyle = layer.colour
  context.beginPath()
  context.moveTo(0, height)
  for (let x = 0; x <= width + 6; x += 6) {
    const t = ((x + scroll * layer.speed) / width) * layer.size + layer.seed
    const crest =
      0.6 * Math.abs(Math.sin(t)) + 0.3 * Math.abs(Math.sin(2.7 * t + 1)) + 0.1 * Math.sin(7 * t)
    context.lineTo(x, height * (layer.base - layer.tall * crest))
  }
  context.lineTo(width + 6, height)
  context.closePath()
  context.fill()
}

// the numbers of the places along the road, one per `pitch` of the world, that are in view
function along(frame, scroll, pitch) {
  const first = Math.floor((scroll - 40) / pitch)
  const last = Math.ceil((scroll + frame.width + 40) / pitch)
  return Array.from({ length: last - first + 1 }, (_, i) => first + i)
}

function pines(context, frame, scroll, arch) {
  const pitch = 38
  for (const k of along(frame, scroll, pitch)) {
    const world = k * pitch + 14 * noise(11, k)
    const toGo = arch - world
    if (toGo < 0.3 * frame.width || noise(12, k) > 0.55) continue
    const x = world - scroll
    const tall = frame.height * (0.1 + 0.11 * noise(13, k))
    const foot = ground(frame, x) - 0.01 * frame.height
    const wide = tall * 0.38
    context.fillStyle = "#1f4d36"
    for (let tier = 0; tier < 3; tier++) {
      const top = foot - tall + tier * tall * 0.26
      const bottom = foot - tall * (0.5 - tier * 0.25)
      context.beginPath()
      context.moveTo(x, top)
      context.lineTo(x + wide * (0.55 + 0.25 * tier), bottom)
      context.lineTo(x - wide * (0.55 + 0.25 * tier), bottom)
      context.closePath()
      context.fill()
    }
  }
}

function crowd(context, frame, scroll, arch, seconds) {
  const pitch = 7
  const reach = 2.2 * frame.width
  const size = between(frame.height * 0.075, 16, 34)
  for (const k of along(frame, scroll, pitch)) {
    const world = k * pitch + 3 * noise(21, k)
    const toGo = arch - world
    if (toGo < -0.4 * frame.width || toGo > reach) continue
    const density = toGo < 0 ? 0.35 : 0.1 + 0.75 * (1 - toGo / reach) ** 2
    if (noise(22, k) > density) continue
    const x = world - scroll
    const tall = size * (0.8 + 0.4 * noise(23, k))
    const foot = ground(frame, x) - 0.004 * frame.height
    context.fillStyle = CASUAL[Math.floor(noise(24, k) * CASUAL.length)]
    context.fillRect(x - tall * 0.2, foot - tall * 0.66, tall * 0.4, tall * 0.66)
    context.fillStyle = FACES[Math.floor(noise(26, k) * FACES.length)]
    context.beginPath()
    context.arc(x, foot - tall * 0.8, tall * 0.15, 0, 2 * Math.PI)
    context.fill()
    if (noise(25, k) < 0.4) {
      // an arm raised, waving
      const wave = Math.sin(seconds * 6 + k) * 0.45
      context.strokeStyle = context.fillStyle
      context.lineWidth = Math.max(1.5, tall * 0.07)
      context.beginPath()
      context.moveTo(x + tall * 0.18, foot - tall * 0.6)
      context.lineTo(x + tall * (0.3 + 0.18 * wave), foot - tall * 1.0)
      context.stroke()
    }
  }
}

function barrier(context, frame, scroll, arch) {
  const from = Math.max(0, arch - 1.3 * frame.width - scroll)
  const to = Math.min(frame.width, arch + 0.4 * frame.width - scroll)
  if (to <= from) return
  const top = 0.032 * frame.height
  context.fillStyle = "#c9d1d6"
  context.beginPath()
  context.moveTo(from, ground(frame, from) - top)
  context.lineTo(to, ground(frame, to) - top)
  context.lineTo(to, ground(frame, to))
  context.lineTo(from, ground(frame, from))
  context.closePath()
  context.fill()
  context.strokeStyle = "#8d979e"
  context.lineWidth = 1
  context.beginPath()
  for (let x = from - ((from + scroll) % 16); x < to; x += 16) {
    context.moveTo(x, ground(frame, x) - top)
    context.lineTo(x, ground(frame, x))
  }
  context.stroke()
}

function road(context, frame, scroll, arch) {
  const { width, thick } = frame
  const edge = (x, y) => [x, ground(frame, x) + y]
  const band = (from, to, low, high, colour) => {
    context.fillStyle = colour
    context.beginPath()
    context.moveTo(...edge(from, low))
    context.lineTo(...edge(to, low))
    context.lineTo(...edge(to, high))
    context.lineTo(...edge(from, high))
    context.closePath()
    context.fill()
  }
  // the verge below the road, then the road itself
  band(0, width, thick, 1.2 * frame.height, "#3f6b4a")
  band(0, width, 0, thick, "#5b6168")
  band(0, width, 0, thick * 0.05, "#d9dde0")
  band(0, width, thick * 0.95, thick, "#d9dde0")
  for (let x = -(scroll % 80); x < width; x += 80) {
    band(x, x + 38, thick * 0.47, thick * 0.53, "#e8ebe8")
  }
  // the line: two columns of squares across the road
  const line = arch - scroll
  if (line > -20 && line < width + 20) {
    for (let row = 0; row < 6; row++) {
      for (let column = 0; column < 2; column++) {
        const colour = (row + column) % 2 ? "#14212b" : "#f4f4f4"
        const left = line - 7 + column * 7
        band(left, left + 7, (row * thick) / 6, ((row + 1) * thick) / 6, colour)
      }
    }
  }
}

function gantry(context, frame, scroll, arch, texts) {
  const x = arch - scroll
  const wide = Math.max(0.2 * frame.width, 90)
  if (x + wide < 0 || x - wide > frame.width) return
  const top = ground(frame, x) - 0.3 * frame.height
  const high = 0.095 * frame.height
  context.fillStyle = "#aab4bb"
  for (const side of [-1, 1]) {
    const post = x + (side * wide) / 2
    context.fillRect(post - 2, top, 4, ground(frame, post) + frame.thick * 0.2 - top)
  }
  context.fillStyle = INK
  context.fillRect(x - wide / 2, top, wide, high)
  context.fillStyle = "#f4f4f4"
  context.fillRect(x - wide / 2, top + high - 3, wide, 3)
  context.font = `700 ${between(high * 0.56, 10, 22)}px ${FONT}`
  context.textAlign = "center"
  context.textBaseline = "middle"
  context.fillText(texts.tv.arrival, x, top + high * 0.45)
}

// where the knee is, bent forward, for a hip and a foot
function knee(hip, foot, thigh, shin) {
  const dx = foot[0] - hip[0]
  const dy = foot[1] - hip[1]
  const far = Math.min(Math.hypot(dx, dy), thigh + shin - 1e-6)
  const reach = (thigh * thigh - shin * shin + far * far) / (2 * far)
  const out = Math.sqrt(Math.max(0, thigh * thigh - reach * reach))
  return [
    hip[0] + (reach * dx) / far + (out * dy) / far,
    hip[1] + (reach * dy) / far - (out * dx) / far,
  ]
}

// a rider in profile, `size` being a bicycle length; the origin is where the tyres touch the road
function cyclist(context, size, jersey, turn) {
  const point = ([x, y]) => [x * size, y * size]
  const stroke = (points, width, colour) => {
    context.strokeStyle = colour
    context.lineWidth = Math.max(1, width * size)
    context.lineCap = "round"
    context.lineJoin = "round"
    context.beginPath()
    points.map(point).forEach((at, i) => (i ? context.lineTo(...at) : context.moveTo(...at)))
    context.stroke()
  }
  const hip = [-0.1, -0.53]
  const bracket = [0, -0.17]
  const pedal = (angle) => [
    bracket[0] + 0.085 * Math.cos(angle),
    bracket[1] + 0.085 * Math.sin(angle),
  ]
  const leg = (angle, shorts) => {
    const foot = pedal(angle)
    const bent = knee(hip, foot, 0.26, 0.27)
    stroke([hip, bent], 0.085, shorts)
    stroke([bent, foot], 0.05, SKIN)
    stroke([foot, [foot[0] + 0.05, foot[1]]], 0.045, INK)
  }

  for (const wheel of [-0.28, 0.28]) {
    context.strokeStyle = INK
    context.lineWidth = Math.max(1.2, 0.03 * size)
    context.beginPath()
    context.arc(wheel * size, -0.19 * size, 0.19 * size, 0, 2 * Math.PI)
    context.stroke()
  }
  const seat = [-0.1, -0.46]
  const head = [0.2, -0.42]
  stroke([[-0.28, -0.19], bracket, head, seat, [-0.28, -0.19]], 0.022, "#2b2f33")
  stroke([bracket, seat], 0.022, "#2b2f33")
  stroke([head, [0.28, -0.19]], 0.022, "#2b2f33")
  stroke([[0.2, -0.42], [0.22, -0.5]], 0.02, "#2b2f33")

  leg(turn + Math.PI, "#1b1f24")
  stroke([hip, [0.13, -0.68]], 0.13, jersey)
  leg(turn, "#14181c")
  stroke([[0.13, -0.68], [0.22, -0.55], [0.26, -0.49]], 0.04, jersey)
  context.fillStyle = SKIN
  context.beginPath()
  context.arc(0.2 * size, -0.75 * size, 0.062 * size, 0, 2 * Math.PI)
  context.fill()
  context.fillStyle = "#f4f4f4"
  context.beginPath()
  context.arc(0.19 * size, -0.76 * size, 0.07 * size, Math.PI, 2 * Math.PI)
  context.fill()
}

function pillWidth(context, text, size) {
  context.font = `700 ${size}px ${FONT}`
  return context.measureText(text).width + size
}

function pill(context, x, y, text, size, fill, ink) {
  const wide = pillWidth(context, text, size)
  roundBox(context, x, y, wide, size * 1.6, size * 0.5)
  context.fillStyle = fill
  context.fill()
  context.fillStyle = ink
  context.textAlign = "left"
  context.textBaseline = "middle"
  context.fillText(text, x + size * 0.5, y + size * 0.82)
}

function gapOf(texts, rider) {
  return texts.gap({ place: rider.rank, seconds: rider.told ? rider.seconds : null })
}

function leaderboard(context, rows, { names, texts }, size) {
  const row = size * 1.5
  const pad = size * 0.5
  context.font = `600 ${size}px ${FONT}`
  const widest = Math.max(
    ...rows.map((rider) => {
      const said = (text) => context.measureText(text).width
      return said(names[rider.rider]) + said(gapOf(texts, rider))
    }),
  )
  const wide = pad * 2 + size * 3.2 + widest + size * 0.8
  // the rider chosen stands apart when out of the first ones
  const apart = (rider) => (rider.rank > FIRST_LISTED ? pad : 0)
  const high = pad * 2 + rows.length * row + apart(rows.at(-1))
  roundBox(context, 8, 8, wide, high, size * 0.5)
  context.fillStyle = "rgba(20, 33, 43, 0.8)"
  context.fill()
  rows.forEach((rider, index) => {
    const y = 8 + pad + index * row + apart(rider)
    if (rider.mine) {
      roundBox(context, 8 + 2, y, wide - 4, row, size * 0.4)
      context.fillStyle = MINE
      context.fill()
    }
    context.fillStyle = rider.mine ? INK : "#fff"
    context.textBaseline = "middle"
    context.textAlign = "right"
    context.fillText(String(rider.rank), 8 + pad + size * 1.2, y + row / 2)
    context.textAlign = "left"
    if (!rider.mine) {
      context.fillStyle = COLOURS[rider.colour]
      context.fillRect(8 + pad + size * 1.5, y + row / 2 - size * 0.35, size * 0.7, size * 0.7)
      context.fillStyle = "#fff"
    }
    context.fillText(names[rider.rider], 8 + pad + size * 2.4, y + row / 2)
    context.textAlign = "right"
    context.fillText(gapOf(texts, rider), 8 + wide - pad, y + row / 2)
  })
}

export function drawTelevision(context, width, height, moment) {
  const { state, u, km, roll, seconds, names, texts } = moment
  const frame = frameOf(width, height)
  const size = between(width / 28, 12, 16)

  // the scenery follows the share ridden, so the speed chosen only changes the clock
  const world = PACE * width * finalSeconds(km, "normal")
  const scroll = u * world
  const arch = 0.8 * width + world

  // the camera shows the five first and pulls back for the rider chosen, until they are too far
  const fifth = state[Math.min(FIRST_LISTED - 1, state.length - 1)].offset
  const mine = state.find((rider) => rider.mine)
  const followed = between((REACH + 3 - mine.offset) / 3, 0, 1)
  const near = fifth + Math.max(0, Math.min(mine.offset, REACH) - fifth) * followed + 1
  const length = between((0.55 * width) / Math.max(near, 6), width / 17, height * 0.4)
  // the first rider keeps one place in the picture, then sprints through the line
  const start = 0.55 * width
  const finish = 0.8 * width + (fifth + 2) * length
  const first = PACE * width * ROLL_SECONDS
  const leader = start + first * roll + (finish - start - first) * roll * roll

  sky(context, frame, scroll)
  for (const layer of RIDGES) ridge(context, frame, scroll, layer)
  pines(context, frame, scroll, arch)
  crowd(context, frame, scroll, arch, seconds)
  barrier(context, frame, scroll, arch)
  road(context, frame, scroll, arch)
  gantry(context, frame, scroll, arch, texts)

  // two lanes; the far one is drawn first, a little smaller
  const placed = state
    .map((rider) => {
      const lane = rider.rider % 2
      const x = leader - (rider.offset - state[0].offset) * length
      return { rider, lane, x, foot: ground(frame, x) + frame.thick * (lane ? 0.38 : 0.78) }
    })
    .sort((a, b) => b.lane - a.lane || a.x - b.x)
  const jersey = (rider) => (rider.mine ? MINE : COLOURS[rider.colour])
  for (const { rider, x, lane, foot } of placed) {
    if (x < -length || x > width + length) continue
    const pace = CADENCE * (0.92 + 0.16 * noise(31, rider.rider))
    context.save()
    context.translate(x, foot)
    context.rotate(-Math.atan(frame.slope))
    const turn = 2 * Math.PI * (seconds * pace + noise(32, rider.rider))
    cyclist(context, length * (lane ? 0.93 : 1), jersey(rider), turn)
    context.restore()
  }

  const high = size * 1.6
  const inside = ({ x }) => x > -0.3 * length && x < width + 0.3 * length
  const named = placed.filter(({ rider }) => rider.rank === 1 || rider.mine).filter(inside)
  const taken = []
  for (const { rider, x, foot } of named) {
    const wide = pillWidth(context, names[rider.rider], size)
    const left = between(x - wide / 2, 4, width - wide - 4)
    let top = foot - 0.95 * length - size * 1.8
    // a name that would sit on the other goes above it
    if (taken.some((box) => Math.abs(box.left - left) < Math.max(box.wide, wide))) {
      top = Math.min(top, taken[0].top - high - 3)
    }
    taken.push({ left, wide, top })
    pill(context, left, top, names[rider.rider], size, jersey(rider), rider.mine ? INK : "#fff")
  }

  const rows = state.filter((rider) => rider.rank <= FIRST_LISTED)
  leaderboard(context, rows.includes(mine) ? rows : [...rows, mine], moment, size)

  const corner = (text, y, fill, ink) =>
    pill(context, width - pillWidth(context, text, size) - 8, y, text, size, fill, ink)
  corner(texts.tv.simulation, 8, "rgba(20, 33, 43, 0.85)", "#fff")
  corner(texts.tv.remaining((1 - u) * km), 8 + size * 1.9, "rgba(255, 255, 255, 0.88)", INK)

  // the rider chosen is behind the picture: their name, place and gap at its edge
  if (placed.find(({ rider }) => rider.mine).x <= -0.3 * length) {
    const text = texts.tv.offscreen(names[mine.rider], mine.rank, gapOf(texts, mine))
    pill(context, 8, height - high - 8, text, size, MINE, INK)
  }
}
