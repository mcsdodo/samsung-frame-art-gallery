<!-- The progress of the upload queue. It never blocks the page. App.vue sets its position. -->
<template>
  <section v-if="items.length" class="dock" aria-label="Uploads">
    <header class="dock-head" @click="collapsed = !collapsed">
      <svg class="ring" viewBox="0 0 36 36" aria-hidden="true">
        <circle cx="18" cy="18" r="15" class="ring-track" />
        <circle
          cx="18" cy="18" r="15"
          class="ring-fill"
          :class="{ ok: !busy && !c.failed, warn: !busy && c.failed }"
          pathLength="100"
          :style="{ strokeDashoffset: 100 - percent }"
        />
        <path v-if="!busy" class="ring-icon" :d="c.failed ? 'M18 11v8M18 24v.5' : 'M12 18.5l4 4 8-9'" />
      </svg>
      <div class="dock-title" role="status">
        <strong>{{ title }}</strong>
        <span>{{ subtitle }}</span>
      </div>
      <button
        class="icon-btn"
        :aria-label="collapsed ? 'Expand' : 'Collapse'"
        :aria-expanded="!collapsed"
        @click.stop="collapsed = !collapsed"
      >
        <svg viewBox="0 0 20 20" aria-hidden="true"><path :d="collapsed ? 'M5 12.5l5-5 5 5' : 'M5 7.5l5 5 5-5'" /></svg>
      </button>
      <button v-if="!busy" class="icon-btn" aria-label="Dismiss" @click.stop="uploadQueue.clearFinished()">
        <svg viewBox="0 0 20 20" aria-hidden="true"><path :d="CROSS" /></svg>
      </button>
    </header>

    <template v-if="!collapsed">
      <ul class="dock-list">
        <li v-for="item in items" :key="item.id" :class="item.status">
          <img :src="item.thumb" alt="" loading="lazy" />
          <div class="row-text">
            <span class="row-name">{{ item.name }}</span>
            <span class="row-status">{{ statusText(item) }}</span>
          </div>
          <span v-if="item.status === 'uploading' || item.status === 'retrying'" class="spinner" aria-hidden="true"></span>
          <button v-else-if="item.status === 'failed'" class="text-btn" @click="uploadQueue.retry(item.id)">Retry</button>
          <button
            v-else-if="item.status === 'pending'"
            class="icon-btn"
            :aria-label="`Remove ${item.name}`"
            @click="uploadQueue.remove(item.id)"
          >
            <svg viewBox="0 0 20 20" aria-hidden="true"><path :d="CROSS" /></svg>
          </button>
        </li>
      </ul>
      <footer v-if="c.failed || c.pending" class="dock-foot">
        <button v-if="c.failed" class="text-btn" @click="uploadQueue.retry()">Retry failed ({{ c.failed }})</button>
        <button v-if="c.pending" class="text-btn" @click="uploadQueue.cancelPending()">Cancel queued</button>
      </footer>
    </template>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { isPhone } from '../composables/useScreen.js'
import { uploadQueue, MAX_TRIES } from '../stores/uploadQueue.js'
import { itemCount } from '../utils/api.js'

const CROSS = 'M6 6l8 8M14 6l-8 8'

const collapsed = ref(isPhone.value || window.innerHeight <= 500) // also a phone in landscape
const items = computed(() => uploadQueue.state.items)
const c = uploadQueue.counts
const busy = computed(() => c.value.pending + c.value.active > 0)
const ended = computed(() => c.value.done + c.value.failed)
const percent = computed(() => Math.round((ended.value / c.value.total) * 100))

const title = computed(() => {
  if (busy.value) return `Uploading ${ended.value + 1} of ${c.value.total}`
  return c.value.failed ? `${itemCount(c.value.failed, 'upload')} failed` : 'Uploads complete'
})

const subtitle = computed(() => [
  `${c.value.done} done`,
  c.value.failed && `${c.value.failed} failed`,
  c.value.pending && `${c.value.pending} queued`
].filter(Boolean).join(', '))

const statusText = (item) => ({
  pending: 'Queued',
  uploading: item.attempt > 1 ? `Uploading, try ${item.attempt} of ${MAX_TRIES}` : 'Uploading',
  retrying: `New try in a few seconds: ${item.error}`,
  done: item.lowRes ? 'On TV, in low resolution' : 'On TV',
  failed: item.error
})[item.status]
</script>

<style scoped>
.dock {
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #1a1a2e;
  border: 1px solid #3a3a5e;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
}

.dock-head {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 8px 8px 12px;
  cursor: pointer;
  user-select: none;
}

.ring {
  flex: none;
  width: 34px;
  height: 34px;
  margin-right: 4px;
  fill: none;
  stroke-width: 3.5;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.ring-track {
  stroke: #2a2a4e;
}

.ring-fill {
  stroke: #4a90d9;
  stroke-dasharray: 100;
  transform: rotate(-90deg);
  transform-origin: center;
  transition: stroke-dashoffset 0.4s ease;
}

.ring-fill.ok {
  stroke: #44ff44;
}

.ring-fill.warn {
  stroke: #ff6b6b;
}

.ring-icon {
  stroke: white;
  stroke-width: 2.5;
}

.dock-title,
.row-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.dock-title strong {
  font-size: 0.9rem;
  font-weight: 500;
  color: white;
}

.dock-title span {
  font-size: 0.8rem;
  color: #aaa;
}

.icon-btn {
  flex: none;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: #aaa;
  cursor: pointer;
}

.icon-btn:hover {
  background: #2a2a4e;
  color: white;
}

.icon-btn svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.dock-list {
  flex: 1 1 auto;
  min-height: 0;
  padding: 4px 8px 4px 12px;
  overflow-y: auto;
  list-style: none;
  border-top: 1px solid #2a2a4e;
}

.dock-list li {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 48px;
  padding: 4px 0;
}

.dock-list img {
  flex: none;
  width: 48px;
  height: 32px;
  object-fit: cover;
  border-radius: 4px;
  background: #2a2a4e;
}

.row-name {
  font-size: 0.85rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.row-status {
  font-size: 0.75rem;
  color: #aaa;
  overflow-wrap: anywhere;
}

.failed .row-status {
  color: #ff9999;
}

.spinner {
  flex: none;
  width: 16px;
  height: 16px;
  margin: 0 8px;
  border: 2px solid #2a2a4e;
  border-top-color: #4a90d9;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.dock-foot {
  flex: none;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 8px;
  border-top: 1px solid #2a2a4e;
}

.text-btn {
  flex: none;
  padding: 0.4rem 0.8rem;
  border: none;
  border-radius: 4px;
  background: #3a3a5e;
  color: white;
  cursor: pointer;
}

@media (max-width: 767.98px) {
  .icon-btn {
    width: 44px;
    height: 44px;
  }

  .dock-head {
    padding: 4px 4px 4px 12px;
    gap: 4px;
  }

  .text-btn {
    min-height: 44px;
    padding: 0 14px;
    font-size: 14px;
    font-weight: 500;
  }
}
</style>
