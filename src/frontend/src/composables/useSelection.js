import { computed, shallowReactive } from 'vue'
import { place, useBackLayer } from './useBack.js'
import { isPhone } from './useScreen.js'

const places = shallowReactive({})

// The selection that replaces the header and the navigation of the phone, or null:
// { count, clear, selectAll, action: { label, run } | null }
export const phoneSelection = computed(() => {
  const selection = isPhone.value ? places[place.value] : null
  return selection?.count.value > 0 ? selection : null
})

// Tells the page about the selection of a place, and makes the Back button clear it.
// ids: ref with a Set. action: the button next to "Select All" in the header of the phone.
export function useSelection(id, ids, { selectAll, action = null }) {
  const clear = () => { ids.value = new Set() }
  const count = computed(() => ids.value.size)
  places[id] = { count, clear, selectAll, action }
  useBackLayer(clear, { open: () => count.value > 0, selectionOf: id })
}
