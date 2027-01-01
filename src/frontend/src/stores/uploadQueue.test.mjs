import test from 'node:test'
import assert from 'node:assert/strict'
import { createUploadQueue, sendJob, localJob, metJob, RETRY_DELAYS_MS, MAX_TRIES } from './uploadQueue.js'

// answers: name -> list of results, one for each try. Without an entry, the image arrives
function setup(answers = {}, { display } = {}) {
  const log = { sent: [], waits: [], shown: [], failed: [], finished: 0 }
  let done
  const queue = createUploadQueue({
    send: async (job) => {
      log.sent.push(job.name)
      await null
      const next = answers[job.name]?.shift()
      return (typeof next === 'function' ? await next() : next) ?? { contentId: `id-${job.name}` }
    },
    wait: async (ms) => { log.waits.push(ms) },
    display: async (id) => { log.shown.push(id); if (display) await display(id) }
  })
  queue.listen({
    finished: () => { log.finished++; done?.() },
    displayFailed: (message) => log.failed.push(message)
  })
  const finish = (action) => new Promise(resolve => { done = resolve; action() })
  const add = (names, options) => finish(() => queue.enqueue(names.map(name => ({ name })), options))
  const statuses = () => queue.state.items.map(i => `${i.name} ${i.status}`)
  return { queue, log, finish, add, statuses }
}
const SAFE = { error: 'The TV did not answer', retry: true }
const UNSURE = { error: 'The TV did not confirm the image', retry: false }

test('the images go one after the other, and the end comes once', async () => {
  const { queue, log, add } = setup()
  await add(['a', 'b', 'c'])
  assert.deepEqual(log, { sent: ['a', 'b', 'c'], waits: [], shown: [], failed: [], finished: 1 })
  assert.deepEqual(queue.counts.value, { pending: 0, active: 0, done: 3, failed: 0, total: 3 })
})

test('only one request is in progress, also if the user adds more', async () => {
  let open = 0, most = 0
  const queue = createUploadQueue({
    send: async () => {
      most = Math.max(most, ++open)
      await new Promise(resolve => setTimeout(resolve, 2))
      open--
      return { contentId: 'x' }
    }
  })
  await new Promise(resolve => {
    queue.listen({ finished: resolve })
    queue.enqueue([{ name: 'a' }, { name: 'b' }])
    queue.enqueue([{ name: 'c' }])
    assert.deepEqual(queue.counts.value, { pending: 2, active: 1, done: 0, failed: 0, total: 3 })
  })
  assert.equal(most, 1)
  assert.equal(queue.counts.value.done, 3)
})

test('two automatic retries, then it fails and the next image continues', async () => {
  const { queue, log, add, statuses } = setup({ a: [SAFE, SAFE, SAFE, SAFE], b: [SAFE] })
  await add(['a', 'b'])
  assert.equal(MAX_TRIES, 3)
  assert.deepEqual(log.sent, ['a', 'a', 'a', 'b', 'b'])
  assert.deepEqual(log.waits, [...RETRY_DELAYS_MS, RETRY_DELAYS_MS[0]])
  assert.deepEqual(statuses(), ['a failed', 'b done'])
  assert.equal(queue.state.items[0].error, SAFE.error)
  assert.equal(queue.state.items[1].attempt, 2)
})

test('no automatic retry if the TV did not confirm the image', async () => {
  const { log, add, statuses } = setup({ a: [UNSURE], b: [SAFE, UNSURE] })
  await add(['a', 'b'])
  assert.deepEqual(log.sent, ['a', 'b', 'b'])
  assert.deepEqual(statuses(), ['a failed', 'b failed'])
  assert.equal(log.finished, 1) // the TV list must refresh: the image can be there
})

test('"Retry" sends one image, and "Retry failed" all of them', async () => {
  const { queue, log, add, finish, statuses } = setup({ a: [UNSURE], b: [UNSURE, UNSURE], c: [UNSURE] })
  await add(['a', 'b', 'c', 'd'])
  log.sent.length = 0
  await finish(() => queue.retry(queue.state.items[1].id))
  assert.deepEqual(log.sent, ['b'])
  await finish(() => queue.retry())
  assert.deepEqual(log.sent, ['b', 'a', 'b', 'c'])
  assert.deepEqual(statuses(), ['a done', 'b done', 'c done', 'd done'])
})

test('a retry by the user gets its automatic retries again', async () => {
  const { queue, log, add, finish } = setup({ a: [SAFE, SAFE, SAFE, SAFE, SAFE] })
  await add(['a'])
  await finish(() => queue.retry())
  assert.equal(log.sent.length, 6)
  assert.equal(queue.counts.value.done, 1)
})

test('"Upload & Display" shows the last image, one time', async () => {
  const { log, add } = setup()
  await add(['a', 'b', 'c'], { display: true })
  assert.deepEqual(log.shown, ['id-c'])
  await add(['d'])
  assert.deepEqual(log.shown, ['id-c'])
})

test('it shows the last image that arrived if a later one failed', async () => {
  const { queue, log, add, finish } = setup({ a: [UNSURE], c: [SAFE, SAFE, SAFE, UNSURE] })
  await add(['a', 'b', 'c'], { display: true })
  assert.deepEqual(log.shown, ['id-b'])
  // An earlier image that arrives later does not replace it. A later one does
  await finish(() => queue.retry(queue.state.items[0].id))
  assert.deepEqual(log.shown, ['id-b'])
  await finish(() => queue.retry()) // c fails again
  assert.deepEqual(log.shown, ['id-b'])
  await finish(() => queue.retry())
  assert.deepEqual(log.shown, ['id-b', 'id-c'])
})

test('no image arrived: nothing to show', async () => {
  const { log, add } = setup({ a: [UNSURE] })
  await add(['a'], { display: true })
  assert.deepEqual(log.shown, [])
})

test('a display error does not send the image again', async () => {
  const { log, add, statuses } = setup({}, { display: async () => { throw new Error('busy') } })
  await add(['a'], { display: true })
  assert.deepEqual([log.sent, log.failed, statuses(), log.finished], [['a'], ['busy'], ['a done'], 1])
})

test('"Cancel queued" and "Remove" take away only images that did not start', async () => {
  const { queue, log, finish, statuses } = setup()
  await finish(() => {
    queue.enqueue(['a', 'b', 'c', 'd'].map(name => ({ name })), { display: true })
    queue.remove(queue.state.items[0].id) // in progress
    queue.remove(queue.state.items[1].id)
    assert.deepEqual(statuses(), ['a uploading', 'c pending', 'd pending'])
    queue.cancelPending()
  })
  assert.deepEqual(log.sent, ['a'])
  assert.deepEqual(log.shown, ['id-a']) // it is now the last image
  queue.clearFinished()
  assert.deepEqual(statuses(), [])
})

test('a new batch removes the old images that are done, not the failed ones', async () => {
  const { add, statuses } = setup({ a: [UNSURE] })
  await add(['a', 'b'])
  await add(['c'])
  assert.deepEqual(statuses(), ['a failed', 'c done'])
})

test('sendJob reads both endpoints', async () => {
  const reply = (result) => async () => ({ results: [result] })
  const calls = []
  const job = { endpoint: '/x', body: { paths: ['a'] }, status: 'uploading' }
  assert.deepEqual(await sendJob(job, async (...a) => { calls.push(a); return { results: [{ success: true, result: { content_id: 'L' } }] } }), { contentId: 'L' })
  assert.equal(calls[0][0], '/x')
  assert.equal(calls[0][1].body, '{"paths":["a"]}')
  assert.deepEqual(await sendJob(job, reply({ success: true, content_id: 'M' })), { contentId: 'M' })
  assert.deepEqual(await sendJob(job, reply({ success: false, error: 'off', retry: true })), { error: 'off', retry: true })
  assert.deepEqual(await sendJob(job, reply({ success: false, error: 'not found' })), { error: 'not found', retry: false })
  assert.equal((await sendJob(job, async () => null)).error, 'No image was uploaded')
})

test('sendJob: a lost connection is not safe to repeat', async () => {
  const fail = (error) => async () => { throw error }
  const http = (status) => Object.assign(new Error(`e${status}`), { status })
  for (const error of [new TypeError('Failed to fetch'), http(504), http(502)]) {
    const result = await sendJob({}, fail(error))
    assert.match(result.error, /can be on the TV/)
    assert.equal(result.retry, false)
  }
  assert.deepEqual(await sendJob({}, fail(http(503))), { error: 'e503', retry: false })
})

test('the jobs have one image, and a copy of the settings', () => {
  const settings = { crop_percent: 5, matte_percent: 10 }
  const local = localJob({ path: 'a b/c.jpg', name: 'c.jpg' }, settings)
  const met = metJob({ object_id: 7, title: '', thumbnail: '/t' }, settings)
  settings.crop_percent = 50
  assert.deepEqual(local, {
    name: 'c.jpg', thumb: '/api/images/a%20b%2Fc.jpg/thumbnail', endpoint: '/api/tv/upload',
    body: { paths: ['a b/c.jpg'], crop_percent: 5, matte_percent: 10 }
  })
  assert.deepEqual(met, {
    name: '7', thumb: '/t', endpoint: '/api/met/upload', body: { object_ids: [7], crop_percent: 5, matte_percent: 10 }
  })
})

test('the browser warns only while the queue works', async () => {
  const { queue, add } = setup({ bad: [UNSURE] })
  const warned = () => {
    const event = { prevented: false, preventDefault() { this.prevented = true } }
    queue.warnBeforeUnload(event)
    return event.prevented && event.returnValue === true
  }
  assert.equal(warned(), false)
  const end = add(['bad', 'a'])
  assert.equal(warned(), true)
  await end
  assert.equal(warned(), false) // a failed image does not count
})
