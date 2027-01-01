// Background upload queue for all panels: one image for each request, automatic retries, and the
// state for UploadDock.vue. A panel adds its images, and the user continues to browse. The browser
// stores the queue (queueStorage.js), and the next page continues it.
import { reactive, computed } from 'vue'
import { localThumbnail, requestJson, jsonBody } from '../utils/api.js'
import { createQueueStorage } from './queueStorage.js'

// The waits before the automatic retries. The TV often recovers from a timeout within seconds
export const RETRY_DELAYS_MS = [3000, 8000]
export const MAX_TRIES = RETRY_DELAYS_MS.length + 1

const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms))

const NO_ANSWER =
  'No answer from the server. The image can be on the TV: refresh the TV list before you send it again'

// Sends one image. Returns { contentId, lowRes }, or { error, retry }.
// retry: the server is sure that a new try cannot put the image on the TV twice
export async function sendJob({ endpoint, body }, request = requestJson, wait = sleep) {
  try {
    const data = await request(endpoint, jsonBody('POST', body))
    const result = data?.results?.[0]
    if (!result) return { error: 'No image was uploaded', retry: false }
    if (!result.success) return { error: result.error || 'unknown error', retry: result.retry === true }
    return {
      contentId: result.content_id ?? result.result?.content_id ?? null,
      lowRes: result.low_res === true
    }
  } catch (e) {
    // The connection or a proxy can stop while the server still sends the image
    const lost = !e.status || e.status === 502 || e.status === 504
    // A page that closes also stops the request. Then the next image must not start
    if (lost) await wait(1000)
    return { error: lost ? NO_ANSWER : e.message, retry: false }
  }
}

const displayOnTv = (contentId) =>
  requestJson('/api/tv/artwork/current', jsonBody('POST', { content_id: contentId }))

export function createUploadQueue({
  send = sendJob,
  display = displayOnTv,
  wait = sleep,
  storage = { save: () => true, takeOver: async () => {} },
  now = Date.now
} = {}) {
  const state = reactive({ items: [] })
  const handlers = { finished: () => {}, displayFailed: () => {} }
  let nextId = 1
  let running = false

  const waitsForDisplay = ({ id, display, last, shown }) =>
    display && last.position !== shown && !state.items.some(i => i.batch.id === id && i.status === 'pending')

  // Call this after each change, and before an image goes out: the next page must know that
  // the image can be on the TV
  const save = () => {
    const open = state.items.some(i => i.status !== 'done' || waitsForDisplay(i.batch))
    if (!storage.save(open ? state.items : null)) state.items = [] // another page has these images now
  }

  const upload = async (item) => {
    item.error = ''
    for (;;) {
      item.status = 'uploading'
      item.attempt++
      save()
      if (!state.items.includes(item)) return
      const { contentId, lowRes, error, retry } = await send(item)
      if (!error) {
        item.status = 'done'
        item.lowRes = lowRes === true
        // A late image, after "Retry", does not replace a later one of its batch
        const { batch } = item
        if (contentId && item.position > batch.last.position) batch.last = { position: item.position, contentId }
        return
      }
      item.error = error
      const delay = RETRY_DELAYS_MS[item.attempt - 1]
      if (!retry || delay === undefined) {
        item.status = 'failed'
        return
      }
      item.status = 'retrying'
      save()
      await wait(delay)
    }
  }

  // After the last image of a batch: show the last one that arrived
  const showLast = async (batch) => {
    const { position, contentId } = batch.last
    try {
      await display(contentId)
    } catch (e) {
      handlers.displayFailed(e.message)
    }
    batch.shown = position
  }

  const run = async () => {
    if (running) return
    running = true
    try {
      for (;;) {
        const batch = state.items.map(i => i.batch).find(waitsForDisplay)
        const item = state.items.find(i => i.status === 'pending')
        if (batch) await showLast(batch)
        else if (item) await upload(item)
        else break
        save()
      }
    } finally {
      running = false
      handlers.finished()
    }
  }

  // jobs: [{ name, thumb, endpoint, body }], where body is the request for one image.
  // display: show the last image that arrived on the TV
  const enqueue = (jobs, { display: show = false } = {}) => {
    if (jobs.length === 0) return
    save() // if another page has the old images, they go before the new ones come
    if (!running) state.items = state.items.filter(i => i.status !== 'done')
    // last: the last image that arrived. shown: the position of the image that the TV shows
    const batch = { id: nextId, display: show, last: { position: -1 }, shown: -1 }
    jobs.forEach((job, position) => {
      // status: pending, uploading, retrying (waits for the next try), done or failed
      state.items.push({ ...job, id: nextId++, batch, position, status: 'pending', attempt: 0, error: '', time: now() })
    })
    save()
    run()
  }

  // Without an id: all failed images
  const retry = (id) => {
    save()
    for (const item of state.items) {
      if (item.status === 'failed' && (id === undefined || item.id === id)) {
        Object.assign(item, { status: 'pending', attempt: 0, error: '', time: now() })
      }
    }
    save()
    run()
  }

  const drop = (test) => {
    state.items = state.items.filter(i => !test(i))
    save()
  }

  // Continues the queues of pages that closed. Their images come before the images of this page
  const restore = () => storage.takeOver((items) => {
    const batches = new Map() // the items of a batch share one object again
    const old = items.map((item) => {
      if (!batches.has(item.batch.id)) batches.set(item.batch.id, { ...item.batch, id: nextId++ })
      return { ...item, id: nextId++, batch: batches.get(item.batch.id) }
    })
    state.items = [...old, ...state.items]
    save()
    run()
  })

  const counts = computed(() => {
    const counts = { pending: 0, active: 0, done: 0, failed: 0, total: state.items.length }
    for (const { status } of state.items) counts[status in counts ? status : 'active']++
    return counts
  })

  return {
    state,
    counts,
    enqueue,
    restore,
    retry,
    remove: (id) => drop(i => i.id === id && i.status === 'pending'),
    // The image that is in progress continues
    cancelPending: () => drop(i => i.status === 'pending'),
    clearFinished: () => drop(i => i.status === 'done' || i.status === 'failed'),
    // finished(): the queue is empty. displayFailed(message): the image arrived, but the TV does not show it
    listen: (next) => Object.assign(handlers, next)
  }
}

export const uploadQueue = createUploadQueue({ storage: createQueueStorage() })

// item: an item of ImageGrid.vue. cutout: null for the start cutout. The job copies it, so that a later
// change does not apply to it
export const pictureJob = ({ path, name, source, object_id, title, thumbnail }, cutout = null) => {
  const local = object_id === undefined
  return {
    name: title || name || String(local ? path : object_id),
    thumb: thumbnail || localThumbnail(path),
    endpoint: local ? '/api/tv/upload' : `/api/museums/${source}/upload`,
    body: { items: [{ ...(local ? { path } : { object_id }), cutout: cutout && { ...cutout } }] }
  }
}
