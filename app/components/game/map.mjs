// The road of the final and where everyone is on it. The road is drawn by hand, one per terrain:
// it is not that of the stage. A gap in seconds is a distance at the speed staged for the terrain.

import { INK, MINE, SHORT, between, pill, pillWidth } from "./board.mjs"
import { freeBox, lettering, nameBox, writtenOver } from "./board.mjs"
import { COLOURS } from "./motion.mjs"
import { SCENERY, crestOf } from "./scenery.mjs"

// road     from the foot to the line, in shares of the width and of the height
// horizon  foot of each ridge, from the farthest, and tall: height of the first one
const MAPS = {
  mountain: {
    road: [
      [0.06, 0.92], [0.4, 0.93], [0.86, 0.9], [0.9, 0.79], [0.55, 0.77], [0.36, 0.71],
      [0.42, 0.62], [0.8, 0.6], [0.9, 0.51], [0.74, 0.45], [0.66, 0.38], [0.74, 0.31],
      [0.82, 0.24],
    ],
    horizon: [0.52, 0.72, 0.9],
    tall: 0.42,
  },
  hilly: {
    road: [
      [0.05, 0.86], [0.2, 0.74], [0.34, 0.78], [0.46, 0.88], [0.62, 0.82], [0.7, 0.68],
      [0.64, 0.57], [0.7, 0.47], [0.8, 0.46], [0.86, 0.36],
    ],
    horizon: [0.46, 0.62, 0.8],
    tall: 0.12,
  },
  flat: {
    road: [
      [0.05, 0.84], [0.22, 0.8], [0.36, 0.7], [0.52, 0.72], [0.66, 0.62], [0.76, 0.5],
      [0.88, 0.44],
    ],
    horizon: [0.42, 0.56, 0.74],
    tall: 0.02,
  },
}
// share of the road behind the start of the final, for those already dropped
const BEFORE = 0.16
const MARKS = 5
// equal steps the road is cut into
const STEPS = 240
const DOT = "#8d979e"
// where the name of the rider chosen may go around them, the preferred places first
const AROUND = [
  [0, -1], [0, 1], [-1, 0], [1, 0], [-0.5, -1], [0.5, -1], [-0.5, 1], [0.5, 1], [-1, -1], [1, -1],
  [-1, 1], [1, 1], [0, -2], [0, 2], [-1, -2], [1, -2], [-1, 2], [1, 2], [-1.5, 0], [1.5, 0],
  [-2, 1], [-2, -1], [-2, 2], [0, -3], [0, 3], [1, 0.5], [-1, 0.5], [0, 4],
]

// where a rider is on the road drawn: 0 at its foot, 1 on the line; whoever is too far behind to
// be on it waits at the foot
export function shareOnMap(seconds, u, km, terrain) {
  const behind = (seconds * SCENERY[terrain].metres) / (1000 * km)
  return Math.max(0, BEFORE + (1 - BEFORE) * (u - behind))
}

// a smooth line through the points given
function smoothed(given) {
  const at = (i) => given[between(i, 0, given.length - 1)]
  const line = []
  for (let i = 0; i < given.length - 1; i++) {
    const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)]
    for (let t = 0; t < 1; t += 1 / 16) {
      line.push(
        [0, 1].map((axis) => {
          const slope = c[axis] - a[axis]
          const bend = 2 * a[axis] - 5 * b[axis] + 4 * c[axis] - d[axis]
          const turn = 3 * b[axis] - a[axis] - 3 * c[axis] + d[axis]
          return b[axis] + 0.5 * (slope * t + bend * t * t + turn * t ** 3)
        }),
      )
    }
  }
  return [...line, given.at(-1)]
}

// the points of the road in a picture of this size, equally far from one another
function traced(terrain, width, height, wide, small) {
  const { road } = MAPS[terrain]
  // in a large view the flag stays below the word simulation and the distance left
  const size = lettering(width)
  const last = road.at(-1)[1]
  const flag = 12 + 3.5 * size + 3 * wide
  const top = small ? 0 : Math.max(0.06 * height, (flag - last * height) / (1 - last))
  const line = smoothed(road).map(([x, y]) => [x * width, top + y * (height - top)])
  const far = [0]
  for (let i = 1; i < line.length; i++) {
    const step = Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1])
    far.push(far[i - 1] + step)
  }
  let i = 1
  return Array.from({ length: STEPS + 1 }, (_, step) => {
    const target = (step / STEPS) * far.at(-1)
    while (i < far.length - 1 && far[i] < target) i++
    const t = (target - far[i - 1]) / (far[i] - far[i - 1])
    return [0, 1].map((axis) => line[i - 1][axis] + t * (line[i][axis] - line[i - 1][axis]))
  })
}

// traced once per terrain and size; resizing a window leaves few of them behind
const roads = new Map()
function roadOf(terrain, width, height, wide, small) {
  const key = `${terrain} ${width} ${height} ${small}`
  if (!roads.has(key)) {
    if (roads.size >= 12) roads.clear()
    roads.set(key, traced(terrain, width, height, wide, small))
  }
  return roads.get(key)
}

function land(context, width, height, terrain) {
  const { sky: air, ridges, verge } = SCENERY[terrain]
  const { horizon, tall } = MAPS[terrain]
  const gradient = context.createLinearGradient(0, 0, 0, height)
  gradient.addColorStop(0, air[0])
  gradient.addColorStop(0.5, air[1])
  context.fillStyle = gradient
  context.fillRect(0, 0, width, height)
  ridges.forEach((layer, i) => {
    context.fillStyle = i === ridges.length - 1 ? verge : layer.colour
    context.beginPath()
    context.moveTo(0, height)
    for (let x = 0; x <= width + 6; x += 6) {
      const crest = crestOf(layer, (x / width) * layer.size * 0.6 + layer.seed)
      context.lineTo(x, height * (horizon[i] - tall * (1 - 0.3 * i) * crest))
    }
    context.lineTo(width + 6, height)
    context.fill()
  })
}

function flagAt(context, [x, y], wide) {
  const top = y - 3 * wide
  context.fillStyle = INK
  context.fillRect(x - 1, top, 2.5, 3 * wide)
  for (let row = 0; row < 3; row++) {
    for (let column = 0; column < 4; column++) {
      context.fillStyle = (row + column) % 2 ? INK : "#f4f4f4"
      context.fillRect(x + 1 + (column * wide) / 2, top + (row * wide) / 2, wide / 2, wide / 2)
    }
  }
  return { left: x - 2, top, right: x + 1 + 2 * wide, bottom: y }
}

function dotAt(context, [x, y], radius, colour, edge) {
  context.beginPath()
  context.arc(x, y, radius, 0, 2 * Math.PI)
  context.fillStyle = colour
  context.fill()
  if (edge) {
    context.strokeStyle = edge
    context.lineWidth = 1.5
    context.stroke()
  }
}

// the box of a mark on the lower side of the road, or on the other one near the edge of the picture
function besideRoad(context, points, at, text, size, wide, width, height) {
  const [before, here, after] = [points[at - 1], points[at], points[at + 1]]
  const [dx, dy] = [after[0] - before[0], after[1] - before[1]]
  const far = Math.hypot(dx, dy) * (dx < 0 ? -1 : 1)
  const [across, down] = [-dy / far, dx / far]
  const wideText = pillWidth(context, text, size)
  const high = size * 1.6
  const off = 0.6 * wide + 4 + (Math.abs(across) * wideText + Math.abs(down) * high) / 2
  const centre = here[0] + across * off
  const inside = centre - wideText / 2 > 4 && centre + wideText / 2 < width - 4
  const side = inside ? off : -off
  const [x, y] = [here[0] + across * side, here[1] + down * side]
  return nameBox(context, text, size, x, y - high / 2, width, height)
}

// Says whether the rider chosen is out of the picture: never, since everyone is on the map.
export function drawMap(context, width, height, moment) {
  const { state, pack, terrain, u, km, names, texts, small } = moment
  const size = lettering(width)
  const wide = between(0.035 * width, 5, 15)
  const points = roadOf(terrain, width, height, wide, small)
  const place = (share) => {
    const at = share * STEPS
    const i = Math.min(STEPS - 1, Math.floor(at))
    return [0, 1].map((axis) => points[i][axis] + (at - i) * (points[i + 1][axis] - points[i][axis]))
  }
  const placeOf = (rider) => place(shareOnMap(rider.seconds, u, km, terrain))

  land(context, width, height, terrain)
  context.lineCap = "round"
  context.lineJoin = "round"
  context.beginPath()
  for (const [x, y] of points) context.lineTo(x, y)
  context.strokeStyle = "rgba(20, 33, 43, 0.55)"
  context.lineWidth = wide + 4
  context.stroke()
  context.strokeStyle = "#eef1ee"
  context.lineWidth = wide
  context.stroke()

  const marks = []
  const marked = !small && height >= SHORT
  for (let k = 1; k < MARKS && marked; k++) {
    const at = Math.round((BEFORE + (1 - BEFORE) * (k / MARKS)) * STEPS)
    const text = texts.tv.mark(km * (1 - k / MARKS))
    const box = besideRoad(context, points, at, text, size * 0.8, wide, width, height)
    pill(context, box.left, box.top, text, size * 0.8, "rgba(20, 33, 43, 0.75)", "#fff")
    marks.push(box)
  }
  const flag = flagAt(context, place(1), wide)

  const mine = state.find((rider) => rider.mine)
  const [x, y] = placeOf(mine)
  const round = wide * 0.8
  for (const rider of pack) dotAt(context, placeOf(rider), wide * 0.32, DOT)
  for (const rider of state.filter((one) => one !== mine).reverse()) {
    dotAt(context, placeOf(rider), wide * 0.55, COLOURS[rider.colour], "#fff")
  }
  dotAt(context, [x, y], round, MINE, INK)

  // above the rider when nothing is there, else the nearest place around them that is free
  const name = names[mine.rider]
  const high = size * 1.6
  const aside = pillWidth(context, name, size) / 2 + wide * 1.2
  const away = wide + 0.3 * size + high / 2
  const boxes = AROUND.map(([across, down]) => {
    const top = y + down * away - high / 2
    return nameBox(context, name, size, x + across * aside, top, width, height)
  })
  const itself = { left: x - round, top: y - round, right: x + round, bottom: y + round }
  // when no place is clear of the marks, one of them goes under the name
  const most = [...writtenOver(context, width, height, moment, false), flag, itself]
  const { left, top } = freeBox(boxes, [...most, ...marks], most)
  pill(context, left, top, name, size, MINE, INK)
  return false
}
