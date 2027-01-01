// The geometry of the cutout: the 16:9 frame of the TV on a picture. tests/fixtures/cutouts.json has the
// correct results for this file and for src/services/image_processor.py. Change all three together.
//
// cutout: { x, y, w }. x and w are parts of the picture width, y of the picture height.
// size: { width, height } of the upright picture. Only its ratio counts, apart from isLowRes().

const RATIO = 16 / 9
const MAX_BORDER_PERCENT = 30
const LOW_RES_WIDTH = 1920 // the TV must enlarge a smaller cutout more than two times
const THIN_LINE = 0.005 // of the frame. A white line that is not thicker comes from rounding
const SNAP_ZOOM = 0.015
const SAME = 0.002 // of the frame

export const MODES = ['fill', 'whole', 'border']

const clamp = (value, a, b) => Math.max(Math.min(a, b), Math.min(Math.max(a, b), value))

// The height of the cutout, as a part of the picture height
const heightOf = (w, { width, height }) => w * width / RATIO / height

const centred = (w, size) => ({ x: (1 - w) / 2, y: (1 - heightOf(w, size)) / 2, w })

const borderWidth = ({ width, height }, percent) => {
  const border = 2 * Math.max(width, height) * percent / 100
  return Math.max(width + border, (height + border) * RATIO) / width
}

// The cutouts of the three buttons: "Fill screen", "Whole picture" and "With border"
export const presets = (size, borderPercent) => ({
  fill: centred(Math.min(1, size.height * RATIO / size.width), size),
  whole: centred(borderWidth(size, 0), size),
  border: centred(borderWidth(size, borderPercent), size)
})

// The cutout of a picture that the user did not edit
export const startMode = ({ width, height }) => (width >= height ? 'fill' : 'border')
export const startCutout = (size, borderPercent) => presets(size, borderPercent)[startMode(size)]

// The smallest and the largest width of a cutout
export const limits = (size) => ({
  min: presets(size, 0).fill.w / 4,
  max: borderWidth(size, MAX_BORDER_PERCENT)
})

const both = (cutout, size, axis) => {
  const h = heightOf(cutout.w, size)
  return { x: axis(cutout.x, cutout.w, 'x'), y: axis(cutout.y, h, 'y'), w: cutout.w }
}

// In each direction, the picture covers the frame, or all of it is in the frame. So no white line
// appears by accident at one side
export const keepInside = (cutout, size) =>
  both(cutout, size, (start, length) => clamp(start, 0, 1 - length))

// The picture goes with the finger. dx and dy are parts of the frame
export const move = (cutout, size, dx, dy) =>
  both(cutout, size, (start, length, axis) => start - (axis === 'x' ? dx : dy) * length)

// near: { x, y }, parts of the frame
export const snapToCentre = (cutout, size, near) =>
  both(cutout, size, (start, length, axis) => {
    const centre = (1 - length) / 2
    return Math.abs(start - centre) < near[axis] * length ? centre : start
  })

// What the editor shows while the finger pulls the picture past its limit: the picture follows a little
export const rubberBand = (raw, kept) => ({
  x: kept.x + (raw.x - kept.x) * 0.2, y: kept.y + (raw.y - kept.y) * 0.2, w: kept.w
})

// The point `at` of the frame (0 to 1) keeps its place in the picture. A direction that shows white
// keeps its balance: a picture in the centre stays there
export function zoom(cutout, size, width, at = { x: 0.5, y: 0.5 }) {
  const { min, max } = limits(size)
  const w = clamp(width, min, max)
  const next = { x: w, y: heightOf(w, size) }
  return {
    ...both(cutout, size, (start, length, axis) => {
      const free = 1 - next[axis]
      if (free < 0) return free * (length > 1 ? start / (1 - length) : 0.5)
      return clamp(start + at[axis] * (length - next[axis]), 0, free)
    }),
    w
  }
}

// The width of a button, if it is near
export const snapZoom = (w, size, borderPercent) =>
  Object.values(presets(size, borderPercent)).map(p => p.w).find(p => Math.abs(w / p - 1) < SNAP_ZOOM) ?? w

export const isSame = (a, b, size) =>
  Math.abs(a.w / b.w - 1) < SAME && Math.abs(a.x - b.x) < SAME * b.w &&
  Math.abs(a.y - b.y) < SAME * heightOf(b.w, size)

// The button that has this cutout, or null. A 16:9 picture has the same cutout for two of them: then
// the last one of the user counts
export function modeOf(cutout, size, borderPercent, last = null) {
  const all = presets(size, borderPercent)
  return [last, ...MODES].find(mode => mode && isSame(cutout, all[mode], size)) ?? null
}

// The place of the slider, 0 (small picture) to 1. Each step changes the size by the same factor
export const zoomToSlider = (w, { min, max }) => Math.log(max / w) / Math.log(max / min)
export const sliderToZoom = (value, { min, max }) => max / (max / min) ** value

export const isLowRes = (cutout, { width }) => cutout.w * width + 0.5 < LOW_RES_WIDTH

// One direction: the place and the size of the picture in the frame, in parts of the frame. A white line
// that is not thicker than THIN_LINE goes away: the part that shows gets a little larger, as on the server
const placeOf = (start, length) => {
  const from = Math.max(0, start), to = Math.min(1, start + length)
  if (to <= from) return { start: -start / length, length: 1 / length } // the finger pulled it out of the frame
  let first = (from - start) / length, last = (to - start) / length
  if (first <= THIN_LINE) first = 0
  if (last >= 1 - THIN_LINE) last = 1
  const scale = (last - first) / (to - from)
  return { start: first - from * scale, length: scale }
}

// For a picture that is as wide as the frame, with its left top corner in the left top corner of the
// frame, and with the origin there. Percent: the browser does the rest after a turn of the phone
export const transformOf = (cutout, size) => {
  const x = placeOf(cutout.x, cutout.w)
  const y = placeOf(cutout.y, heightOf(cutout.w, size))
  const height = 1 / heightOf(1, size) // without the scale, in parts of the frame
  return `translate(${x.start * 100}%, ${y.start / height * 100}%) scale(${x.length}, ${y.length / height})`
}
