// The final seen from a helicopter: the same moment as television.mjs, over a longer stretch of
// road. Fields, trees, roofs and bends are staged, and nothing is left to chance.

import { FIRST_LISTED, INK, MINE, between, pill } from "./board.mjs"
import { freeBox, lettering, nameBox, writtenOver } from "./board.mjs"
import { ABREAST, COLOURS, ROLL_SECONDS, finalSeconds, noise } from "./motion.mjs"
import { SCENERY } from "./scenery.mjs"
import { CASUAL, GREY } from "./television.mjs"

// the ground runs this share of the width per second of the final at normal speed
const SWEEP = 0.12
// bicycle lengths seen over the width of the picture
const SEEN = 26
// lanes of the pack, in halves of the road from its middle
const LANES = [-0.66, -0.22, 0.22, 0.66]
const ROOFS = ["#b9694f", "#c98166"]

// the numbers of the places along the road, one per `pitch` of the world, that are in view
function placesSeen({ width, scroll }, pitch) {
  const first = Math.floor((scroll - 60) / pitch)
  const last = Math.ceil((scroll + width + 60) / pitch)
  return Array.from({ length: last - first + 1 }, (_, i) => first + i)
}

function disc(context, x, y, radius, colour) {
  context.fillStyle = colour
  context.beginPath()
  context.arc(x, y, radius, 0, 2 * Math.PI)
  context.fill()
}

function fields(context, seen) {
  const { width, height, scroll, scenery } = seen
  const colours = scenery.ground
  context.fillStyle = colours[0]
  context.fillRect(0, 0, width, height)
  const plot = 0.5 * height
  for (const k of placesSeen(seen, plot)) {
    for (let row = 0; row < 3; row++) {
      const x = k * plot - scroll + (row % 2) * plot * 0.4
      context.fillStyle = colours[Math.floor(noise(61 + row, k) * colours.length)]
      context.beginPath()
      context.moveTo(x, (row - 0.2) * plot)
      context.lineTo(x + 0.96 * plot, (row - 0.32) * plot)
      context.lineTo(x + 0.96 * plot, (row + 0.62) * plot)
      context.lineTo(x, (row + 0.74) * plot)
      context.fill()
    }
  }
}

function treetops(context, seen) {
  const { width, height, scroll, half, middle, scenery } = seen
  const pitch = 0.09 * width
  for (const k of placesSeen(seen, pitch)) {
    if (noise(64, k) > scenery.density + 0.2) continue
    const x = k * pitch - scroll
    const side = noise(65, k) > 0.5 ? 1 : -1
    const y = middle(x) + side * (half * 2 + noise(66, k) * 0.32 * height)
    const wide = height * (0.03 + 0.03 * noise(67, k))
    disc(context, x + wide * 0.4, y + wide * 0.4, wide, "rgba(0, 0, 0, 0.15)")
    disc(context, x, y, wide, scenery.leaves)
  }
}

// the roofs of the town where the stage ends, a darker side to each
function roofs(context, seen) {
  const { width, height, scroll, arch, half, middle, scenery } = seen
  const pitch = 0.16 * height
  for (const k of placesSeen(seen, pitch)) {
    if (arch - k * pitch > 1.6 * width) continue
    for (const side of [-1, 1]) {
      if (noise(68 + side, k) >= scenery.houses) continue
      const x = k * pitch - scroll
      const y = middle(x) + side * (half * 1.9 + pitch * 0.4)
      context.fillStyle = ROOFS[Math.floor(noise(71, k + side) * ROOFS.length)]
      context.fillRect(x - pitch * 0.36, y - pitch * 0.32, pitch * 0.72, pitch * 0.64)
      context.fillStyle = "rgba(0, 0, 0, 0.14)"
      context.fillRect(x - pitch * 0.36, y, pitch * 0.72, pitch * 0.32)
    }
  }
}

function roadway(context, { width, scroll, half, middle }) {
  const strip = (wide, colour) => {
    context.strokeStyle = colour
    context.lineWidth = wide
    context.beginPath()
    for (let x = -20; x <= width + 20; x += 8) context.lineTo(x, middle(x))
    context.stroke()
  }
  strip(2 * half + 4, "#e4e7e4")
  strip(2 * half, "#5b6168")
  context.strokeStyle = "#e8ebe8"
  context.lineWidth = 1.5
  context.beginPath()
  for (let x = -(scroll % 60); x < width; x += 60) {
    context.moveTo(x, middle(x))
    context.lineTo(x + 26, middle(x + 26))
  }
  context.stroke()
}

// denser as the line comes, like the crowd of television.mjs
function spectators(context, seen) {
  const { width, scroll, arch, half, middle } = seen
  const pitch = 6
  for (const k of placesSeen(seen, pitch)) {
    const toGo = arch - k * pitch
    const near = 1 - Math.min(1, toGo / (2.2 * width))
    const density = toGo < 0 ? 0.35 : 0.1 + 0.75 * near ** 2
    const x = k * pitch - scroll
    for (const side of [-1, 1]) {
      if (noise(72 + side, k) > density) continue
      const y = middle(x) + side * (half + 6 + 5 * noise(76, k + side))
      disc(context, x, y, 2.6, CASUAL[Math.floor(noise(75, k + side) * CASUAL.length)])
    }
  }
}

// the squares of the line, and the arch just after it
function lineAcross(context, { width, scroll, arch, half, middle }) {
  const x = arch - scroll
  if (x < -30 || x > width + 30) return
  for (let row = 0; row < 8; row++) {
    for (let column = 0; column < 2; column++) {
      context.fillStyle = (row + column) % 2 ? INK : "#f4f4f4"
      context.fillRect(x + column * 5, middle(x) - half + (row * half) / 4, 5, half / 4)
    }
  }
  context.fillStyle = INK
  context.fillRect(x + 14, middle(x) - half * 1.35, 7, half * 2.7)
}

// a rider from above, the origin in the middle of the bicycle
function fromAbove(context, length, jersey, sway, ringed) {
  context.strokeStyle = INK
  context.lineCap = "round"
  context.lineWidth = Math.max(1, length * 0.09)
  context.beginPath()
  context.moveTo(-0.45 * length, 0)
  context.lineTo(0.45 * length, 0)
  context.moveTo(0.28 * length, -0.17 * length)
  context.lineTo(0.28 * length, 0.17 * length)
  context.stroke()
  context.fillStyle = jersey
  context.beginPath()
  context.ellipse(0, sway * length, 0.27 * length, 0.18 * length, 0, 0, 2 * Math.PI)
  context.fill()
  disc(context, 0.2 * length, 0, 0.1 * length, "#f4f4f4")
  if (ringed) {
    context.strokeStyle = MINE
    context.lineWidth = 2
    context.beginPath()
    context.arc(0, 0, 0.62 * length, 0, 2 * Math.PI)
    context.stroke()
  }
}

// Says whether the rider chosen is behind the picture.
export function drawHelicopter(context, width, height, moment) {
  const { state, pack, terrain, u, km, roll, seconds, names, small } = moment
  const scenery = SCENERY[terrain]
  const size = lettering(width)
  const length = between(width / SEEN, 9, 34)

  // the leader keeps one place in the picture; after the line the ground and the riders share what
  // is left to ride, at the speed of the final first
  const world = SWEEP * width * finalSeconds(km, "normal")
  const fifth = state[Math.min(FIRST_LISTED - 1, state.length - 1)].offset
  const beyond = 0.04 * width + Math.min((fifth + 2) * length, 0.6 * width)
  const steady = SWEEP * width * ROLL_SECONDS
  const crossed = steady * roll + (beyond - steady) * roll * roll
  const scroll = u * world + 0.6 * crossed
  const leader = 0.8 * width + 0.4 * crossed

  // the road is low in the picture, and lower in a short one, to leave the ranking its place
  const half = between(0.13 * height, 11, 46)
  const ranked = small ? 0 : 8 + 10.5 * size
  const level = between(ranked + half, 0.62 * height, 0.7 * height)
  const swing = Math.min(scenery.bends * height, (height - level - half) / 1.4)
  const bend = (x) => Math.sin(x / (0.45 * width)) + 0.25 * Math.sin(x / (0.17 * width) + 1)
  const middle = (x) => level + swing * bend(x + scroll)
  const arch = 0.84 * width + world
  const seen = { width, height, scenery, scroll, arch, half, middle }

  fields(context, seen)
  treetops(context, seen)
  roofs(context, seen)
  roadway(context, seen)
  spectators(context, seen)
  lineAcross(context, seen)

  const across = (offset) => leader - (offset - state[0].offset) * length
  const ride = (x, lane, colour, number, ringed) => {
    if (x < -length || x > width + length) return
    context.save()
    context.translate(x, middle(x) + lane * half)
    context.rotate(Math.atan((middle(x + 4) - middle(x - 4)) / 8))
    fromAbove(context, length, colour, 0.02 * Math.sin(seconds * 9 + number), ringed)
    context.restore()
  }
  // moved back by less than what separates two of them, so the order holds
  for (const { index, offset } of pack) {
    const lane = LANES[index % LANES.length] + 0.12 * (noise(36, index) - 0.5)
    ride(across(offset + 0.8 * ABREAST * noise(35, index)), lane, GREY, index, false)
  }
  const jersey = (rider) => (rider.mine ? MINE : COLOURS[rider.colour])
  const mine = state.find((rider) => rider.mine)
  for (const rider of [...state.filter((one) => one !== mine).reverse(), mine]) {
    ride(across(rider.offset), rider.rider % 2 ? -0.3 : 0.3, jersey(rider), rider.rider, rider.mine)
  }

  // the rider chosen is named above the road, the first below; the other side when it is taken
  const behind = across(mine.offset) <= -0.3 * length
  const taken = writtenOver(context, width, height, moment, behind)
  const away = small ? 0.2 * size : 0.9 * size
  const high = 1.6 * size
  const named = state[0] === mine || small ? [mine] : [mine, state[0]]
  for (const rider of named) {
    const x = across(rider.offset)
    if (x <= -0.3 * length) continue
    const above = middle(x) - half - away - high
    const below = middle(x) + half + away
    const tops = rider.mine ? [above, below] : [below, above, below - high - 4, above + high + 4]
    const name = names[rider.rider]
    const boxes = tops.map((top) => nameBox(context, name, size, x, top, width, height))
    const box = freeBox(boxes, taken)
    taken.push(box)
    pill(context, box.left, box.top, name, size, jersey(rider), rider.mine ? INK : "#fff")
  }
  return behind
}
