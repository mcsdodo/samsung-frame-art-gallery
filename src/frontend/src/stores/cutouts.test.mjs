import test from 'node:test'
import assert from 'node:assert/strict'
import { createCutouts } from './cutouts.js'

const fake = (text) => {
  const data = { cutouts: text }
  return { data, storage: () => ({ getItem: (key) => data[key] ?? null, setItem: (key, value) => { data[key] = value } }) }
}
const A = { x: 0.1, y: 0.2, w: 0.5 }
const B = { x: -0.1, y: 0, w: 1.2 }

test('the next page has the cutouts', () => {
  const browser = fake()
  createCutouts(browser).save([['local:a.jpg', A], ['met:7', { ...B, x: -0.12345678901 }]])
  const next = createCutouts(browser)
  assert.deepEqual(next.get('local:a.jpg'), A)
  assert.deepEqual(next.get('met:7'), { ...B, x: -0.1234568 })
  assert.equal(next.get('cleveland:7'), null)
  next.save([['met:7', null]])
  assert.deepEqual([next.has('met:7'), createCutouts(browser).has('met:7')], [false, false])
})

test('two pages do not remove the cutouts of each other', () => {
  const browser = fake()
  const one = createCutouts(browser), two = createCutouts(browser)
  one.save([['a', A]])
  two.save([['b', B]])
  assert.deepEqual([two.get('a'), createCutouts(browser).get('b')], [A, B])
})

test('it keeps the last 500', () => {
  const browser = fake()
  const cutouts = createCutouts(browser)
  cutouts.save(Array.from({ length: 500 }, (_, i) => [`p${i}`, A]))
  cutouts.save([['p0', B]]) // now the newest one
  cutouts.save([['new', A]])
  const next = createCutouts(browser)
  assert.deepEqual([next.has('p0'), next.has('p1'), next.has('p2'), next.has('new')], [true, false, true, true])
  assert.equal(JSON.parse(browser.data.cutouts).length, 500)
})

test('more than 500 stay until the page closes', () => {
  const browser = fake()
  const cutouts = createCutouts(browser)
  cutouts.save(Array.from({ length: 700 }, (_, i) => [`p${i}`, A]))
  cutouts.save([['new', B], ['p1', null]])
  assert.deepEqual([cutouts.get('p0'), cutouts.get('p1'), cutouts.get('p699'), cutouts.get('new')], [A, null, A, B])
  const next = createCutouts(browser)
  assert.deepEqual([next.has('p0'), next.has('p201'), next.has('new')], [false, true, true])
  assert.equal(JSON.parse(browser.data.cutouts).length, 500)
})

test('wrong data does not count', () => {
  for (const text of ['{x', '{}', 'null', '[1, null]']) {
    const cutouts = createCutouts(fake(text))
    cutouts.save([['a', A]])
    assert.deepEqual(cutouts.get('a'), A, text)
  }
  const cutouts = createCutouts(fake('[["a",1,2,null],["b",0,0,0],["c",0,0,1]]'))
  assert.deepEqual(['a', 'b', 'c'].map(cutouts.has), [false, false, true])
  cutouts.save([['d', { x: NaN, y: 0, w: 1 }]])
  assert.equal(cutouts.has('d'), false)
})

test('a browser that blocks the storage keeps them until the page closes', () => {
  const cutouts = createCutouts({ storage: () => { throw new Error('SecurityError') } })
  cutouts.save([['a', A]])
  cutouts.save([['b', B]])
  assert.deepEqual([cutouts.get('a'), cutouts.get('b')], [A, B])
})
