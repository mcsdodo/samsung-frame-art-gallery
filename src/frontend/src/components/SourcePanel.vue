<template>
  <div class="source-panel">
    <div v-show="!isPhone" class="source-tabs" :class="{ 'collections-active': sourceTab === 'collections' }">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        :class="{ active: sourceTab === tab.id }"
        @click="goTo(tab.id)"
      >
        {{ tab.label }}
      </button>
    </div>

    <LocalPanel
      v-show="sourceTab === 'local'"
      @uploaded="$emit('uploaded')"
      @preview="(img) => $emit('preview', img, true)"
    />

    <MetPanel
      v-show="sourceTab === 'met'"
      @uploaded="$emit('uploaded')"
      @preview="(img) => $emit('preview', img, false)"
    />

    <CollectionsPanel
      ref="collectionsPanel"
      v-show="sourceTab === 'collections'"
      @uploaded="$emit('uploaded')"
      @preview="(img, isLocal) => $emit('preview', img, isLocal)"
    />
  </div>
</template>

<script setup>
import { ref, watch, provide, onMounted } from 'vue'
import LocalPanel from '../views/LocalPanel.vue'
import MetPanel from '../views/MetPanel.vue'
import CollectionsPanel from '../views/CollectionsPanel.vue'
import { place, sourceTab, goTo } from '../composables/useBack.js'
import { isPhone } from '../composables/useScreen.js'

defineEmits(['uploaded', 'preview'])

const collectionsPanel = ref(null)

const tabs = [
  { id: 'local', label: 'Local Images' },
  { id: 'met', label: 'Metropolitan Museum of Art' },
  { id: 'collections', label: 'Collections' }
]

provide('openCollection', (id) => {
  goTo('collections')
  collectionsPanel.value.openCollection(id)
})

// Check for local images and switch to Met if none exist
onMounted(async () => {
  // Only auto-switch if no tab specified in URL
  if (!new URLSearchParams(window.location.search).get('tab')) {
    try {
      const res = await fetch('/api/images')
      const data = await res.json()
      // The user can open another place before the reply comes
      if ((!data.images || data.images.length === 0) && place.value === 'local') {
        goTo('met', { replace: true })
      }
    } catch (e) {
      // If fetch fails, stay on local tab
    }
  }
})

// Refresh collections when switching to collections tab
watch(sourceTab, (tab) => {
  if (tab === 'collections') collectionsPanel.value?.loadCollections()
})
</script>

<style scoped>
.source-panel {
  display: contents; /* Let children participate in parent subgrid */
}

.source-tabs {
  display: flex;
  background: #1a1a2e;
  border-bottom: 1px solid #2a2a4e;
}

.source-tabs button {
  flex: 1;
  padding: 0.75rem;
  border: none;
  background: transparent;
  color: #888;
  cursor: pointer;
  font-size: 0.9rem;
  transition: all 0.2s;
}

.source-tabs button:hover {
  color: #aaa;
}

.source-tabs button.active {
  color: white;
  border-bottom: 2px solid #4a90d9;
}

/* When Collections tab is active, add left padding to align with sidebar.
   Below 768px there is no sidebar. */
@media (min-width: 768px) {
  .source-tabs.collections-active {
    padding-left: 200px; /* Match sidebar width */
  }
}
</style>
