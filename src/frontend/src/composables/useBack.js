import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { createBack } from '../utils/back.js'
import { currentPlace, currentSearch } from '../utils/museums.js'
import { isPhone } from './useScreen.js'

// `label` is the name in the navigation, `title` the name in the header of the phone
export const PLACES = [
  { id: 'local', label: 'Local', title: 'Local Images' },
  { id: 'museums', label: 'Museums', title: 'Museums' },
  { id: 'collections', label: 'Collections', title: 'Collections' },
  { id: 'tv', label: 'TV', title: 'TV Artwork' }
]

const isSource = (id) => PLACES.some(p => p.id === id) && id !== 'tv'

// The query of the address at the start
export const startSearch = currentSearch(window.location.search)
const urlTab = new URLSearchParams(startSearch).get('tab')
const savedPlaces = (window.history.state?.back?.places || []).map(currentPlace)

// The place that the user opened last
export const place = ref(isSource(urlTab) || urlTab === 'tv' ? urlTab : 'local')
// The last place that is not the TV. A wide window shows it next to the TV.
export const sourceTab = ref(
  isSource(place.value) ? place.value : savedPlaces.findLast(isSource) || 'local'
)

const layers = shallowRef([])

const isVisible = (id) =>
  isPhone.value ? id === place.value : id === 'tv' || id === sourceTab.value

const back = createBack({
  history: window.history,
  url: window.location.pathname + startSearch,
  place: place.value,
  currentPlace,
  onPlace: (id) => {
    place.value = id
    if (isSource(id)) sourceTab.value = id
  },
  onLayers: (next) => { layers.value = next }
})
window.addEventListener('popstate', (e) => back.onPopState(e.state))

export const goTo = back.goTo
export const setUrlParams = back.setParams

// true if a dialog, a sheet, a preview or a full image is open
export const dialogOpen = computed(() => layers.value.some(l => !l.selection))

// Makes the Back button call `close`.
// - In a component that exists only while it is open: useBackLayer(close)
// - With a state: useBackLayer(close, { open: () => isOpen.value })
// - useSelection.js does it for the selection of a place
export function useBackLayer(close, { open = () => true, selectionOf = null } = {}) {
  let remove = null
  const layer = selectionOf
    ? { close, selection: true, isVisible: () => isVisible(selectionOf) }
    : { close }

  watch(open, (isOpen) => {
    if (isOpen) {
      remove = back.open(layer)
    } else {
      remove?.()
      remove = null
    }
  }, { immediate: true, flush: 'sync' })

  onUnmounted(() => remove?.())
}
