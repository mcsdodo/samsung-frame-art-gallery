import test from 'node:test'
import assert from 'node:assert/strict'
import {
  currentSearch, filtersFor, pictureKey, readFilters, readUrl, searchUrl, toGridItem, urlParams
} from './museums.js'

const MET = { medium: 'Paintings', department: null, highlights: true }
const MET_NONE = { medium: '', department: null, highlights: false }
const MET_UNTOUCHED = { medium: false, department: false, highlights: false }
const CLEVELAND = { type: 'Painting', highlights: true }
const CLEVELAND_NONE = { type: '', highlights: false }
const CLEVELAND_UNTOUCHED = { type: false, highlights: false }

const reload = (source, q, filters) => {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(urlParams(source, q, filters))) if (value) params.set(key, value)
  return { ...readUrl(`?${params}`), ...readFilters(`?${params}`, source) }
}

test('the start page of each museum has its own filters', () => {
  assert.deepEqual(readFilters('?tab=museums', 'met'), { filters: MET, userSet: MET_UNTOUCHED })
  assert.deepEqual(readFilters('', 'cleveland'), { filters: CLEVELAND, userSet: CLEVELAND_UNTOUCHED })
  assert.deepEqual(readFilters('', 'commons'), { filters: {}, userSet: {} })
})

test('a search removes the default filters, and no search brings them back', () => {
  assert.deepEqual(filtersFor('met', 'hokusai', MET, MET_UNTOUCHED), MET_NONE)
  assert.deepEqual(filtersFor('met', '', MET_NONE, MET_UNTOUCHED), MET)
  assert.deepEqual(filtersFor('cleveland', 'hokusai', CLEVELAND, CLEVELAND_UNTOUCHED), CLEVELAND_NONE)
  assert.deepEqual(filtersFor('cleveland', '', CLEVELAND_NONE, CLEVELAND_UNTOUCHED), CLEVELAND)
  assert.deepEqual(filtersFor('commons', 'hokusai', {}, {}), {})
})

test('a filter of the user stays', () => {
  const prints = { medium: 'Prints', department: 11, highlights: true }
  assert.deepEqual(
    filtersFor('met', 'hokusai', prints, { medium: true, department: true, highlights: false }),
    { medium: 'Prints', department: 11, highlights: false }
  )
  assert.deepEqual(filtersFor('cleveland', 'monet', CLEVELAND, { type: true, highlights: true }), CLEVELAND)
})

test('a reload keeps the museum and the filters, and knows which ones the user set', () => {
  assert.deepEqual(reload('met', 'hokusai', MET_NONE), {
    source: 'met', q: 'hokusai', filters: MET_NONE, userSet: MET_UNTOUCHED
  })
  const own = { ...MET, department: 11 }
  assert.deepEqual(reload('met', 'hokusai', own), {
    source: 'met', q: 'hokusai', filters: own, userSet: { medium: true, department: true, highlights: true }
  })
  assert.deepEqual(reload('cleveland', '', CLEVELAND_NONE), {
    source: 'cleveland', q: '', filters: CLEVELAND_NONE, userSet: { type: true, highlights: true }
  })
  assert.deepEqual(reload('commons', 'monet', {}), { source: 'commons', q: 'monet', filters: {}, userSet: {} })
})

test('another museum removes the filters of the last one from the address', () => {
  const met = urlParams('met', '', MET_NONE)
  const commons = { ...met, ...urlParams('commons', '', {}) }
  assert.deepEqual(Object.entries(commons).filter(([, value]) => value), [['museum', 'commons']])
})

test('an address from before this change opens The Met with the same filters', () => {
  const search = currentSearch('?tab=met&q=wave&medium=Prints&highlights=false')
  assert.equal(search, '?tab=museums&q=wave&medium=Prints&highlights=false&museum=met')
  assert.deepEqual(readUrl(search), { source: 'met', q: 'wave' })
  assert.deepEqual(readFilters(search, 'met').filters, { medium: 'Prints', department: null, highlights: false })
  assert.deepEqual(readFilters('?q=wave&medium=Paintings', 'met').filters, MET)
  assert.equal(currentSearch('?tab=tv&q=a'), '?tab=tv&q=a')
})

test('an unknown museum in the address does not count', () => {
  assert.equal(readUrl('?museum=louvre').source, null)
})

test('the server gets only the filters that are on', () => {
  assert.equal(searchUrl('met', '', { ...MET, department: 11 }, 1),
    '/api/museums/met/search?page=1&department_id=11&medium=Paintings&highlights=true')
  assert.equal(searchUrl('cleveland', 'cat', { type: 'Print', highlights: false }, 2),
    '/api/museums/cleveland/search?page=2&q=cat&type=Print')
  assert.equal(searchUrl('commons', '', {}, 1), '/api/museums/commons/search?page=1')
})

test('the same object id in two museums is two pictures', () => {
  const items = ['commons', 'met'].map(source => toGridItem({ source, object_id: 7, image_url: '/large' }))
  assert.deepEqual(items.map(i => i._id), ['commons:7', 'met:7'])
  assert.equal(items[0].thumbnail, '/large')
  assert.deepEqual(items.map(pictureKey), ['commons:7', 'met:7'])
})

test('the key of a picture is the same in each panel', () => {
  assert.equal(pictureKey({ path: 'a/b.jpg', name: 'b.jpg' }), 'local:a/b.jpg')
  assert.equal(pictureKey({ type: 'local', path: 'a/b.jpg' }), 'local:a/b.jpg')
  assert.equal(pictureKey({ type: 'met', object_id: 7 }), 'met:7')
  assert.equal(pictureKey({ content_id: 'MY_F0001' }), null)
})
