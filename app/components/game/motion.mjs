// Where the riders are at any moment of the final: a pure function of the scenario, the rider
// chosen, the distance and the share of the final already ridden. Nothing here draws.

const SHOWN = 8
// one per favourite, told apart by colour-blind eyes from the next; yellow is for the rider chosen
export const COLOURS = [
  "#2f7fd1",
  "#d9480f",
  "#1f9d6b",
  "#8b5cf6",
  "#d6336c",
  "#0e9aa7",
  "#a8641a",
  "#c26ad6",
]
// share of the final a rider takes to slide to the back before a gap opens
const SLIDE = 0.12
// most seconds a rider loses per kilometre watched, on average over the final; what is beyond is
// lost before the start
const LOSS_PER_KM = { mountain: 30, hilly: 15, flat: 12 }
// bicycle lengths between two riders of the pack, who ride several abreast
export const ABREAST = 0.3
// bicycle lengths behind the first for a gap, tighter as it grows
const lengths = (seconds) => 3.6 * Math.log1p(seconds)

// from the start to the line, in seconds, by kilometres watched and speed
const LASTING = {
  1: { normal: 25, fast: 12, ultra: 6 },
  5: { normal: 45, fast: 22, ultra: 11 },
  10: { normal: 60, fast: 30, ultra: 15 },
}

// seconds the line takes to cross once the first rider reaches it
export const ROLL_SECONDS = 3
// longest step of the clock: a slow frame, or a tab brought back, does not skip the film
const MAX_STEP = 0.1

const clamp = (x) => Math.min(1, Math.max(0, x))
const ease = (x) => x * x * (3 - 2 * x)
// share of the slide to the back already done
const slideAt = (drop, u) => ease(clamp((u - drop + SLIDE) / SLIDE))
// seconds behind the first: `lost` goes by from the drop to the line
const secondsAt = ({ before, lost, drop }, u) =>
  before + lost * ease(clamp((u - drop) / (1 - drop)))

// The gap on the line, split between what is lost before the start and during the final, and the
// share of the final at which it opens: the later the finish, the earlier the drop.
function lossOf(gap, index, most) {
  const before = Math.max(0, gap - most)
  const early = 0.55 * (Math.log1p(gap) / Math.log1p(most)) + 0.012 * Math.min(index, SHOWN)
  return { before, lost: gap - before, drop: before ? 0 : 0.96 - early }
}

export function noise(salt, turn) {
  let h = Math.imul(salt ^ 0x9e3779b9, 0x85ebca6b) ^ Math.imul(turn + 1, 0xc2b2ae35)
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d)
  h = Math.imul(h ^ (h >>> 12), 0x297a2d39)
  return ((h ^ (h >>> 15)) >>> 0) / 2 ** 32
}

export const finalSeconds = (km, speed) => LASTING[km][speed]

// The clock of the final. `u` is the share ridden, `roll` the share of the crossing of the line,
// `seconds` the time the visitor has watched, which keeps the legs turning at any speed.
export const startClock = () => ({ u: 0, roll: 0, seconds: 0, paused: false, done: false })

export function advance(clock, dt, km, speed) {
  if (clock.paused) return clock
  const step = Math.min(dt, MAX_STEP)
  const seconds = clock.seconds + step
  if (clock.u < 1) {
    return { ...clock, seconds, u: Math.min(1, clock.u + step / finalSeconds(km, speed)) }
  }
  const roll = Math.min(1, clock.roll + step / ROLL_SECONDS)
  return { ...clock, seconds, roll, done: roll === 1 }
}

// seconds of the final that separate two announcements to a screen reader
const QUIET = 4

// What a screen reader is told of the final: the fifth of it just passed, from the first to the
// fourth, when it is new and the last announcement `last` (null at the start) is old enough.
// Nothing is said at the line: the result comes next, with its own heading.
export function announced(clock, last) {
  const fifth = Math.min(4, Math.floor(clock.u * 5 + 1e-9))
  if (clock.u >= 1 || fifth === 0 || (last && fifth <= last.fifth)) return null
  if (last && clock.seconds - last.seconds < QUIET) return null
  return { fifth, seconds: clock.seconds }
}

export function film(scenario, chosen, km, salt, terrain) {
  const own = scenario.order.indexOf(chosen)
  const shown = scenario.order.slice(0, SHOWN).map((_, index) => index)
  if (own >= SHOWN) shown.push(own)
  const most = LOSS_PER_KM[terrain] * km
  const last = scenario.gaps.at(-1)
  const others = shown.map((index) => scenario.order[index]).filter((rider) => rider !== chosen)
  const colours = Array.from({ length: SHOWN }, (_, colour) => colour)
  const free = colours.filter((colour) => !others.includes(colour))
  return shown.map((index) => {
    const rider = scenario.order[index]
    const gap = scenario.gaps[index]
    return {
      rider,
      place: index + 1,
      mine: rider === chosen,
      colour: rider === chosen ? null : rider < SHOWN ? rider : free.shift(),
      // the last gap may be repeated by the rule of the scenarios: it is not told
      told: gap === 0 || gap < last,
      ...lossOf(gap, index, most),
      start: noise(salt, index),
    }
  })
}

export function stateAt(riders, u) {
  const slid = riders.map(({ drop }) => slideAt(drop, u))
  return riders
    .map((rider, i) => {
      // riders shown that are ahead: a pair takes its final order while its later rider slides
      let ahead = 0
      for (let j = 0; j < riders.length; j++) {
        if (j === i) continue
        const [first, second] = j < i ? [j, i] : [i, j]
        const firstAhead = riders[first].start < riders[second].start ? 1 : slid[second]
        ahead += j < i ? firstAhead : 1 - firstAhead
      }
      // then the riders not shown who finish before the one chosen
      const passing = rider.before ? 1 : ease(clamp((u - rider.drop) / SLIDE))
      const passed = Math.max(0, rider.place - 1 - SHOWN) * passing
      const seconds = secondsAt(rider, u)
      return { rider, passed, seconds, offset: ahead + passed * ABREAST + lengths(seconds) }
    })
    .sort((a, b) => a.offset - b.offset)
    .map(({ rider, passed, seconds, offset }, index) => ({
      ...rider,
      rank: index + 1 + Math.round(passed),
      seconds: Math.floor(seconds + 1e-9),
      offset,
    }))
}

// The riders of the scenario who are not shown by name, in the order of the finish: their place in
// it, counted from 0, and where they are at a moment of the final.
export function packAt(scenario, chosen, km, terrain, u) {
  const most = LOSS_PER_KM[terrain] * km
  const own = scenario.order.indexOf(chosen)
  // a rider chosen from the pack rides ahead of it at first: it closes up as they drop back into it
  const room = own < SHOWN ? 0 : 1 - slideAt(lossOf(scenario.gaps[own], own, most).drop, u)
  const pack = []
  for (let index = SHOWN; index < scenario.order.length; index++) {
    if (index === own) continue
    const seconds = secondsAt(lossOf(scenario.gaps[index], index, most), u)
    const offset = SHOWN + room + (index - SHOWN) * ABREAST + lengths(seconds)
    pack.push({ index, seconds, offset })
  }
  return pack
}
