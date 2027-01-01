import { ref } from 'vue'

// Keep this width the same as in the @media rules of the components
const query = window.matchMedia('(max-width: 767.98px)')

// true: the layout for a narrow window
export const isPhone = ref(query.matches)

query.addEventListener('change', () => {
  isPhone.value = query.matches
})
