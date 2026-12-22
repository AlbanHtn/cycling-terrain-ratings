// What is written over the large view of the final: the ranking, the word simulation, the distance
// left and, when the rider chosen is out of the picture, where they are.

import { COLOURS } from "./motion.mjs"

export const MINE = "#f2b705"
export const INK = "#14212b"
export const FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
// riders of the ranking always written
export const FIRST_LISTED = 5

export const between = (x, low, high) => Math.min(high, Math.max(low, x))

function roundBox(context, x, y, width, height, radius) {
  context.beginPath()
  if (context.roundRect) context.roundRect(x, y, width, height, radius)
  else context.rect(x, y, width, height)
}

export function pillWidth(context, text, size) {
  context.font = `700 ${size}px ${FONT}`
  return context.measureText(text).width + size
}

export function pill(context, x, y, text, size, fill, ink) {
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

// the text, or as much of it as fits followed by an ellipsis
function shortened(context, text, room) {
  if (context.measureText(text).width <= room) return text
  let kept = text.length
  while (kept > 1 && context.measureText(`${text.slice(0, kept).trimEnd()}…`).width > room) kept--
  return `${text.slice(0, kept).trimEnd()}…`
}

// `room` is the most the ranking can be wide: a name too long for it is cut
function leaderboard(context, rows, { names, texts }, size, room) {
  const row = size * 1.5
  const pad = size * 0.5
  context.font = `600 ${size}px ${FONT}`
  const said = (text) => context.measureText(text).width
  const around = pad * 2 + size * 3.2 + size * 0.8
  const lines = rows.map((rider) => {
    const gap = gapOf(texts, rider)
    return { gap, name: shortened(context, names[rider.rider], room - around - said(gap)) }
  })
  const wide = around + Math.max(...lines.map(({ name, gap }) => said(name) + said(gap)))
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
    context.fillText(lines[index].name, 8 + pad + size * 2.4, y + row / 2)
    context.textAlign = "right"
    context.fillText(lines[index].gap, 8 + wide - pad, y + row / 2)
  })
}

// `moment` is that of television.mjs; `behind` says that the rider chosen is out of the picture
export function drawBoard(context, width, height, moment, behind) {
  const { state, u, km, names, texts } = moment
  const size = between(width / 28, 12, 16)
  const mine = state.find((rider) => rider.mine)
  const rows = state.filter((rider) => rider.rank <= FIRST_LISTED)
  // the widest the corner gets during the final, so that a name is cut once and for all
  const corners = [texts.tv.simulation, texts.tv.remaining(km)]
  const widest = Math.max(...corners.map((text) => pillWidth(context, text, size)))
  const room = width - 16 - widest - size / 2
  leaderboard(context, rows.includes(mine) ? rows : [...rows, mine], moment, size, room)

  const corner = (text, y, fill, ink) =>
    pill(context, width - pillWidth(context, text, size) - 8, y, text, size, fill, ink)
  corner(texts.tv.simulation, 8, "rgba(20, 33, 43, 0.85)", "#fff")
  corner(texts.tv.remaining((1 - u) * km), 8 + size * 1.9, "rgba(255, 255, 255, 0.88)", INK)

  // the name, place and gap of the rider chosen at the edge of the picture they are behind
  if (behind) {
    const text = texts.tv.offscreen(names[mine.rider], mine.rank, gapOf(texts, mine))
    pill(context, 8, height - size * 1.6 - 8, text, size, MINE, INK)
  }
}
