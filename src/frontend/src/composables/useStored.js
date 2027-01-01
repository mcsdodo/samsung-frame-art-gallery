import { ref, watch } from 'vue'

// A choice that the browser remembers. Another value than the choices becomes the first choice
export function useStored(key, choices) {
  let saved = null
  try {
    saved = localStorage.getItem(key)
  } catch (e) {
    // the browser blocks the storage
  }
  const value = ref(choices.includes(saved) ? saved : choices[0])
  watch(value, (next) => {
    try {
      localStorage.setItem(key, next)
    } catch (e) {
      // The choice is valid until the page closes
    }
  })
  return value
}
