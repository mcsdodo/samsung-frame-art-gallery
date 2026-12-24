import { ref } from 'vue'

const isMobile = ref(false)
const isTablet = ref(false)
let initialized = false

function attachListener(mediaQueryList, handler) {
  if (typeof mediaQueryList.addEventListener === 'function') {
    mediaQueryList.addEventListener('change', handler)
  } else if (typeof mediaQueryList.addListener === 'function') {
    mediaQueryList.addListener(handler)
  }
}

function initBreakpoints() {
  if (initialized || typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return
  }
  initialized = true

  const mobileQuery = window.matchMedia('(max-width: 767px)')
  const tabletQuery = window.matchMedia('(min-width: 768px) and (max-width: 1023px)')

  isMobile.value = mobileQuery.matches
  isTablet.value = tabletQuery.matches

  attachListener(mobileQuery, (event) => {
    isMobile.value = event.matches
  })
  attachListener(tabletQuery, (event) => {
    isTablet.value = event.matches
  })
}

export function useBreakpoint() {
  initBreakpoints()
  return { isMobile, isTablet }
}
