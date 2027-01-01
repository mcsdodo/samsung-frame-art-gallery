<template>
  <div class="sheet-overlay" @click.self="$emit('close')">
    <div class="sheet" role="dialog" aria-modal="true" aria-labelledby="install-title">
      <div class="intro">
        <img src="/icon-192.png" alt="" />
        <div>
          <h2 id="install-title">Install Frame Art</h2>
          <p>An icon on your phone, and no address bar.</p>
        </div>
      </div>

      <ol v-if="way === 'steps'">
        <li>Tap the Share button of the browser.</li>
        <li>Tap "Add to Home Screen".</li>
        <li>Tap "Add".</li>
      </ol>

      <div class="buttons">
        <button v-if="way === 'steps'" class="primary" @click="$emit('close')">OK</button>
        <template v-else>
          <button class="secondary" @click="$emit('close')">Not now</button>
          <button class="primary" @click="$emit('install')">Install</button>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useBackLayer } from '../composables/useBack.js'

defineProps({
  way: { type: String, default: null } // see utils/install.js
})

const emit = defineEmits(['close', 'install'])

useBackLayer(() => emit('close'))
</script>

<style scoped>
.sheet-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 1000;
}

.sheet {
  width: 100%;
  max-width: 480px;
  padding: 20px 20px calc(24px + env(safe-area-inset-bottom));
  background: #1a1a2e;
  border-radius: 16px 16px 0 0;
  display: grid;
  gap: 14px;
}

.intro {
  display: flex;
  align-items: center;
  gap: 14px;
}

.intro img {
  width: 56px;
  height: 56px;
  border: 1px solid #2a2a4e;
  border-radius: 12px;
}

h2 {
  font-size: 1.15rem;
  color: white;
}

p,
ol {
  color: #ccc;
  font-size: 15px;
  line-height: 1.45;
}

ol {
  padding-left: 20px;
}

.buttons {
  display: flex;
  gap: 8px;
}

.buttons button {
  min-height: 44px;
  padding: 0 14px;
  border: none;
  border-radius: 4px;
  color: white;
  font-weight: 500;
  cursor: pointer;
}

.buttons .primary {
  flex: 1;
  background: #4a90d9;
}

.buttons .secondary {
  background: #3a3a5e;
}
</style>
