import test from 'node:test'
import assert from 'node:assert/strict'
import { filtersFor, readUrl, urlParams } from './metFilters.js'

const START = { medium: 'Paintings', highlights: true }
const NONE = { medium: '', highlights: false }
const untouched = { medium: false, highlights: false }

const reload = (...state) => {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(urlParams(...state))) if (value) params.set(key, value)
  return readUrl(`?${params}`)
}

test('the start page has the default filters', () => {
  assert.deepEqual(readUrl('?tab=met'), { q: '', department: null, filters: START, userSet: untouched })
})

test('a search removes the default filters, and no search brings them back', () => {
  assert.deepEqual(filtersFor('hokusai', START, untouched), NONE)
  assert.deepEqual(filtersFor('', NONE, untouched), START)
})

test('a filter of the user stays', () => {
  const prints = { medium: 'Prints', highlights: true }
  assert.deepEqual(filtersFor('hokusai', prints, { medium: true, highlights: false }), { medium: 'Prints', highlights: false })
  assert.deepEqual(filtersFor('monet', START, { medium: true, highlights: true }), START)
})

test('a reload keeps the filters, and knows which ones the user set', () => {
  assert.deepEqual(reload('hokusai', null, NONE), { q: 'hokusai', department: null, filters: NONE, userSet: untouched })
  assert.deepEqual(reload('hokusai', 11, START), {
    q: 'hokusai', department: 11, filters: START, userSet: { medium: true, highlights: true }
  })
  assert.deepEqual(reload('', null, NONE), {
    q: '', department: null, filters: NONE, userSet: { medium: true, highlights: true }
  })
})

test('an address from before this change shows the same filters', () => {
  assert.deepEqual(readUrl('?q=wave&medium=Prints&highlights=false').filters, { medium: 'Prints', highlights: false })
  assert.deepEqual(readUrl('?q=wave&medium=Paintings').filters, START)
})
