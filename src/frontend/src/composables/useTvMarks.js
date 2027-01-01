import { ref, watch } from 'vue'
import { sourceTab } from './useBack.js'

const changes = ref(0)

// Call this after the pictures on the TV changed
export const tvChanged = () => { changes.value++ }

// Keeps the "On TV" marks of a panel up to date. A panel that is not visible waits until the
// user opens it, because the museum limits the number of requests.
// load: returns fresh items. items: returns the items on the page. Only on_tv changes, so the
// selection and the scroll position stay.
export function useTvMarks(tab, { load, items, key }) {
  let seen = 0

  watch([changes, sourceTab], async () => {
    if (sourceTab.value !== tab || seen === changes.value) return
    seen = changes.value
    // Items that did not load yet come with the right marks
    if (items().length === 0) return
    const current = seen
    try {
      const marks = new Map((await load()).map(item => [key(item), item.on_tv]))
      if (current !== seen) return
      for (const item of items()) {
        if (marks.has(key(item))) item.on_tv = marks.get(key(item))
      }
    } catch (e) {
      console.error('Failed to refresh the "On TV" marks:', e)
    }
  })
}
