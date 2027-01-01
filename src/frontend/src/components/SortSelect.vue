<template>
  <!-- On the phone there is room for an icon only. The list opens over it. -->
  <label class="sort" title="Sort">
    <svg v-if="isPhone" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M7 4v16M3.5 16.5 7 20l3.5-3.5M17 20V4M13.5 7.5 17 4l3.5 3.5" />
    </svg>
    <select v-model="order" aria-label="Sort">
      <option v-for="o in orders" :key="o" :value="o">{{ LABELS[o] }}</option>
    </select>
  </label>
</template>

<script setup>
import { isPhone } from '../composables/useScreen.js'

const LABELS = { newest: 'Newest first', oldest: 'Oldest first', name: 'Name' }

defineProps({ orders: { type: Array, required: true } })
const order = defineModel({ type: String })
</script>

<style scoped>
.sort {
  position: relative;
  flex: none;
}

select {
  padding: 0.4rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
}

@media (max-width: 767.98px) {
  select {
    display: block;
    width: 44px;
    height: 44px;
    appearance: none;
    color: transparent;
    font-size: 16px;
    cursor: pointer;
  }

  option {
    color: white;
  }

  svg {
    position: absolute;
    inset: 12px;
    width: 20px;
    height: 20px;
    fill: none;
    stroke: white;
    stroke-width: 1.75;
    stroke-linecap: round;
    stroke-linejoin: round;
    pointer-events: none;
  }
}
</style>
