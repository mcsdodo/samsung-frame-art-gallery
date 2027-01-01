import { test } from 'node:test'
import assert from 'node:assert/strict'
import { installWay, shouldOffer } from './install.js'

const ANDROID = 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/139.0.0.0 Mobile Safari/537.36'
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1'
const PC = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/139.0.0.0 Safari/537.36'

test('Android needs the event of the browser, an iPhone shows the steps', () => {
  const way = (userAgent, hasPrompt, standalone = false) => installWay({ userAgent, hasPrompt, standalone })
  assert.equal(way(ANDROID, true), 'prompt')
  assert.equal(way(ANDROID, false), null)
  assert.equal(way(IPHONE, false), 'steps')
  assert.equal(way(PC, true), null)
  assert.equal(way(ANDROID, true, true), null)
  assert.equal(way(IPHONE, false, true), null)
})

test('the offer waits for the TV check and for each dialog, and comes one time', () => {
  const ok = { way: 'steps', isPhone: true, answered: false, tvChecked: true, dialogOpen: false }
  assert.equal(shouldOffer(ok), true)
  assert.equal(shouldOffer({ ...ok, way: null }), false)
  assert.equal(shouldOffer({ ...ok, isPhone: false }), false)
  assert.equal(shouldOffer({ ...ok, answered: true }), false)
  assert.equal(shouldOffer({ ...ok, tvChecked: false }), false)
  assert.equal(shouldOffer({ ...ok, dialogOpen: true }), false)
})
