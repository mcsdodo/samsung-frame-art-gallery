import { computed, ref, shallowRef } from 'vue'
import { installWay } from '../utils/install.js'

const KEY = 'install-offer-answered'

// Chrome fires this event one time and early, so listen before the app mounts
const promptEvent = shallowRef(null)
const installed = ref(
  window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true
)

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault()
  promptEvent.value = e
})
window.addEventListener('appinstalled', () => {
  installed.value = true
})

const readAnswer = () => {
  try {
    return localStorage.getItem(KEY) !== null
  } catch (e) {
    return false // the browser blocks the storage
  }
}

export const answered = ref(readAnswer())

export const way = computed(() => installWay({
  userAgent: navigator.userAgent,
  standalone: installed.value,
  hasPrompt: promptEvent.value !== null
}))

export const saveAnswer = () => {
  answered.value = true
  try {
    localStorage.setItem(KEY, '1')
  } catch (e) {
    // The offer comes again at the next visit
  }
}

export const install = async () => {
  const event = promptEvent.value
  // The browser accepts one prompt() for each event
  promptEvent.value = null
  await event?.prompt()
}
