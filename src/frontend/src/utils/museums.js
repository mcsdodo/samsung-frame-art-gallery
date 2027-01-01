// The museums, and their filters. The id is also the name of the source on the server.
//
// `start` has the filters of the start page. A search text starts without these filters: they hide
// most of the results.
export const MUSEUMS = [
  { id: 'met', name: 'The Met', start: { medium: 'Paintings', department: null, highlights: true } },
  { id: 'cleveland', name: 'Cleveland', start: { type: 'Painting', highlights: true } },
  { id: 'commons', name: 'Wikimedia Commons', start: {} }
]

export const MUSEUM_IDS = MUSEUMS.map(m => m.id)
export const findMuseum = (id) => MUSEUMS.find(m => m.id === id)

const NO_FILTER = { medium: '', type: '', department: null, highlights: false }

const defaultFor = (source, q, name) => (q ? NO_FILTER : findMuseum(source).start)[name]

const mapFilters = (source, value) =>
  Object.fromEntries(Object.keys(findMuseum(source).start).map(name => [name, value(name)]))

// `userSet` says which filters the user changed. The others follow the search text.
export const filtersFor = (source, q, filters, userSet) =>
  mapFilters(source, name => (userSet[name] ? filters[name] : defaultFor(source, q, name)))

// source: null if the address does not name a museum
export function readUrl(search) {
  const params = new URLSearchParams(search)
  const id = params.get('museum')
  return { source: MUSEUM_IDS.includes(id) ? id : null, q: params.get('q') || '' }
}

export function readFilters(search, source) {
  const params = new URLSearchParams(search)
  const q = params.get('q') || ''
  const read = {
    medium: (value) => (value === 'all' ? '' : value || defaultFor(source, q, 'medium')),
    type: (value) => (value === 'all' ? '' : value || defaultFor(source, q, 'type')),
    department: (value) => parseInt(value) || null,
    highlights: (value) => value !== 'false'
  }
  const filters = mapFilters(source, name => read[name](params.get(name)))
  const userSet = mapFilters(source, name => filters[name] !== defaultFor(source, q, name))
  return { filters, userSet }
}

// An empty value removes the parameter, so the filters of another museum go
export const urlParams = (source, q, { medium, type, department, highlights }) => ({
  museum: source,
  q,
  medium: medium === '' ? 'all' : medium,
  type: type === '' ? 'all' : type,
  department,
  highlights: highlights === false ? 'false' : null
})

// The address of the server for one page of artworks
export function searchUrl(source, q, { medium, type, department, highlights }, page) {
  const params = new URLSearchParams({ page })
  if (q) params.set('q', q)
  if (department) params.set('department_id', department)
  if (medium) params.set('medium', medium)
  if (type) params.set('type', type)
  if (highlights) params.set('highlights', 'true')
  return `/api/museums/${source}/search?${params}`
}

// Two museums can use the same object id
export const artworkKey = ({ source, object_id }) => `${source}:${object_id}`

// For ImageGrid.vue
export const toGridItem = (artwork) => ({
  ...artwork,
  _id: artworkKey(artwork),
  content_id: `${artwork.source}_${artwork.object_id}`,
  thumbnail: artwork.image_url_small || artwork.image_url
})

// One request for each museum
export const previewRequests = (artworks, settings) =>
  MUSEUM_IDS.map(id => artworks.filter(a => a.source === id)).filter(list => list.length > 0).map(list => ({
    url: `/api/museums/${list[0].source}/preview`,
    body: { object_ids: list.map(a => a.object_id), ...settings }
  }))

// An address from before there was more than one museum: `tab=met` opens The Met
export function currentSearch(search) {
  const params = new URLSearchParams(search)
  if (params.get('tab') !== 'met') return search
  params.set('tab', 'museums')
  if (!params.get('museum')) params.set('museum', 'met')
  return `?${params}`
}
export const currentPlace = (id) => (id === 'met' ? 'museums' : id)
