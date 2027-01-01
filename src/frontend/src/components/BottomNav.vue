<template>
  <nav class="bottom-nav" aria-label="Places">
    <button
      v-for="p in PLACES"
      :key="p.id"
      :class="{ active: p.id === place }"
      :aria-current="p.id === place ? 'page' : null"
      @click="goTo(p.id)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path v-for="d in ICONS[p.id]" :key="d" :d="d" />
      </svg>
      {{ p.label }}
    </button>
  </nav>
</template>

<script setup>
import { PLACES, place, goTo } from '../composables/useBack.js'

const ICONS = {
  local: ['M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'],
  museums: ['M3 9.5 12 4l9 5.5M5 10v8M10 10v8M14 10v8M19 10v8M3 20h18'],
  collections: [
    'M5.5 9h13A1.5 1.5 0 0 1 20 10.5v8a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5v-8A1.5 1.5 0 0 1 5.5 9z',
    'M6 6h12M8 3h8'
  ],
  tv: [
    'M4.5 5h15A1.5 1.5 0 0 1 21 6.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 15.5v-9A1.5 1.5 0 0 1 4.5 5z',
    'M8 21h8'
  ]
}
</script>

<style scoped>
.bottom-nav {
  flex: none;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  padding-bottom: env(safe-area-inset-bottom);
  background: #1a1a2e;
  border-top: 1px solid #2a2a4e;
}

button {
  height: 57px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border: none;
  border-top: 2px solid transparent;
  background: none;
  color: #a0a0ae;
  font-family: inherit;
  font-size: 12px;
  cursor: pointer;
}

button.active {
  color: white;
  border-top-color: #4a90d9;
}

svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.75;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
