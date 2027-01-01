import test from 'node:test'
import assert from 'node:assert/strict'
import { tvGeometry, tvStyles, dragOffsets, isBelowTvSize } from './geometry.js'

// Results of _crop_image, _add_matte and _reframe_image of src/services/image_processor.py.
// part: x, y, width, height of the picture that stays. at: its position on the canvas.
const PYTHON = [
  { width: 3840, height: 2160, crop: 0, matte: 0, canvas: [3840, 2160], at: [0, 0], part: [0, 0, 3840, 2160] },
  { width: 3840, height: 2160, crop: 5, matte: 10, canvas: [4682, 2634], at: [613, 345], part: [192, 108, 3456, 1944] },
  { width: 3840, height: 2160, crop: 7, matte: 13, canvas: [4828, 2716], at: [762, 429], part: [268, 151, 3304, 1858] },
  { width: 3840, height: 2160, crop: 20, matte: 30, canvas: [4760, 2678], at: [1228, 691], part: [768, 432, 2304, 1296] },
  { width: 3840, height: 2160, reframe: true, offset: 0, canvas: [3840, 2160], at: [0, 0], part: [0, 0, 3840, 2160] },
  { width: 3840, height: 2160, reframe: true, offset: 0.33, canvas: [3840, 2160], at: [0, 0], part: [0, 0, 3840, 2160] },
  { width: 3840, height: 2160, reframe: true, offset: 1, canvas: [3840, 2160], at: [0, 0], part: [0, 0, 3840, 2160] },
  { width: 1921, height: 1080, crop: 0, matte: 0, canvas: [1921, 1080], at: [0, 0], part: [0, 0, 1921, 1080] },
  { width: 1921, height: 1080, crop: 5, matte: 10, canvas: [2339, 1316], at: [305, 172], part: [96, 54, 1729, 972] },
  { width: 1921, height: 1080, crop: 7, matte: 13, canvas: [2414, 1358], at: [380, 214], part: [134, 75, 1653, 930] },
  { width: 1921, height: 1080, crop: 20, matte: 30, canvas: [2378, 1338], at: [612, 345], part: [384, 216, 1153, 648] },
  { width: 1921, height: 1080, reframe: true, offset: 0, canvas: [1921, 1080], at: [0, 0], part: [0, 0, 1921, 1080] },
  { width: 1921, height: 1080, reframe: true, offset: 0.33, canvas: [1921, 1080], at: [0, 0], part: [0, 0, 1921, 1080] },
  { width: 1921, height: 1080, reframe: true, offset: 1, canvas: [1921, 1080], at: [0, 0], part: [0, 0, 1921, 1080] },
  { width: 3000, height: 2000, crop: 0, matte: 0, canvas: [3555, 2000], at: [277, 0], part: [0, 0, 3000, 2000] },
  { width: 3000, height: 2000, crop: 5, matte: 10, canvas: [4160, 2340], at: [730, 270], part: [150, 100, 2700, 1800] },
  { width: 3000, height: 2000, crop: 7, matte: 13, canvas: [4248, 2390], at: [834, 335], part: [210, 140, 2580, 1720] },
  { width: 3000, height: 2000, crop: 20, matte: 30, canvas: [4053, 2280], at: [1126, 540], part: [600, 400, 1800, 1200] },
  { width: 3000, height: 2000, reframe: true, offset: 0, canvas: [3000, 1687], at: [0, 0], part: [0, 0, 3000, 1687] },
  { width: 3000, height: 2000, reframe: true, offset: 0.33, canvas: [3000, 1687], at: [0, 0], part: [0, 103, 3000, 1687] },
  { width: 3000, height: 2000, reframe: true, offset: 1, canvas: [3000, 1687], at: [0, 0], part: [0, 313, 3000, 1687] },
  { width: 2400, height: 3000, crop: 0, matte: 0, canvas: [5333, 3000], at: [1466, 0], part: [0, 0, 2400, 3000] },
  { width: 2400, height: 3000, crop: 5, matte: 10, canvas: [5760, 3240], at: [1800, 270], part: [120, 150, 2160, 2700] },
  { width: 2400, height: 3000, crop: 7, matte: 13, canvas: [5777, 3250], at: [1856, 335], part: [168, 210, 2064, 2580] },
  { width: 2400, height: 3000, crop: 20, matte: 30, canvas: [5120, 2880], at: [1840, 540], part: [480, 600, 1440, 1800] },
  { width: 2400, height: 3000, reframe: true, offset: 0, canvas: [2400, 1350], at: [0, 0], part: [0, 0, 2400, 1350] },
  { width: 2400, height: 3000, reframe: true, offset: 0.33, canvas: [2400, 1350], at: [0, 0], part: [0, 544, 2400, 1350] },
  { width: 2400, height: 3000, reframe: true, offset: 1, canvas: [2400, 1350], at: [0, 0], part: [0, 1650, 2400, 1350] },
  { width: 3000, height: 3000, crop: 0, matte: 0, canvas: [5333, 3000], at: [1166, 0], part: [0, 0, 3000, 3000] },
  { width: 3000, height: 3000, crop: 5, matte: 10, canvas: [5760, 3240], at: [1530, 270], part: [150, 150, 2700, 2700] },
  { width: 3000, height: 3000, crop: 7, matte: 13, canvas: [5777, 3250], at: [1598, 335], part: [210, 210, 2580, 2580] },
  { width: 3000, height: 3000, crop: 20, matte: 30, canvas: [5120, 2880], at: [1660, 540], part: [600, 600, 1800, 1800] },
  { width: 3000, height: 3000, reframe: true, offset: 0, canvas: [3000, 1687], at: [0, 0], part: [0, 0, 3000, 1687] },
  { width: 3000, height: 3000, reframe: true, offset: 0.33, canvas: [3000, 1687], at: [0, 0], part: [0, 433, 3000, 1687] },
  { width: 3000, height: 3000, reframe: true, offset: 1, canvas: [3000, 1687], at: [0, 0], part: [0, 1313, 3000, 1687] },
  { width: 4032, height: 3024, crop: 0, matte: 0, canvas: [5376, 3024], at: [672, 0], part: [0, 0, 4032, 3024] },
  { width: 4032, height: 3024, crop: 5, matte: 10, canvas: [6129, 3448], at: [1249, 363], part: [201, 151, 3630, 2722] },
  { width: 4032, height: 3024, crop: 7, matte: 13, canvas: [6225, 3502], at: [1378, 450], part: [282, 211, 3468, 2602] },
  { width: 4032, height: 3024, crop: 20, matte: 30, canvas: [5809, 3268], at: [1694, 726], part: [806, 604, 2420, 1816] },
  { width: 4032, height: 3024, reframe: true, offset: 0, canvas: [4032, 2268], at: [0, 0], part: [0, 0, 4032, 2268] },
  { width: 4032, height: 3024, reframe: true, offset: 0.33, canvas: [4032, 2268], at: [0, 0], part: [0, 249, 4032, 2268] },
  { width: 4032, height: 3024, reframe: true, offset: 1, canvas: [4032, 2268], at: [0, 0], part: [0, 756, 4032, 2268] },
  { width: 3024, height: 4032, crop: 0, matte: 0, canvas: [7168, 4032], at: [2072, 0], part: [0, 0, 3024, 4032] },
  { width: 3024, height: 4032, crop: 5, matte: 10, canvas: [7744, 4356], at: [2511, 363], part: [151, 201, 2722, 3630] },
  { width: 3024, height: 4032, crop: 7, matte: 13, canvas: [7765, 4368], at: [2581, 450], part: [211, 282, 2602, 3468] },
  { width: 3024, height: 4032, crop: 20, matte: 30, canvas: [6883, 3872], at: [2533, 726], part: [604, 806, 1816, 2420] },
  { width: 3024, height: 4032, reframe: true, offset: 0, canvas: [3024, 1701], at: [0, 0], part: [0, 0, 3024, 1701] },
  { width: 3024, height: 4032, reframe: true, offset: 0.33, canvas: [3024, 1701], at: [0, 0], part: [0, 769, 3024, 1701] },
  { width: 3024, height: 4032, reframe: true, offset: 1, canvas: [3024, 1701], at: [0, 0], part: [0, 2331, 3024, 1701] },
  { width: 6000, height: 1200, crop: 0, matte: 0, canvas: [6000, 3375], at: [0, 1087], part: [0, 0, 6000, 1200] },
  { width: 6000, height: 1200, crop: 5, matte: 10, canvas: [6480, 3645], at: [540, 1282], part: [300, 60, 5400, 1080] },
  { width: 6000, height: 1200, crop: 7, matte: 13, canvas: [6500, 3656], at: [670, 1312], part: [420, 84, 5160, 1032] },
  { width: 6000, height: 1200, crop: 20, matte: 30, canvas: [5760, 3240], at: [1080, 1260], part: [1200, 240, 3600, 720] },
  { width: 6000, height: 1200, reframe: true, offset: 0, canvas: [2133, 1200], at: [0, 0], part: [0, 0, 2133, 1200] },
  { width: 6000, height: 1200, reframe: true, offset: 0.33, canvas: [2133, 1200], at: [0, 0], part: [1276, 0, 2133, 1200] },
  { width: 6000, height: 1200, reframe: true, offset: 1, canvas: [2133, 1200], at: [0, 0], part: [3867, 0, 2133, 1200] },
  { width: 801, height: 1603, crop: 0, matte: 0, canvas: [2849, 1603], at: [1024, 0], part: [0, 0, 801, 1603] },
  { width: 801, height: 1603, crop: 5, matte: 10, canvas: [3077, 1731], at: [1178, 144], part: [40, 80, 721, 1443] },
  { width: 801, height: 1603, crop: 7, matte: 13, canvas: [3088, 1737], at: [1199, 179], part: [56, 112, 689, 1379] },
  { width: 801, height: 1603, crop: 20, matte: 30, canvas: [2736, 1539], at: [1127, 288], part: [160, 320, 481, 963] },
  { width: 801, height: 1603, reframe: true, offset: 0, canvas: [801, 450], at: [0, 0], part: [0, 0, 801, 450] },
  { width: 801, height: 1603, reframe: true, offset: 0.33, canvas: [801, 450], at: [0, 0], part: [0, 380, 801, 450] },
  { width: 801, height: 1603, reframe: true, offset: 1, canvas: [801, 450], at: [0, 0], part: [0, 1153, 801, 450] },
  { width: 613, height: 457, crop: 0, matte: 0, canvas: [812, 457], at: [99, 0], part: [0, 0, 613, 457] },
  { width: 613, height: 457, crop: 5, matte: 10, canvas: [929, 523], at: [188, 55], part: [30, 22, 553, 413] },
  { width: 613, height: 457, crop: 7, matte: 13, canvas: [944, 531], at: [207, 68], part: [42, 31, 529, 395] },
  { width: 613, height: 457, crop: 20, matte: 30, canvas: [880, 495], at: [255, 110], part: [122, 91, 369, 275] },
  { width: 613, height: 457, reframe: true, offset: 0, canvas: [613, 344], at: [0, 0], part: [0, 0, 613, 344] },
  { width: 613, height: 457, reframe: true, offset: 0.33, canvas: [613, 344], at: [0, 0], part: [0, 37, 613, 344] },
  { width: 613, height: 457, reframe: true, offset: 1, canvas: [613, 344], at: [0, 0], part: [0, 113, 613, 344] }
]

for (const { canvas, at, part, offset = 0.5, ...settings } of PYTHON) {
  const { width, height, crop, matte, reframe } = settings
  const name = reframe ? `re-framing ${offset}` : `crop ${crop}, matte ${matte}`
  test(`${width}x${height}, ${name}: equal to the Python code`, () => {
    assert.deepEqual(tvGeometry({ ...settings, offsetX: offset, offsetY: offset }), {
      canvas: { width: canvas[0], height: canvas[1] },
      at: { x: at[0], y: at[1] },
      part: { x: part[0], y: part[1], width: part[2], height: part[3] }
    })
  })
}

test('styles show the part of the picture that stays', () => {
  const picture = { width: 200, height: 100 }
  const geometry = { canvas: { width: 320, height: 180 }, at: { x: 80, y: 50 }, part: { x: 20, y: 10, width: 160, height: 80 } }
  assert.deepEqual(tvStyles(geometry, picture), {
    box: { left: '25%', top: `${50 / 180 * 100}%`, width: '50%', height: `${80 / 180 * 100}%` },
    image: { left: '-12.5%', top: '-12.5%', width: '125%', height: '125%' }
  })
})

test('a drag moves the picture with the finger and stops at the edge', () => {
  const picture = { width: 1600, height: 1800 }
  const geometry = tvGeometry({ ...picture, reframe: true }) // shows 900 of 1800
  const drag = (x, y) => dragOffsets({ x: 0.5, y: 0.5 }, { x, y }, geometry, picture)
  assert.deepEqual(drag(0.3, -0.25), { x: 0.5, y: 0.75 })
  assert.deepEqual(drag(0, 0.25), { x: 0.5, y: 0.25 })
  assert.deepEqual(drag(0, -3), { x: 0.5, y: 1 })
  assert.deepEqual(drag(0, 3), { x: 0.5, y: 0 })
})

test('a picture is too small only if the TV must make it larger', () => {
  const small = (width, height, crop = 5, matte = 10) => isBelowTvSize({ width, height, crop, matte })
  assert.equal(small(3400, 2542), false) // Cleveland, landscape
  assert.equal(small(2732, 3400), false) // Cleveland, portrait
  assert.equal(small(3840, 2160, 0, 0), false)
  assert.equal(small(3400, 1700, 0, 0), true) // the same width without a matte
  assert.equal(small(1200, 900), true)
  assert.equal(small(0, 0), true) // the size is not known
})
