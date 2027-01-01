// Background upload queue for all panels: one image for each request, automatic retries, and the
// state for UploadDock.vue. A panel adds its images, and the user continues to browse.
import { reactive, computed } from 'vue'
import { requestJson, jsonBody } from '../utils/api.js'

// The waits before the automatic retries. The TV often recovers from a timeout within seconds
export const RETRY_DELAYS_MS = [3000, 8000]
export const MAX_TRIES = RETRY_DELAYS_MS.length + 1

const NO_ANSWER =
  'No answer from the server. The image can be on the TV: refresh the TV list before you send it again'

// Sends one image. Returns { contentId }, or { error, retry }.
// retry: the server is sure that a new try cannot put the image on the TV twice
export async function sendJob({ endpoint, body }, request = requestJson) {
  try {
    const data = await request(endpoint, jsonBody('POST', body))
    const result = data?.results?.[0]
    if (!result) return { error: 'No image was uploaded', retry: false }
    if (!result.success) return { error: result.error || 'unknown error', retry: result.retry === true }
    return { contentId: result.content_id ?? result.result?.content_id ?? null }
  } catch (e) {
    // The connection or a proxy can stop while the server still sends the image
    const lost = !e.status || e.status === 502 || e.status === 504
    return { error: lost ? NO_ANSWER : e.message, retry: false }
  }
}

const displayOnTv = (contentId) =>
  requestJson('/api/tv/artwork/current', jsonBody('POST', { content_id: contentId }))

export function createUploadQueue({
  send = sendJob,
  display = displayOnTv,
  wait = (ms) => new Promise(resolve => setTimeout(resolve, ms))
} = {}) {
  const state = reactive({ items: [] })
  const handlers = { finished: () => {}, displayFailed: () => {} }
  let nextId = 1
  let running = false

  const upload = async (item) => {
    item.status = 'uploading'
    item.error = ''
    for (;;) {
      item.attempt++
      const { contentId, error, retry } = await send(item)
      if (!error) {
        item.status = 'done'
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
      await wait(delay)
      item.status = 'uploading'
    }
  }

  // After the last image of a batch: show the last one that arrived
  const showLast = async (batch) => {
    if (!batch.display || batch.last === batch.shown) return
    if (state.items.some(i => i.batch.id === batch.id && i.status === 'pending')) return
    batch.shown = batch.last
    try {
      await display(batch.last.contentId)
    } catch (e) {
      handlers.displayFailed(e.message)
    }
  }

  const run = async () => {
    if (running) return
    running = true
    try {
      let item
      while ((item = state.items.find(i => i.status === 'pending'))) {
        await upload(item)
        await showLast(item.batch)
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
    if (!running) state.items = state.items.filter(i => i.status !== 'done')
    const nothing = { position: -1 }
    const batch = { id: nextId, display: show, last: nothing, shown: nothing }
    jobs.forEach((job, position) => {
      // status: pending, uploading, retrying (waits for the next try), done or failed
      state.items.push({ ...job, id: nextId++, batch, position, status: 'pending', attempt: 0, error: '' })
    })
    run()
  }

  // Without an id: all failed images
  const retry = (id) => {
    for (const item of state.items) {
      if (item.status === 'failed' && (id === undefined || item.id === id)) {
        Object.assign(item, { status: 'pending', attempt: 0, error: '' })
      }
    }
    run()
  }

  const drop = (test) => { state.items = state.items.filter(i => !test(i)) }

  const counts = computed(() => {
    const counts = { pending: 0, active: 0, done: 0, failed: 0, total: state.items.length }
    for (const { status } of state.items) counts[status in counts ? status : 'active']++
    return counts
  })

  return {
    state,
    counts,
    // For "beforeunload": the browser asks the user before it closes a page that still uploads
    warnBeforeUnload: (event) => {
      if (counts.value.pending + counts.value.active === 0) return
      event.preventDefault()
      event.returnValue = true // older browsers
    },
    enqueue,
    retry,
    remove: (id) => drop(i => i.id === id && i.status === 'pending'),
    // The image that is in progress continues
    cancelPending: () => drop(i => i.status === 'pending'),
    clearFinished: () => drop(i => i.status === 'done' || i.status === 'failed'),
    // finished(): the queue is empty. displayFailed(message): the image arrived, but the TV does not show it
    listen: (next) => Object.assign(handlers, next)
  }
}

export const uploadQueue = createUploadQueue()

// The jobs copy the settings, so that a later change does not apply to them
export const localJob = ({ path, name }, settings) => ({
  name: name || path,
  thumb: `/api/images/${encodeURIComponent(path)}/thumbnail`,
  endpoint: '/api/tv/upload',
  body: { paths: [path], ...settings }
})

export const metJob = ({ object_id, title, thumbnail }, settings) => ({
  name: title || String(object_id),
  thumb: thumbnail,
  endpoint: '/api/met/upload',
  body: { object_ids: [object_id], ...settings }
})
