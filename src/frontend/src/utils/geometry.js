// The same geometry as _crop_image, _add_matte and _reframe_image in
// src/services/image_processor.py. Change both together.
//
// Math.trunc is int() of Python.

const TARGET_RATIO = 16 / 9
const TV_WIDTH = 3840
const TV_HEIGHT = 2160

function reframe({ width, height, offsetX, offsetY }) {
  const ratio = width / height
  const part = { x: 0, y: 0, width, height }
  if (Math.abs(ratio - TARGET_RATIO) >= 0.001) {
    if (ratio > TARGET_RATIO) {
      part.width = Math.trunc(height * TARGET_RATIO)
      part.x = Math.trunc((width - part.width) * offsetX)
    } else {
      part.height = Math.trunc(width / TARGET_RATIO)
      part.y = Math.trunc((height - part.height) * offsetY)
    }
  }
  return { canvas: { width: part.width, height: part.height }, at: { x: 0, y: 0 }, part }
}

function cropAndMatte({ width, height, crop, matte }) {
  const x = Math.trunc(width * crop / 100)
  const y = Math.trunc(height * crop / 100)
  const part = { x, y, width: width - 2 * x, height: height - 2 * y }

  const border = Math.trunc(Math.max(part.width, part.height) * matte / 100)
  const canvas = { width: part.width + 2 * border, height: part.height + 2 * border }
  const ratio = canvas.width / canvas.height
  if (ratio < TARGET_RATIO) canvas.width = Math.trunc(canvas.height * TARGET_RATIO)
  else if (ratio > TARGET_RATIO) canvas.height = Math.trunc(canvas.width / TARGET_RATIO)

  const at = {
    x: Math.floor((canvas.width - part.width) / 2),
    y: Math.floor((canvas.height - part.height) / 2)
  }
  return { canvas, at, part }
}

// Where the TV shows a picture, in pixels of the picture:
// - canvas: the size of the image that goes to the TV
// - part: the part of the picture that stays
// - at: the position of this part on the canvas
export function tvGeometry({
  width, height, crop = 0, matte = 0, reframe: fill = false, offsetX = 0.5, offsetY = 0.5
}) {
  return fill
    ? reframe({ width, height, offsetX, offsetY })
    : cropAndMatte({ width, height, crop, matte })
}

// True if the image for the TV has fewer pixels than the TV, so that the TV must make it larger.
// The matte counts: it makes the picture smaller on the TV. A picture without a known size is too small.
export function isBelowTvSize(settings) {
  const { canvas } = tvGeometry(settings)
  return !(canvas.width >= TV_WIDTH && canvas.height >= TV_HEIGHT)
}

const percent = (value, whole) => `${value / whole * 100}%`

// Styles for <frame><box><img></box></frame>. The frame and the box hide what is outside.
export function tvStyles({ canvas, at, part }, { width, height }) {
  return {
    box: {
      left: percent(at.x, canvas.width),
      top: percent(at.y, canvas.height),
      width: percent(part.width, canvas.width),
      height: percent(part.height, canvas.height)
    },
    image: {
      left: percent(-part.x, part.width),
      top: percent(-part.y, part.height),
      width: percent(width, part.width),
      height: percent(height, part.height)
    }
  }
}

const clamp = (value) => Math.max(0, Math.min(1, value))

// The new offsets after a drag. The picture follows the finger.
// `moved` is relative to the size of the frame: { x: 0.5 } is a half of its width.
export function dragOffsets(start, moved, { part }, { width, height }) {
  const spareX = (width - part.width) / part.width
  const spareY = (height - part.height) / part.height
  return {
    x: spareX > 0 ? clamp(start.x - moved.x / spareX) : start.x,
    y: spareY > 0 ? clamp(start.y - moved.y / spareY) : start.y
  }
}
