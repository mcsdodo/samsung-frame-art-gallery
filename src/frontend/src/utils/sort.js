const byText = (a, b) => a.localeCompare(b, undefined, { sensitivity: 'base', numeric: true })

const sorted = (list, compare) => [...list].sort(compare)

// order: 'newest', 'oldest' or 'name'. Images with the same time are in the order of their names
export function sortLocal(images, order) {
  if (order === 'name') return sorted(images, (a, b) => byText(a.name, b.name))
  const dir = order === 'oldest' ? 1 : -1
  return sorted(images, (a, b) => dir * ((a.mtime || 0) - (b.mtime || 0)) || byText(a.name, b.name))
}

// order: 'newest' or 'oldest'. image_date is "YYYY:MM:DD HH:MM:SS", so its text has the right order.
// Not all pictures have it: the others come last. The TV counts its content ids up
export function sortTv(artwork, order) {
  const dir = order === 'oldest' ? 1 : -1
  return sorted(artwork, (a, b) => {
    const x = a.image_date || ''
    const y = b.image_date || ''
    if (!x !== !y) return x ? -1 : 1
    return dir * (x < y ? -1 : x > y ? 1 : byText(a.content_id, b.content_id))
  })
}

// True if the new list has images of the old one, in the same order. A new order, or a list that
// was loaded again (new objects), is another list
export const isSameList = (next, old) => {
  const before = new Set(old)
  const after = new Set(next)
  const kept = old.filter(i => after.has(i))
  return kept.length > 0 && next.filter(i => before.has(i)).every((image, i) => image === kept[i])
}

// The number of images to show after the list changed. A new list starts with one batch. The same
// list keeps its number. If all its images were visible, one more batch shows at once, because the
// end of the list stays in view and does not ask again
export const nextCount = (count, next, old, batch) => {
  if (!isSameList(next, old)) return batch
  return count >= old.length ? old.length + batch : count
}
