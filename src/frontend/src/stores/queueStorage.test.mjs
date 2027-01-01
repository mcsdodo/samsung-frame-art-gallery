import test from 'node:test'
import assert from 'node:assert/strict'
import { createQueueStorage, readQueue } from './queueStorage.js'
import { createUploadQueue, pictureJob } from './uploadQueue.js'

const NOW = 1_800_000_000_000
const HOUR = 60 * 60 * 1000
const tick = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms))

// The entries are own properties, as in the browser
class FakeStorage {
  getItem(key) { return this[key] ?? null }
  setItem(key, value) { this[key] = String(value) }
  removeItem(key) { delete this[key] }
}

// One browser. Each open() is a page, and close() ends it in the middle of its work
function browser({ withLocks = true } = {}) {
  const store = new FakeStorage()
  const held = new Map() // name -> Promise that ends when the lock is free
  const pages = []
  const open = (id, { send, frozen = false } = {}) => {
    const page = { sent: [], shown: [], closed: false, frozen, free: [], channels: [] }
    const locks = withLocks && {
      request: async (name, options, callback = options) => {
        let aborted = false
        options.signal?.addEventListener('abort', () => { aborted = true })
        while (held.has(name)) {
          await tick(1)
          if (aborted || page.closed) throw new Error('AbortError')
        }
        held.set(name, page)
        page.free.push(() => { if (held.get(name) === page) held.delete(name) })
        try { await callback() } finally { if (held.get(name) === page) held.delete(name) }
      }
    }
    const openChannel = () => {
      const channel = {
        postMessage: (data) => pages.filter(p => p !== page && !p.closed && !p.frozen)
          .forEach(p => p.channels.forEach(c => setTimeout(() => !p.frozen && c.onmessage({ data }))))
      }
      page.channels.push(channel)
      return channel
    }
    const storage = createQueueStorage({
      storage: () => {
        if (page.closed) throw new Error('closed')
        return store
      },
      locks: locks || null, openChannel, id, now: () => NOW, lockWait: 20, answerWait: 20
    })
    page.queue = createUploadQueue({
      storage,
      now: () => NOW,
      wait: async () => {},
      send: async (job) => {
        page.sent.push(job.name)
        await tick()
        const result = await send?.(job.name)
        // The program of a closed page never continues
        if (page.closed) await new Promise(() => {})
        return result ?? { contentId: `id-${job.name}` }
      },
      display: async (contentId) => { page.shown.push(contentId) }
    })
    page.add = (names, options) => page.queue.enqueue(
      names.map(name => ({ name, thumb: '/t', endpoint: '/api/tv/upload', body: { paths: [name] } })), options)
    page.statuses = () => page.queue.state.items.map(i => `${i.name} ${i.status}`)
    page.close = () => { page.closed = true; page.free.forEach(free => free()) }
    pages.push(page)
    return page
  }
  return { store, open }
}
const never = () => new Promise(() => {})
const stopAt = (name) => (job) => job === name ? never() : undefined

for (const withLocks of [true, false]) {
  const how = withLocks ? 'Web Locks' : 'no Web Locks'

  test(`${how}: the next page continues, and does not send the interrupted image again`, async () => {
    const { store, open } = browser({ withLocks })
    const a = open('a', { send: stopAt('2') })
    a.add(['1', '2', '3', '4'], { display: true })
    await tick(20)
    a.close()
    assert.deepEqual(a.sent, ['1', '2'])

    const b = open('b')
    await b.queue.restore()
    await tick(20)
    assert.deepEqual(b.sent, ['3', '4'])
    assert.deepEqual(b.statuses(), ['1 done', '2 failed', '3 done', '4 done'])
    assert.match(b.queue.state.items[1].error, /can be on the TV/)
    assert.deepEqual(b.shown, ['id-4'])
    assert.deepEqual(Object.keys(store), ['uploadQueue:b']) // the failed image stays

    b.close()
    const c = open('c')
    await c.queue.restore()
    await tick(20)
    assert.deepEqual([c.sent, c.shown, c.statuses().length], [[], [], 4]) // nothing shows again
    c.queue.retry()
    await tick(20)
    assert.deepEqual([c.sent, c.shown], [['2'], []]) // a later image of the batch is on the TV
    assert.deepEqual(Object.keys(store), [])
  })

  test(`${how}: two open pages do not send the same image`, async () => {
    const { open } = browser({ withLocks })
    const a = open('a', { send: () => tick(30) })
    a.add(['1', '2', '3'])
    await tick(5)
    const b = open('b')
    await b.queue.restore()
    assert.deepEqual(b.statuses(), [])
    await tick(120)
    assert.deepEqual([a.sent, b.sent], [['1', '2', '3'], []])
  })

  test(`${how}: of two pages that open at the same time, one continues`, async () => {
    for (const ids of [['b', 'c'], ['c', 'b']]) {
      const { open } = browser({ withLocks })
      const a = open('a', { send: never })
      a.add(['1', '2', '3'])
      await tick(5)
      a.close()
      const next = ids.map(id => open(id))
      await Promise.all(next.map(p => p.queue.restore()))
      await tick(20)
      assert.deepEqual(next.flatMap(p => p.sent), ['2', '3'])
      assert.deepEqual(next.map(p => p.statuses().length).sort(), [0, 3])
    }
  })
}

test('a page that slept stops if another page has its queue, and its new images still go out', async () => {
  const { open } = browser({ withLocks: false })
  let wake
  const a = open('a', { send: (name) => name === '1' ? new Promise(resolve => { wake = resolve }) : undefined })
  a.add(['1', '2', '3'], { display: true })
  await tick(5)
  a.frozen = true
  const b = open('b')
  await b.queue.restore()
  await tick(20)
  assert.deepEqual(b.sent, ['2', '3'])
  a.frozen = false
  wake()
  await tick(20)
  assert.deepEqual([a.sent, a.shown, a.statuses()], [['1'], [], []])
  a.add(['9'])
  await tick(20)
  assert.deepEqual(a.sent, ['1', '9'])
})

test('"Upload & Display": the page closed during the last image', async () => {
  const { open } = browser()
  const a = open('a', { send: stopAt('2') })
  a.add(['1', '2'], { display: true })
  await tick(20)
  assert.deepEqual(a.shown, [])
  a.close()
  const b = open('b')
  await b.queue.restore()
  await tick(20)
  assert.deepEqual([b.sent, b.shown], [[], ['id-1']])
})

test('an image that waits for an automatic retry continues', async () => {
  const { open } = browser()
  const a = open('a', { send: () => ({ error: 'off', retry: true }) })
  a.queue.state.items.push({ // the wait of the fake is 0, so make the state by hand
    name: '1', thumb: '', endpoint: '/api/met/upload', body: { object_ids: [1] }, id: 1, position: 0,
    status: 'retrying', attempt: 1, error: 'off', time: NOW,
    batch: { id: 1, display: false, last: { position: -1 }, shown: -1 }
  })
  a.queue.cancelPending() // removes nothing, and saves
  a.close()
  const b = open('b')
  await b.queue.restore()
  await tick(20)
  assert.deepEqual([b.sent, b.statuses()], [['1'], ['1 done']])
})

test('the queue can have images of each source, and of the address before there were more museums', () => {
  const item = (endpoint) => ({
    name: '1', thumb: '', endpoint, body: { object_ids: [1] }, id: 1, position: 0, status: 'pending', attempt: 0,
    error: '', time: NOW, batch: { id: 1, display: false, last: { position: -1 }, shown: -1 }
  })
  const jobs = ['met', 'cleveland', 'commons'].map(source => pictureJob({ source, object_id: 1, thumbnail: '/t' }))
  const items = [...jobs.map(j => j.endpoint), '/api/tv/upload', '/api/met/upload'].map(item)
  assert.equal(readQueue(JSON.stringify(items), NOW).length, 5)
  assert.equal(readQueue(JSON.stringify([item('/api/museums/louvre/upload')]), NOW).length, 0)
})

test('the storage is empty after the last image, or after the user closes the progress', async () => {
  const { store, open } = browser()
  const a = open('a', { send: (name) => name === 'bad' ? { error: 'x', retry: false } : undefined })
  a.add(['1', 'bad'])
  assert.equal(JSON.parse(store['uploadQueue:a'])[0].status, 'uploading') // before the request goes out
  await tick(20)
  assert.equal(Object.keys(store).length, 1)
  a.queue.clearFinished()
  assert.deepEqual(Object.keys(store), [])
  a.add(['2'])
  await tick(20)
  assert.deepEqual([a.sent, Object.keys(store)], [['1', 'bad', '2'], []])
})

test('data that is old or not readable goes', async () => {
  const item = {
    name: '1', thumb: '', endpoint: '/api/tv/upload', body: { paths: ['1'] }, id: 1, position: 0,
    status: 'pending', attempt: 0, error: '', time: NOW - 23 * HOUR,
    batch: { id: 1, display: false, last: { position: -1 }, shown: -1 }
  }
  const read = (...items) => readQueue(JSON.stringify(items), NOW).length
  assert.equal(read(item), 1)
  assert.equal(read(item, { ...item, time: NOW - 25 * HOUR }), 1)
  assert.equal(read({ ...item, time: NOW + 25 * HOUR }), 0) // the clock was wrong
  assert.equal(read(item, { ...item, endpoint: '/api/tv/artwork' }), 0)
  assert.equal(read({ ...item, status: 'new' }), 0)
  assert.equal(read({ ...item, batch: undefined }), 0)
  assert.equal(read(null), 0)
  for (const text of ['', '{', 'null', '{}', '7']) assert.deepEqual(readQueue(text, NOW), [])

  const { store, open } = browser()
  store['uploadQueue:x'] = '{'
  store.other = 'stays'
  await open('b').queue.restore()
  assert.deepEqual(Object.keys(store), ['other'])
})

test('without a storage, or with a full one, the queue works until the page closes', async () => {
  const full = new FakeStorage()
  const limit = { space: 1 }
  full.setItem = function (key, value) {
    if (limit.space-- <= 0) throw new Error('QuotaExceededError')
    FakeStorage.prototype.setItem.call(this, key, value)
  }
  Object.defineProperty(full, 'setItem', { enumerable: false })
  for (const storage of [() => { throw new Error('SecurityError') }, () => full]) {
    const sent = []
    const queue = createUploadQueue({
      storage: createQueueStorage({ storage, locks: null, openChannel: () => { throw new Error('none') } }),
      send: async ({ name }) => { sent.push(name); return { contentId: name } }
    })
    await queue.restore()
    queue.enqueue([{ name: '1' }, { name: '2' }])
    await tick(5)
    assert.deepEqual([sent, queue.counts.value.done], [['1', '2'], 2])
  }
  assert.deepEqual(Object.keys(full), []) // no old text that a later page could send
})
