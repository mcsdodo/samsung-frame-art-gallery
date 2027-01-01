import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  MODES, isLowRes, isSame, keepInside, limits, modeOf, move, presets, rubberBand, sliderToZoom, snapToCentre,
  snapZoom, startMode, transformOf, zoom, zoomToSlider
} from './cutout.js'

const fixture = JSON.parse(readFileSync(new URL('../../../../tests/fixtures/cutouts.json', import.meta.url)))
const BORDER = 10

const near = (actual, expected, message, limit = 1e-6) => {
  for (const key of Object.keys(expected)) {
    assert.ok(Math.abs(actual[key] - expected[key]) < limit, `${message} ${key}: ${actual[key]}, not ${expected[key]}`)
  }
}

test('the buttons, the start and the limits are the same as on the server', () => {
  for (const picture of fixture.pictures) {
    const all = presets(picture, BORDER)
    for (const mode of MODES) near(all[mode], picture[mode], `${picture.name}, ${mode}`)
    assert.equal(startMode(picture), picture.start, picture.name)
    near(limits(picture), { min: picture.min_w, max: picture.max_w }, picture.name)
  }
})

test('the low resolution is the same as on the server', () => {
  for (const { name, cutout, used, low_res, ...size } of fixture.renders) {
    assert.equal(isLowRes(used ?? cutout, size), low_res, name)
  }
})

// What the browser draws: the box of the picture in the frame, from the CSS of transformOf()
const drawn = (cutout, { width, height }, out) => {
  const [x, y, scaleX, scaleY] = transformOf(cutout, { width, height }).match(/-?[\d.]+(e-?\d+)?/g).map(Number)
  const box = { width: out[0], height: out[0] * height / width }
  const left = x / 100 * box.width, top = y / 100 * box.height
  return [left, top, left + box.width * scaleX, top + box.height * scaleY]
}

test('a narrow picture that the finger pulls out of the frame keeps its size', () => {
  const size = { width: 900, height: 9000 }
  const out = [1600, 900]
  const inside = drawn({ x: 0, y: 0, w: 160 / 9 }, size, out)
  const outside = drawn({ x: 2, y: 0, w: 160 / 9 }, size, out)
  assert.ok(Math.abs(inside[2] - 90) < 1e-6 && Math.abs(outside[0] + 180) < 1e-6 && Math.abs(outside[2] + 90) < 1e-6)
})

test('the editor draws the picture where the server puts it', () => {
  for (const { name, cutout, used, output, picture, ...size } of fixture.renders) {
    const box = drawn(used ?? cutout, size, output)
    const inFrame = box.map((value, i) => Math.max(0, Math.min(output[i % 2], value)))
    picture.forEach((value, i) => assert.ok(Math.abs(inFrame[i] - value) < output[0] * 0.0005 + 1, `${name}: ${inFrame}, not ${picture}`))
  }
})

const WIDE = { width: 6000, height: 4000 }
const HIGH = { width: 4000, height: 6000 }

test('the picture goes with the finger, and stops at its edge', () => {
  const fill = presets(WIDE, BORDER).fill
  const raw = move(fill, WIDE, 0.1, 0.05)
  near(raw, { x: -0.1, y: fill.y - 0.05 * 0.84375, w: 1 }, 'raw')
  near(keepInside(raw, WIDE), { x: 0, y: raw.y }, 'kept')
  near(keepInside(move(fill, WIDE, 0, -3), WIDE), { y: 1 - 0.84375 }, 'bottom')
  // All of the picture stays in a frame that is larger
  const border = presets(HIGH, BORDER).border
  near(keepInside(move(border, HIGH, 2, -2), HIGH), { x: 1 - border.w, y: 0 }, 'right top')
})

test('past the edge, the picture follows only a little', () => {
  near(rubberBand({ x: -0.5, y: 0.1, w: 1 }, { x: 0, y: 0.1, w: 1 }), { x: -0.1, y: 0.1, w: 1 }, 'band')
})

test('the centre snaps', () => {
  const near1 = { x: 0.01, y: 0.02 }
  const { fill } = presets(HIGH, BORDER)
  near(snapToCentre({ ...fill, y: fill.y + 0.005 }, HIGH, near1), fill, 'snaps')
  const far = { ...fill, y: fill.y + 0.02 }
  assert.deepEqual(snapToCentre(far, HIGH, near1), far)
})

test('zoom keeps the point under the finger', () => {
  const start = { x: 0.2, y: 0.3, w: 0.5 }
  const at = { x: 0.25, y: 0.8 }
  const next = zoom(start, WIDE, 0.4, at)
  const point = (c) => ({ x: c.x + at.x * c.w, y: c.y + at.y * c.w * 0.84375 })
  near(point(next), point(start), 'point')
  assert.equal(next.w, 0.4)
})

test('zoom stays between its limits, and white stays balanced', () => {
  const { fill, whole, border } = presets(HIGH, BORDER)
  near(zoom(fill, HIGH, 0.0001), { w: 0.25 }, 'smallest')
  near(zoom(fill, HIGH, 99), { w: limits(HIGH).max }, 'largest')
  // From the top of the picture to all of it: in the centre, not at the left or the top
  near(zoom({ ...fill, y: 0 }, HIGH, border.w, { x: 0.9, y: 0.1 }), border, 'centre')
  // A picture at the left stays there
  near(zoom({ ...whole, x: 0 }, HIGH, border.w), { x: 0, w: border.w }, 'left')
  // No jump where the white begins
  const before = zoom({ ...fill, y: 0.1 }, HIGH, whole.w * 0.99999), after = zoom({ ...fill, y: 0.1 }, HIGH, whole.w * 1.00001)
  near(before, after, 'no jump', 1e-4)
})

test('the zoom snaps to a button', () => {
  const { fill, whole } = presets(WIDE, BORDER)
  assert.equal(snapZoom(0.99, WIDE, BORDER), fill.w)
  assert.equal(snapZoom(1.19, WIDE, BORDER), whole.w)
  assert.equal(snapZoom(1.1, WIDE, BORDER), 1.1)
})

test('the active button', () => {
  const all = presets(HIGH, BORDER)
  for (const mode of MODES) assert.equal(modeOf(all[mode], HIGH, BORDER), mode)
  assert.equal(modeOf({ ...all.fill, y: 0.1 }, HIGH, BORDER), null)
  const tv = { width: 3840, height: 2160 }
  assert.equal(modeOf(presets(tv, BORDER).whole, tv, BORDER), 'fill')
  assert.equal(modeOf(presets(tv, BORDER).whole, tv, BORDER, 'whole'), 'whole')
  assert.equal(modeOf(presets(tv, BORDER).border, tv, BORDER, 'whole'), 'border')
  assert.ok(isSame(all.fill, { ...all.fill, x: 0.0001 }, HIGH))
})

test('the slider goes from the largest border to the largest picture', () => {
  const range = limits(WIDE)
  assert.equal(zoomToSlider(range.max, range), 0)
  assert.equal(zoomToSlider(range.min, range), 1)
  for (const value of [0, 0.3, 0.8, 1]) {
    assert.ok(Math.abs(zoomToSlider(sliderToZoom(value, range), range) - value) < 1e-9)
  }
})
