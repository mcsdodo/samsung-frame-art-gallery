// The start page of the museum shows the highlights of the paintings. A search text starts
// without these filters: they hide most of the results.
const START = { medium: 'Paintings', highlights: true }
const NO_FILTERS = { medium: '', highlights: false }

const defaultsFor = (q) => (q ? NO_FILTERS : START)

// `userSet` says which filters the user changed. The others follow the search text.
export function filtersFor(q, filters, userSet) {
  const defaults = defaultsFor(q)
  return {
    medium: userSet.medium ? filters.medium : defaults.medium,
    highlights: userSet.highlights ? filters.highlights : defaults.highlights
  }
}

export function readUrl(search) {
  const params = new URLSearchParams(search)
  const q = params.get('q') || ''
  const defaults = defaultsFor(q)
  const medium = params.get('medium') || defaults.medium
  const filters = {
    medium: medium === 'all' ? '' : medium,
    highlights: params.get('highlights') !== 'false'
  }
  return {
    q,
    department: parseInt(params.get('department')) || null,
    filters,
    userSet: {
      medium: filters.medium !== defaults.medium,
      highlights: filters.highlights !== defaults.highlights
    }
  }
}

export const urlParams = (q, department, { medium, highlights }) => ({
  q,
  medium: medium || 'all',
  department,
  highlights: highlights ? null : 'false'
})
