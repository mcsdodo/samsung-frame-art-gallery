<template>
  <div class="source-panel">
    <div
      v-if="!isMobile"
      class="source-tabs"
      :class="{ 'collections-active': currentTab === 'collections' }"
    >
      <button
        v-for="tab in tabs"
        :key="tab.id"
        :class="{ active: currentTab === tab.id }"
        @click="currentTab = tab.id"
      >
        {{ tab.label }}
      </button>
    </div>

    <LocalPanel
      v-show="currentTab === 'local'"
      @uploaded="$emit('uploaded')"
      @preview="(img) => $emit('preview', img, true)"
    />

    <MetPanel
      v-show="currentTab === 'met'"
      @uploaded="$emit('uploaded')"
      @preview="(img) => $emit('preview', img, false)"
    />

    <CollectionsPanel
      ref="collectionsPanel"
      v-show="currentTab === 'collections'"
      @uploaded="$emit('uploaded')"
      @preview="(img, isLocal) => $emit('preview', img, isLocal)"
      @switch-tab="handleSwitchTab"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import LocalPanel from '../views/LocalPanel.vue'
import MetPanel from '../views/MetPanel.vue'
import CollectionsPanel from '../views/CollectionsPanel.vue'
import { useBreakpoint } from '../composables/useBreakpoint'

const props = defineProps({
  activeTab: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['uploaded', 'preview', 'update:activeTab'])

const { isMobile } = useBreakpoint()
const collectionsPanel = ref(null)

const tabs = [
  { id: 'local', label: 'Local Images' },
  { id: 'met', label: 'Metropolitan Museum of Art' },
  { id: 'collections', label: 'Collections' }
]

// Read tab from URL if specified
const getUrlTab = () => {
  const params = new URLSearchParams(window.location.search)
  return params.get('tab')
}

// Start with 'local', will switch to 'met' if no local images
const internalTab = ref(getUrlTab() || 'local')

const currentTab = computed({
  get: () => props.activeTab ?? internalTab.value,
  set: (val) => {
    internalTab.value = val
    emit('update:activeTab', val)
  }
})

const handleSwitchTab = (tabId) => {
  currentTab.value = tabId
}

// Check for local images and switch to Met if none exist
onMounted(async () => {
  // Only auto-switch if no tab specified in URL
  if (!getUrlTab()) {
    try {
      const res = await fetch('/api/images')
      if (!res.ok) return
      const data = await res.json()
      if (!data.images || data.images.length === 0) {
        currentTab.value = 'met'
      }
    } catch (e) {
      // If fetch fails, stay on local tab
    }
  }
})

// Refresh collections when switching to collections tab (and update URL if uncontrolled)
watch(currentTab, (newTab) => {
  if (props.activeTab === null) {
    const params = new URLSearchParams(window.location.search)
    params.set('tab', newTab)
    const newUrl = `${window.location.pathname}?${params.toString()}`
    window.history.replaceState({}, '', newUrl)
  }

  if (newTab === 'collections' && collectionsPanel.value) {
    collectionsPanel.value.loadCollections()
  }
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

/* When Collections tab is active on desktop, add left padding to align with sidebar */
@media (min-width: 768px) {
  .source-tabs.collections-active {
    padding-left: 200px; /* Match sidebar width */
  }
}
</style>
