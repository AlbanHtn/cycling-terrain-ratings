// What stands along the road, by terrain. All of it is staged: this is not the road of the stage.
//
//   slope    how much of the height of the picture the road climbs over its width
//   ridges   from the farthest to the nearest; `speed` is the share of the road's scroll they follow
//   density  share of the places along the road that hold a tree; houses: those that hold a house
//   ground   the fields, seen from above; bends: share of the height the road winds over, up there
//   metres   ridden by the first in a second; wide: least bicycle lengths the camera shows

import { noise } from "./motion.mjs"

export const SCENERY = {
  mountain: {
    slope: 0.13,
    sky: ["#6aa9de", "#d6ebf7"],
    ridges: [
      { speed: 0.04, base: 0.62, tall: 0.34, size: 7, colour: "#a9bfd3", seed: 1, sharp: true },
      { speed: 0.12, base: 0.68, tall: 0.25, size: 10, colour: "#7f9fb0", seed: 4, sharp: true },
      { speed: 0.3, base: 0.75, tall: 0.15, size: 14, colour: "#5c8467", seed: 8, sharp: true },
    ],
    tree: "pine",
    leaves: "#1f4d36",
    density: 0.55,
    houses: 0,
    verge: "#3f6b4a",
    ground: ["#4f7f57", "#477551", "#5b8a60"],
    bends: 0.13,
    metres: 5.5,
    wide: 6,
  },
  hilly: {
    slope: 0.05,
    sky: ["#7db4e0", "#e3f0f5"],
    ridges: [
      { speed: 0.04, base: 0.6, tall: 0.13, size: 5, colour: "#a5bfae", seed: 2 },
      { speed: 0.12, base: 0.68, tall: 0.12, size: 7, colour: "#86ab7c", seed: 5 },
      { speed: 0.3, base: 0.75, tall: 0.08, size: 9, colour: "#6d9a5c", seed: 9 },
    ],
    tree: "round",
    leaves: "#3d7040",
    density: 0.5,
    houses: 0.25,
    verge: "#5d8a4c",
    ground: ["#7ba363", "#6f9a58", "#8bb070"],
    bends: 0.08,
    metres: 11,
    wide: 8,
  },
  flat: {
    slope: 0,
    sky: ["#86bce6", "#eef4f4"],
    ridges: [
      { speed: 0.03, base: 0.63, tall: 0.03, size: 4, colour: "#a9bfb4", seed: 3 },
      { speed: 0.1, base: 0.67, tall: 0.02, size: 5, colour: "#cfc79a", seed: 6 },
      { speed: 0.3, base: 0.71, tall: 0.015, size: 6, colour: "#93b06a", seed: 2 },
    ],
    tree: "poplar",
    leaves: "#4b7a45",
    density: 0.35,
    houses: 0.8,
    verge: "#7a9a52",
    ground: ["#c9c08c", "#a8bb74", "#93ad62"],
    bends: 0.02,
    metres: 14,
    wide: 11,
  },
}

const WALLS = ["#d9a48f", "#e3cdb4", "#cf8f78", "#e8dccb"]
// share of the height of a tree: half its width, half the height of its leaves
const CROWNS = { round: [0.3, 0.29], poplar: [0.13, 0.42] }

// how high a ridge is at `t`, as a share of its tallest point: peaks, or round hills
export function crestOf({ sharp }, t) {
  if (!sharp) return 0.5 + 0.35 * Math.sin(t) + 0.15 * Math.sin(2.3 * t + 1)
  return 0.6 * Math.abs(Math.sin(t)) + 0.3 * Math.abs(Math.sin(2.7 * t + 1)) + 0.1 * Math.sin(7 * t)
}

export function treeInProfile(context, { tree, leaves }, x, foot, tall) {
  if (tree === "pine") {
    const wide = tall * 0.38
    context.fillStyle = leaves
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
    return
  }
  const [wide, high] = CROWNS[tree]
  context.fillStyle = "#6b5138"
  context.fillRect(x - tall * 0.03, foot - tall * 0.35, tall * 0.06, tall * 0.35)
  context.fillStyle = leaves
  context.beginPath()
  context.ellipse(x, foot - tall * (1 - high), tall * wide, tall * high, 0, 0, 2 * Math.PI)
  context.fill()
}

// the k-th house along the road
export function house(context, k, x, foot, size) {
  const wide = size * (0.9 + 0.5 * noise(52, k))
  const tall = size * (0.8 + 0.6 * noise(53, k))
  context.fillStyle = WALLS[Math.floor(noise(54, k) * WALLS.length)]
  context.fillRect(x - wide / 2, foot - tall, wide, tall)
  context.fillStyle = "#a6563f"
  context.beginPath()
  context.moveTo(x - wide * 0.58, foot - tall)
  context.lineTo(x, foot - tall - size * 0.3)
  context.lineTo(x + wide * 0.58, foot - tall)
  context.closePath()
  context.fill()
  context.fillStyle = "#6f7f8a"
  for (let row = 0; row < 2; row++) {
    for (const side of [-0.25, 0.12]) {
      context.fillRect(x + side * wide, foot - tall * (0.8 - 0.38 * row), wide * 0.14, tall * 0.18)
    }
  }
}
