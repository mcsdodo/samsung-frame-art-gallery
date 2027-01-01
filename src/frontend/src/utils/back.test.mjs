import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createBack } from './back.js'

// A browser history: go() is asynchronous and fires popstate, as in a browser
function setup({ state = null, url = '/?tab=local', place = 'local', entries, index } = {}) {
  const env = {
    entries: entries || [{ state, url }],
    index: index ?? 0,
    log: [],
    place,
    layers: [],
    back: null
  }
  const history = {
    get state() { return env.entries[env.index].state },
    pushState(s, _, u) {
      env.entries = [...env.entries.slice(0, env.index + 1), { state: s, url: u }]
      env.index++
    },
    replaceState(s, _, u) { env.entries[env.index] = { state: s, url: u } },
    go(n) {
      setTimeout(() => {
        if (env.index + n < 0 || env.index + n >= env.entries.length) {
          env.log.push('left the app')
          return
        }
        env.index += n
        env.back.onPopState(env.entries[env.index].state)
      })
    }
  }
  env.history = history
  env.wait = () => new Promise(r => setTimeout(r, 20))
  env.press = async (n = -1) => { history.go(n); await env.wait() }
  env.url = () => env.entries[env.index].url
  env.start = () => {
    env.back = createBack({
      history, url: env.url(), place: env.place,
      currentPlace: (id) => (id === 'met' ? 'museums' : id),
      onPlace: p => { env.place = p },
      onLayers: l => { env.layers = l }
    })
  }
  env.dialog = (name, options) =>
    env.back.open({ close: () => env.log.push(`close ${name}`), ...options })
  env.start()
  return env
}

test('Back closes the top dialog, then the selection, then goes to the place before', async () => {
  const e = setup()
  e.back.goTo('museums')
  await e.wait()
  e.dialog('preview')
  e.dialog('warning')
  // The selection is under the dialogs, also if it opened after them
  e.dialog('selection', { selection: true })
  await e.wait()
  assert.equal(e.index, 4)
  for (let i = 0; i < 4; i++) await e.press()
  assert.deepEqual(e.log, ['close warning', 'close preview', 'close selection'])
  assert.equal(e.place, 'local')
  assert.equal(e.index, 0)
  await e.press()
  assert.equal(e.log.at(-1), 'left the app')
})

test('a dialog that the page closes leaves no history entry', async () => {
  const e = setup()
  e.back.goTo('museums')
  await e.wait()
  for (let i = 0; i < 3; i++) {
    const close = e.dialog('preview')
    await e.wait()
    close()
    await e.wait()
  }
  assert.equal(e.index, 1)
  await e.press()
  assert.equal(e.place, 'local')
  assert.deepEqual(e.log, [])
})

test('two dialogs can close in the same tick', async () => {
  const e = setup()
  const a = e.dialog('a')
  const b = e.dialog('b')
  await e.wait()
  a()
  b()
  await e.wait()
  assert.equal(e.index, 0)
  assert.deepEqual(e.log, [])
})

test('a dialog replaces another one in the same tick and while go() is in progress', async () => {
  const e = setup()
  const a = e.dialog('a')
  await e.wait()
  a()
  const b = e.dialog('b')
  await e.wait()
  assert.equal(e.index, 1)
  b()
  await Promise.resolve() // go(-1) started, popstate did not come
  e.dialog('c')
  await e.wait()
  assert.equal(e.index, 1)
  assert.deepEqual(e.log, [])
  await e.press()
  assert.deepEqual(e.log, ['close c'])
  assert.equal(e.index, 0)
})

test('Back of the user during go() also counts', async () => {
  const e = setup()
  e.dialog('a')
  const b = e.dialog('b')
  await e.wait()
  b()
  await Promise.resolve()
  await e.press()
  assert.deepEqual(e.log, ['close a'])
  assert.equal(e.index, 0)
})

test('the selection of a hidden panel does not use a press', async () => {
  const e = setup()
  e.dialog('local', { selection: true, isVisible: () => e.place === 'local' })
  e.back.goTo('tv')
  await e.wait()
  await e.press()
  assert.equal(e.place, 'local')
  assert.deepEqual(e.log, [])
  await e.press()
  assert.deepEqual(e.log, ['close local'])
})

test('the URL parameters stay when a layer closes', async () => {
  const e = setup({ url: '/?tab=museums&medium=Paintings', place: 'museums' })
  const clear = e.dialog('selection', { selection: true })
  await e.wait()
  // A new search clears the selection
  e.back.setParams({ q: 'hokusai', medium: '' })
  clear()
  await e.wait()
  assert.equal(e.index, 0)
  assert.equal(e.url(), '/?tab=museums&q=hokusai')
  e.back.goTo('collections')
  await e.wait()
  assert.equal(e.url(), '/?tab=collections&q=hokusai')
  await e.press()
  assert.equal(e.url(), '/?tab=museums&q=hokusai')
})

test('a place can replace the current one', async () => {
  const e = setup({ url: '/' })
  assert.equal(e.url(), '/')
  e.back.goTo('museums', { replace: true })
  await e.wait()
  assert.equal(e.index, 0)
  assert.equal(e.url(), '/?tab=museums')
})

test('after a reload the places work, and the entries of closed dialogs go away', async () => {
  const e = setup()
  e.back.goTo('museums')
  e.dialog('selection', { selection: true })
  e.dialog('preview')
  await e.wait()
  assert.equal(e.index, 3)
  e.start() // reload: same history, new page
  await e.wait()
  assert.equal(e.index, 1)
  assert.equal(e.url(), '/?tab=museums')
  await e.press()
  assert.equal(e.place, 'local')
  assert.deepEqual(e.log, [])
})

test('an old history entry can have the old name of a place', async () => {
  const back = (places, depth) => ({ back: { places, depth } })
  const e = setup({
    entries: [
      { state: back(['met'], 0), url: '/?tab=met' },
      { state: back(['met', 'collections'], 1), url: '/?tab=collections' }
    ],
    index: 1, url: '/?tab=collections', place: 'collections'
  })
  await e.press()
  assert.equal(e.place, 'museums')
  assert.equal(e.url(), '/?tab=museums')
})

test('Forward to an entry of a closed dialog goes back', async () => {
  const e = setup()
  e.dialog('a')
  await e.wait()
  await e.press()
  await e.press(1)
  assert.equal(e.index, 0)
  assert.deepEqual(e.log, ['close a'])
})

test('the state of other code stays', async () => {
  const e = setup({ state: { other: 1 } })
  e.dialog('a')
  await e.wait()
  assert.equal(e.history.state.other, 1)
})
