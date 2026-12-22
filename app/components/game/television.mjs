// The final drawn as television would show it: a camera beside the front of the race, riders in
// profile on the road of the terrain, the finish arch coming up. The same moment always gives the
// same picture: nothing here is left to chance, and nothing here moves a rider.
//
// moment = { state, pack, terrain, u, km, roll, seconds, names, texts, small }
//   state    riders as `stateAt` gives them; `offset` is in bicycle lengths behind the first
//   pack     the other riders as `packAt` gives them, drawn in grey and never named
//   u        share of the final ridden; roll: share of the crossing of the line, once u is 1
//   seconds  time watched, for the legs and the crowd
//   names    short name of each rider, by rider number; texts: one language of texts.mjs
//   small    the view is one of the two small ones: only the rider chosen is named

import { FIRST_LISTED, FONT, INK, MINE, between, pill, pillWidth } from "./board.mjs"
import { freeBox, nameBox, writtenOver } from "./board.mjs"
import { ABREAST, COLOURS, ROLL_SECONDS, finalSeconds, noise } from "./motion.mjs"
import { SCENERY, crestOf, house, treeInProfile } from "./scenery.mjs"

// the riders are real people and the data say nothing of their looks: one tone for all of them
const SKIN = "#d3a27c"
// the jersey of the riders who are not named
export const GREY = "#aab3b9"
// lanes the pack rides in
const FILES = 4
const FACES = ["#e8bd9b", "#c68b62", "#8d5a3b"]
export const CASUAL = ["#8e9aaf", "#cdb4db", "#ffc8a2", "#bde0a8", "#f3d98b", "#7aa5c9", "#d98b8b"]
// the scenery runs this share of the width per second of the final at normal speed
const PACE = 0.1
// turns of the cranks per second
const CADENCE = 1.4
// bicycle lengths behind the first up to which the camera follows the rider chosen
const REACH = 8

function frameOf(width, height, scenery) {
  return {
    width,
    height,
    scenery,
    slope: (scenery.slope * height) / width,
    base: 0.74 * height,
    thick: 0.11 * height,
  }
}

// height of the top edge of the road at a given x
const ground = (frame, x) => frame.base - frame.slope * x

function sky(context, { width, height, scenery }, scroll) {
  const gradient = context.createLinearGradient(0, 0, 0, height * 0.7)
  gradient.addColorStop(0, scenery.sky[0])
  gradient.addColorStop(1, scenery.sky[1])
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
    context.lineTo(x, height * (layer.base - layer.tall * crestOf(layer, t)))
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

function trees(context, frame, scroll, arch) {
  const pitch = 38
  for (const k of along(frame, scroll, pitch)) {
    const world = k * pitch + 14 * noise(11, k)
    const toGo = arch - world
    if (toGo < 0.3 * frame.width || noise(12, k) > frame.scenery.density) continue
    const x = world - scroll
    const tall = frame.height * (0.1 + 0.11 * noise(13, k))
    treeInProfile(context, frame.scenery, x, ground(frame, x) - 0.01 * frame.height, tall)
  }
}

// the houses of the town where the stage ends
function town(context, frame, scroll, arch) {
  const size = 0.13 * frame.height
  for (const k of along(frame, scroll, size)) {
    const world = k * size
    if (arch - world > 1.6 * frame.width || noise(51, k) >= frame.scenery.houses) continue
    const x = world - scroll
    house(context, k, x, ground(frame, x) - 0.004 * frame.height, size)
  }
}

function crowd(context, frame, scroll, arch, seconds) {
  const pitch = 7
  const reach = 2.2 * frame.width
  const size = between(frame.height * 0.075, Math.min(16, frame.height * 0.1), 34)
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
  band(0, width, thick, 1.2 * frame.height, frame.scenery.verge)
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
  if (!texts) return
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

// Says whether the rider chosen is behind the picture.
export function drawTelevision(context, width, height, moment) {
  const { state, pack, terrain, u, km, roll, seconds, names, texts, small } = moment
  const frame = frameOf(width, height, SCENERY[terrain])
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
  const { wide: least, ridges } = frame.scenery
  const length = between((0.55 * width) / Math.max(near, least), width / 17, height * 0.4)
  // the first rider keeps one place in the picture, then sprints through the line
  const start = 0.55 * width
  const finish = 0.8 * width + (fifth + 2) * length
  const first = PACE * width * ROLL_SECONDS
  const leader = start + first * roll + (finish - start - first) * roll * roll

  sky(context, frame, scroll)
  for (const layer of ridges) ridge(context, frame, scroll, layer)
  trees(context, frame, scroll, arch)
  town(context, frame, scroll, arch)
  crowd(context, frame, scroll, arch, seconds)
  barrier(context, frame, scroll, arch)
  road(context, frame, scroll, arch)
  gantry(context, frame, scroll, arch, small ? null : texts)

  const across = (offset) => leader - (offset - state[0].offset) * length
  const ride = (x, foot, scale, colour, salt, number) => {
    if (x < -length || x > width + length) return
    const pace = CADENCE * (0.92 + 0.16 * noise(salt, number))
    context.save()
    context.translate(x, foot)
    context.rotate(-Math.atan(frame.slope))
    const turn = 2 * Math.PI * (seconds * pace + noise(salt + 1, number))
    cyclist(context, length * scale, colour, turn)
    context.restore()
  }

  // the pack behind the riders named, from the far side of the road to the near one; each is moved
  // back by less than what separates two of them, so the order holds
  for (let file = 0; file < FILES; file++) {
    for (const { index, offset } of pack.filter((rider) => rider.index % FILES === file)) {
      const x = across(offset + 0.8 * ABREAST * noise(35, index))
      const foot = ground(frame, x) + frame.thick * (0.26 + 0.19 * file)
      ride(x, foot, 0.9 + 0.03 * file, GREY, 33, index)
    }
  }

  // two lanes; the far one is drawn first, a little smaller
  const placed = state
    .map((rider) => {
      const lane = rider.rider % 2
      const x = across(rider.offset)
      return { rider, lane, x, foot: ground(frame, x) + frame.thick * (lane ? 0.38 : 0.78) }
    })
    .sort((a, b) => b.lane - a.lane || a.x - b.x)
  const jersey = (rider) => (rider.mine ? MINE : COLOURS[rider.colour])
  for (const { rider, x, lane, foot } of placed) {
    ride(x, foot, lane ? 0.93 : 1, jersey(rider), 31, rider.rider)
  }

  const high = size * 1.6
  const inside = ({ x }) => x > -0.3 * length && x < width + 0.3 * length
  const named = placed
    .filter(({ rider }) => rider.mine || (rider.rank === 1 && !small))
    .filter(inside)
  const behind = placed.find(({ rider }) => rider.mine).x <= -0.3 * length
  // over the rider, higher when the other name is there; below the ranking of a short view, under
  // the road or ahead of the rider
  const taken = writtenOver(context, width, height, moment, behind)
  for (const { rider, x, foot } of named) {
    const name = names[rider.rider]
    const above = foot - 0.95 * length - size * 1.8
    const below = ground(frame, x) + frame.thick + 0.3 * size
    const ahead = x + 0.6 * length + pillWidth(context, name, size) / 2
    const spots = [
      [x, above],
      [x, above - high - 3],
      [x, below],
      [ahead, foot - 0.45 * length - high / 2],
    ]
    const boxes = spots.map(([at, top]) => nameBox(context, name, size, at, top, width, height))
    const box = freeBox(boxes, taken)
    taken.push(box)
    pill(context, box.left, box.top, name, size, jersey(rider), rider.mine ? INK : "#fff")
  }

  return behind
}
