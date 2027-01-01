// Keeps the upload queue of a page in localStorage, so that a page that opens later can continue it.
// Each page has its own key, and only one page sends the images of a key: the page holds a Web Lock
// with the name of the key. A new page takes a key over only after it has the lock. Without Web Locks
// (they need HTTPS or localhost), it asks the other pages, and takes the key only if no page answers.
import { MUSEUM_IDS } from '../utils/museums.js'

const PREFIX = 'uploadQueue:'
const MAX_AGE_MS = 24 * 60 * 60 * 1000
const LOCK_WAIT_MS = 5000 // a reload can start before the browser closes the old page
const ANSWER_WAIT_MS = 1000
const ENDPOINTS = [
  '/api/tv/upload',
  '/api/met/upload', // in a queue from before there was more than one museum. The server has this address too
  ...MUSEUM_IDS.map(id => `/api/museums/${id}/upload`)
]
const STATUSES = ['pending', 'uploading', 'retrying', 'done', 'failed']

const INTERRUPTED =
  'The page closed during the upload. The image can be on the TV: refresh the TV list before you send it again'

const isObject = (value) => value !== null && typeof value === 'object'

const isItem = (i) => isObject(i) && typeof i.name === 'string' && ENDPOINTS.includes(i.endpoint) &&
  isObject(i.body) && STATUSES.includes(i.status) && Number.isInteger(i.position) &&
  Number.isInteger(i.attempt) && Number.isFinite(i.time) && isObject(i.batch) &&
  isObject(i.batch.last) && Number.isInteger(i.batch.last.position) && Number.isInteger(i.batch.shown)

// The items of a page that closed. Too old items go, and a text that is not readable gives no items
export function readQueue(text, now) {
  let items
  try {
    items = JSON.parse(text)
  } catch (e) {
    return []
  }
  if (!Array.isArray(items) || !items.every(isItem)) return []
  return items.filter(i => Math.abs(now - i.time) < MAX_AGE_MS).map(i => {
    // The image can be on the TV, so the app must not send it again by itself
    if (i.status === 'uploading') return { ...i, status: 'failed', error: INTERRUPTED }
    // The server was sure that the image was not on the TV
    if (i.status === 'retrying') return { ...i, status: 'pending', error: '' }
    return i
  })
}

export function createQueueStorage({
  storage = () => localStorage, // a function: a browser that blocks the storage throws here
  locks = globalThis.navigator?.locks,
  openChannel = () => new BroadcastChannel('uploadQueue'),
  now = Date.now,
  id = now().toString(36) + Math.random().toString(36).slice(2),
  lockWait = LOCK_WAIT_MS,
  answerWait = ANSWER_WAIT_MS
} = {}) {
  const ownKey = PREFIX + id
  const asking = new Map() // key -> true, or false if another page has it
  let stored = false // the key of this page is in the storage
  let channel = null
  let announced = false

  const tell = (message) => channel.postMessage({ ...message, from: id })

  const listen = () => {
    if (channel) return
    channel = openChannel()
    channel.onmessage = ({ data: { ask, answer, to, from } }) => {
      if (ask) {
        // Two pages that ask at the same time: the one with the lower id gets the key
        if ((ask === ownKey && stored) || (asking.has(ask) && id < from)) tell({ answer: ask, to: from })
        else if (asking.has(ask)) asking.set(ask, false)
      } else if (to === id && asking.has(answer)) {
        asking.set(answer, false)
      }
    }
  }

  // Tells the other pages that this page is open, until it closes
  const announce = () => {
    if (announced) return
    announced = true
    try {
      if (locks) locks.request(ownKey, () => new Promise(() => {})).catch(() => {})
      else listen()
    } catch (e) {
      // Another page can then take the queue over. save() finds this out
    }
  }

  // Runs take() if the page of this key is closed
  const ifClosed = async (key, take) => {
    if (locks) {
      const wait = new AbortController()
      const timer = setTimeout(() => wait.abort(), lockWait)
      await locks.request(key, { signal: wait.signal }, () => {
        clearTimeout(timer)
        take()
      })
      return
    }
    listen()
    asking.set(key, true)
    tell({ ask: key })
    await new Promise(resolve => setTimeout(resolve, answerWait))
    const free = asking.get(key)
    asking.delete(key)
    if (free) take()
  }

  return {
    // items: null if there is nothing to continue.
    // False: another page took the queue over, so this page must not send its images
    save: (items) => {
      try {
        const store = storage()
        if (stored && store.getItem(ownKey) === null) {
          stored = false
          return false
        }
        if (items) {
          announce()
          try {
            store.setItem(ownKey, JSON.stringify(items))
            stored = true
          } catch (e) {
            // No space. The old text is wrong now: a later page would send images again
            stored = false
            store.removeItem(ownKey)
          }
        } else {
          stored = false
          store.removeItem(ownKey)
        }
      } catch (e) {
        // No storage: the queue ends with the page
      }
      return true
    },

    // Calls add(items) for the queue of each page that is closed
    takeOver: async (add) => {
      let store, keys
      try {
        store = storage()
        keys = Object.keys(store).filter(key => key.startsWith(PREFIX) && key !== ownKey)
      } catch (e) {
        return
      }
      await Promise.all(keys.map(async (key) => {
        try {
          await ifClosed(key, () => {
            const text = store.getItem(key)
            store.removeItem(key)
            const items = text === null ? [] : readQueue(text, now())
            if (items.length > 0) add(items)
          })
        } catch (e) {
          // The page of this key is still open, or the browser cannot tell. Do not touch the key
        }
      }))
    }
  }
}
