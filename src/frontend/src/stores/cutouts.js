// The browser remembers the cutouts that the user made: the key of the picture (pictureKey() in
// museums.js) -> { x, y, w }. A picture that is not here gets the start cutout from the server.
import { shallowReactive } from 'vue'

const KEY = 'cutouts'
const LIMIT = 500 // in the storage: the oldest ones go

const isCutout = ({ x, y, w }) =>
  [x, y, w].every(Number.isFinite) && Math.abs(x) <= 100 && Math.abs(y) <= 100 && w >= 0.001 && w <= 200

const round = ({ x, y, w }) =>
  Object.fromEntries(Object.entries({ x, y, w }).map(([name, value]) => [name, Math.round(value * 1e7) / 1e7]))

export function createCutouts({ storage = () => localStorage } = {}) {
  // Returns null if the browser blocks the storage
  const read = () => {
    try {
      const entries = JSON.parse(storage().getItem(KEY) ?? '[]')
      return entries.map(([key, x, y, w]) => [key, { x, y, w }]).filter(([, cutout]) => isCutout(cutout))
    } catch (e) {
      return e instanceof SyntaxError || e instanceof TypeError ? [] : null
    }
  }

  const all = shallowReactive(new Map(read() ?? []))
  let extra = [] // too old for the storage. They are valid until the page closes

  // changes: [[key, cutout]], where null removes the cutout
  const save = (changes) => {
    // Another page can have changed the storage
    const stored = new Map(read() ?? all)
    const next = new Map([...extra.filter(([key]) => !stored.has(key)), ...stored])
    for (const [key, cutout] of changes) {
      next.delete(key)
      if (cutout && isCutout(cutout)) next.set(key, round(cutout))
    }
    all.clear()
    for (const [key, cutout] of next) all.set(key, cutout)
    const entries = [...next].slice(-LIMIT)
    extra = [...next].slice(0, -LIMIT)
    try {
      storage().setItem(KEY, JSON.stringify(entries.map(([key, { x, y, w }]) => [key, x, y, w])))
    } catch (e) {
      // The cutouts are valid until the page closes
    }
  }

  return { get: (key) => all.get(key) ?? null, has: (key) => all.has(key), save }
}

export const cutouts = createCutouts()
