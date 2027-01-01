// Fetch JSON. An HTTP error throws an Error with the `detail` of the backend.
export async function requestJson(url, options, fetchFn = fetch) {
  const res = await fetchFn(url, options)
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = typeof data?.detail === 'string' ? data.detail : null
    const error = new Error(detail || `Request failed (${res.status})`)
    error.status = res.status
    throw error
  }
  return data
}

export function jsonBody(method, body) {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  }
}

// size: the longest side. Without it, the small picture of the grid
export const localThumbnail = (path, size) =>
  `/api/images/${encodeURIComponent(path)}/thumbnail${size ? `?size=${size}` : ''}`

export const itemCount = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`

// The reply to the photos from the phone. One bad photo does not stop the others.
export function photosOutcome({ images, failed }) {
  const total = images.length + failed.length
  if (failed.length > 0) {
    const [{ name, error }] = failed
    return { message: `${failed.length} of ${itemCount(total, 'photo')} not added: ${name}: ${error}`, type: 'error' }
  }
  if (total === 0) return { message: 'No photo was added', type: 'error' }
  return { message: `Added ${itemCount(total, 'photo')} to the folder "From phone"`, type: 'success' }
}
