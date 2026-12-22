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
const LOSS_PER_KM = 30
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

export function film(scenario, chosen, km, salt) {
  const own = scenario.order.indexOf(chosen)
  const shown = scenario.order.slice(0, SHOWN).map((_, index) => index)
  if (own >= SHOWN) shown.push(own)
  const most = LOSS_PER_KM * km
  const last = scenario.gaps.at(-1)
  const others = shown.map((index) => scenario.order[index]).filter((rider) => rider !== chosen)
  const colours = Array.from({ length: SHOWN }, (_, colour) => colour)
  const free = colours.filter((colour) => !others.includes(colour))
  return shown.map((index) => {
    const rider = scenario.order[index]
    const gap = scenario.gaps[index]
    const before = Math.max(0, gap - most)
    const lost = gap - before
    const early = 0.55 * (Math.log1p(lost) / Math.log1p(most)) + 0.012 * Math.min(index, SHOWN)
    return {
      rider,
      place: index + 1,
      mine: rider === chosen,
      colour: rider === chosen ? null : rider < SHOWN ? rider : free.shift(),
      // the last gap may be repeated by the rule of the scenarios: it is not told
      told: gap === 0 || gap < last,
      before,
      lost,
      drop: before ? 0 : 0.96 - early,
      start: noise(salt, index),
    }
  })
}

export function stateAt(riders, u) {
  const slid = riders.map(({ drop }) => ease(clamp((u - drop + SLIDE) / SLIDE)))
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
      const seconds = rider.before + rider.lost * ease(clamp((u - rider.drop) / (1 - rider.drop)))
      return { rider, passed, seconds, offset: ahead + passed + lengths(seconds) }
    })
    .sort((a, b) => a.offset - b.offset)
    .map(({ rider, passed, seconds, offset }, index) => ({
      ...rider,
      rank: index + 1 + Math.round(passed),
      seconds: Math.floor(seconds + 1e-9),
      offset,
    }))
}
