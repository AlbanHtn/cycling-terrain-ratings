// What is written over the large view of the final: the ranking, the word simulation, the distance
// left and, when the rider chosen is out of the picture, where they are. A view asks here where it
// can write a name without going under it.

import { COLOURS } from "./motion.mjs"

export const MINE = "#f2b705"
export const INK = "#14212b"
export const FONT = '"Barlow Condensed", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
// a large view less high than this says less, to leave the race its place
export const SHORT = 220
// riders of the ranking always written, and those of a short view
export const FIRST_LISTED = 5
const FIRST_LISTED_SHORT = 3

export const between = (x, low, high) => Math.min(high, Math.max(low, x))

// how high what is written in a picture of this width is
export const lettering = (width) => between(width / 25, 13, 19)

function roundBox(context, x, y, width, height, radius) {
  context.beginPath()
  if (context.roundRect) context.roundRect(x, y, width, height, radius)
  else context.rect(x, y, width, height)
}

export function pillWidth(context, text, size) {
  context.font = `700 ${size}px ${FONT}`
  return context.measureText(text).width + size
}

// the name of a rider: white on dark, edged in the colour of their jersey so that the colour tells
// them apart without being what the text rests on; the rider chosen is dark on yellow
export function tag(context, x, y, text, size, rider) {
  if (rider.mine) return pill(context, x, y, text, size, MINE, INK)
  return pill(context, x, y, text, size, INK, "#fff", COLOURS[rider.colour])
}

export function pill(context, x, y, text, size, fill, ink, edge = null) {
  const wide = pillWidth(context, text, size)
  roundBox(context, x, y, wide, size * 1.6, size * 0.5)
  context.fillStyle = fill
  context.fill()
  if (edge) {
    context.strokeStyle = edge
    context.lineWidth = 2
    context.stroke()
  }
  context.fillStyle = ink
  context.textAlign = "left"
  context.textBaseline = "middle"
  context.fillText(text, x + size * 0.5, y + size * 0.82)
}

export function gapOf(texts, rider) {
  return texts.gap({ place: rider.rank, seconds: rider.told ? rider.seconds : null })
}

// the text, or as much of it as fits followed by an ellipsis
function shortened(context, text, room) {
  if (context.measureText(text).width <= room) return text
  let kept = text.length
  while (kept > 1 && context.measureText(`${text.slice(0, kept).trimEnd()}…`).width > room) kept--
  return `${text.slice(0, kept).trimEnd()}…`
}

// what the ranking says and the place it takes; a name too long for the picture is cut
function ranking(context, width, height, { state, km, names, texts }) {
  const size = lettering(width)
  const mine = state.find((rider) => rider.mine)
  const listed = height < SHORT ? FIRST_LISTED_SHORT : FIRST_LISTED
  const first = state.filter((rider) => rider.rank <= listed)
  const rows = first.includes(mine) ? first : [...first, mine]
  // the widest the corner gets during the final, so that a name is cut once and for all
  const corners = [texts.tv.simulation, texts.tv.remaining(km)]
  const widest = Math.max(...corners.map((text) => pillWidth(context, text, size)))
  const room = width - 16 - widest - size / 2
  const pad = size * 0.5
  context.font = `600 ${size}px ${FONT}`
  const said = (text) => context.measureText(text).width
  const around = pad * 2 + size * 3.2 + size * 0.8
  const lines = rows.map((rider) => {
    const gap = gapOf(texts, rider)
    const name = shortened(context, names[rider.rider], room - around - said(gap))
    // a space sets apart a rider who is not among the first ones
    return { gap, name, apart: rider.rank > listed ? size * 0.5 : 0 }
  })
  const wide = around + Math.max(...lines.map(({ name, gap }) => said(name) + said(gap)))
  const high = pad * 2 + rows.length * size * 1.5 + lines.at(-1).apart
  return { size, rows, lines, wide, high, widest }
}

function leaderboard(context, { size, rows, lines, wide, high }) {
  const row = size * 1.5
  const pad = size * 0.5
  context.font = `600 ${size}px ${FONT}`
  roundBox(context, 8, 8, wide, high, size * 0.5)
  context.fillStyle = "rgba(20, 33, 43, 0.8)"
  context.fill()
  rows.forEach((rider, index) => {
    const y = 8 + pad + index * row + lines[index].apart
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

// the rider chosen, their place and their gap, said from the edge of the picture they are behind
function pointed({ state, names, texts }) {
  const mine = state.find((rider) => rider.mine)
  return texts.tv.offscreen(names[mine.rider], mine.rank, gapOf(texts, mine))
}

// `moment` is that of television.mjs; `behind` says that the rider chosen is out of the picture
export function drawBoard(context, width, height, moment, behind) {
  const { u, km, texts } = moment
  const written = ranking(context, width, height, moment)
  const { size } = written
  leaderboard(context, written)

  const corner = (text, y, fill, ink) =>
    pill(context, width - pillWidth(context, text, size) - 8, y, text, size, fill, ink)
  corner(texts.tv.simulation, 8, "rgba(20, 33, 43, 0.85)", "#fff")
  corner(texts.tv.remaining((1 - u) * km), 8 + size * 1.9, "rgba(255, 255, 255, 0.88)", INK)

  if (behind) pill(context, 8, height - size * 1.6 - 8, pointed(moment), size, MINE, INK)
}

// the places of the picture that are written over: the title of a small view, or the board
export function writtenOver(context, width, height, moment, behind) {
  if (moment.small) return [{ left: 0, top: 0, right: 92, bottom: 26 }]
  const { size, wide, high, widest } = ranking(context, width, height, moment)
  const boxes = [
    { left: 0, top: 0, right: 8 + wide, bottom: 8 + high },
    { left: width - widest - 8, top: 0, right: width, bottom: 8 + size * 3.5 },
  ]
  if (behind) {
    const right = 8 + pillWidth(context, pointed(moment), size)
    boxes.push({ left: 0, top: height - size * 1.6 - 8, right, bottom: height })
  }
  return boxes
}

// the box of a name centred on x, kept inside the picture
export function nameBox(context, name, size, x, top, width, height) {
  const wide = pillWidth(context, name, size)
  const high = size * 1.6
  const left = between(x - wide / 2, 4, width - wide - 4)
  const upper = between(top, 4, height - high - 4)
  return { left, top: upper, right: left + wide, bottom: upper + high }
}

const meet = (a, b) =>
  a.left < b.right + 2 && b.left < a.right + 2 && a.top < b.bottom + 2 && b.top < a.bottom + 2

// the first of the boxes that meets none of those taken, or else none of those that matter most,
// or else the last one
export function freeBox(boxes, taken, most = taken) {
  const free = (others) => boxes.find((box) => !others.some((other) => meet(box, other)))
  return free(taken) ?? free(most) ?? boxes.at(-1)
}
