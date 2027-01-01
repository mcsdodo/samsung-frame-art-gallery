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

export const itemCount = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`

// The upload endpoints answer 200 with one result per image, also if an image failed.
export function uploadOutcome(results) {
  const all = results || []
  if (all.length === 0) {
    return { failed: [], message: 'No image was uploaded', type: 'error' }
  }
  const failed = all.filter(r => !r.success)
  if (failed.length === 0) {
    return { failed, message: `Uploaded ${itemCount(all.length, 'image')} to the TV`, type: 'success' }
  }
  return {
    failed,
    message: `${failed.length} of ${itemCount(all.length, 'image')} failed to upload: ${failed[0].error || 'unknown error'}`,
    type: 'error'
  }
}
