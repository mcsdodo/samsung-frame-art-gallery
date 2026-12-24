<template>
  <div class="app">
    <header class="header">
      <h1>Samsung Frame Art Gallery</h1>
      <div class="header-right">
        <button class="tv-settings-btn" @click="openTvSettings" :title="tvName || 'TV Settings'" aria-label="TV Settings">
          <span class="tv-icon">📺</span>
          <span v-if="isMobile" class="tv-status-label">{{ tvStatus.connected ? 'TV' : 'Setup' }}</span>
          <span class="status-dot" :class="{ connected: tvStatus.connected }"></span>
        </button>
      </div>
    </header>

    <main class="main" :class="{ mobile: isMobile }">
      <!-- Desktop: Split view -->
      <template v-if="!isMobile">
        <SourcePanel
          v-model:active-tab="sourceTab"
          class="panel"
          @uploaded="refreshTV"
          @preview="showPreview"
        />
        <div class="divider"></div>
        <TVPanel ref="tvPanel" class="panel" @preview="showPreview" />
      </template>

      <!-- Mobile: Single active panel -->
      <template v-else>
        <SourcePanel
          v-show="mobileTab !== 'tv'"
          v-model:active-tab="sourceTab"
          class="panel"
          @uploaded="refreshTV"
          @preview="showPreview"
        />
        <TVPanel
          v-show="mobileTab === 'tv'"
          ref="tvPanel"
          class="panel"
          @preview="showPreview"
        />
      </template>
    </main>

    <!-- Mobile: Unified 4-Tab Bottom Navigation -->
    <nav v-if="isMobile" class="mobile-bottom-nav" aria-label="Main navigation">
      <button
        type="button"
        class="mobile-nav-item"
        :class="{ active: mobileTab === 'local' }"
        :aria-current="mobileTab === 'local' ? 'page' : undefined"
        @click="selectMobileTab('local')"
      >
        <span class="nav-icon-wrap" aria-hidden="true">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="2" />
            <circle cx="8.5" cy="9.5" r="1.5" />
            <path d="M21 16l-5-5L5 20" />
          </svg>
        </span>
        <span class="nav-label">Local</span>
      </button>

      <button
        type="button"
        class="mobile-nav-item"
        :class="{ active: mobileTab === 'met' }"
        :aria-current="mobileTab === 'met' ? 'page' : undefined"
        @click="selectMobileTab('met')"
      >
        <span class="nav-icon-wrap" aria-hidden="true">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 10h18" />
            <path d="M5 10v8" />
            <path d="M9.5 10v8" />
            <path d="M14.5 10v8" />
            <path d="M19 10v8" />
            <path d="M2 18h20" />
            <path d="M12 3l9 5H3l9-5z" />
          </svg>
        </span>
        <span class="nav-label">The Met</span>
      </button>

      <button
        type="button"
        class="mobile-nav-item"
        :class="{ active: mobileTab === 'collections' }"
        :aria-current="mobileTab === 'collections' ? 'page' : undefined"
        @click="selectMobileTab('collections')"
      >
        <span class="nav-icon-wrap" aria-hidden="true">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l9 4.5-9 4.5-9-4.5L12 3z" />
            <path d="M3 12l9 4.5 9-4.5" />
            <path d="M3 16.5L12 21l9-4.5" />
          </svg>
        </span>
        <span class="nav-label">Collections</span>
      </button>

      <button
        type="button"
        class="mobile-nav-item"
        :class="{ active: mobileTab === 'tv' }"
        :aria-current="mobileTab === 'tv' ? 'page' : undefined"
        @click="selectMobileTab('tv')"
      >
        <span class="nav-icon-wrap" aria-hidden="true">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <rect x="2" y="4" width="20" height="14" rx="2" />
            <path d="M8 21h8" />
            <path d="M12 18v3" />
          </svg>
          <span class="nav-status-dot" :class="{ connected: tvStatus.connected }"></span>
        </span>
        <span class="nav-label">TV</span>
      </button>
    </nav>

    <!-- Image Preview Modal -->
    <ImagePreview
      v-if="previewImage"
      :image="previewImage"
      :is-local="previewIsLocal"
      @close="previewImage = null"
    />

    <!-- TV Connection Modal -->
    <TvConnectionModal
      v-if="showTvModal"
      @close="showTvModal = false"
      @connected="handleTvConnected"
    />

    <!-- Toast Notification -->
    <div v-if="toast.show" class="toast" :class="toast.type">
      {{ toast.message }}
      <button v-if="toast.type === 'error'" class="toast-action" @click="showTvModal = true">
        Settings
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import SourcePanel from './components/SourcePanel.vue'
import TVPanel from './views/TVPanel.vue'
import ImagePreview from './components/ImagePreview.vue'
import TvConnectionModal from './components/TvConnectionModal.vue'
import { useBreakpoint } from './composables/useBreakpoint'

const SOURCE_TABS = ['local', 'met', 'collections']
const ALL_TABS = ['local', 'met', 'collections', 'tv']

const getUrlTab = () => {
  const params = new URLSearchParams(window.location.search)
  return params.get('tab')
}

const initialUrlTab = getUrlTab()

const { isMobile } = useBreakpoint()
const tvStatus = ref({ connected: false })
const sourceTab = ref(SOURCE_TABS.includes(initialUrlTab) ? initialUrlTab : 'local')
const mobileTab = ref(ALL_TABS.includes(initialUrlTab) ? initialUrlTab : sourceTab.value)
const tvPanel = ref(null)
const previewImage = ref(null)
const previewIsLocal = ref(true)
const showTvModal = ref(false)
const tvName = ref('')
const toast = ref({ show: false, message: '', type: 'info' })
const toastTimeout = ref(null)

const selectMobileTab = (tabId) => {
  mobileTab.value = tabId
  if (tabId !== 'tv') {
    sourceTab.value = tabId
  }
}

watch(sourceTab, (newTab) => {
  if (mobileTab.value !== 'tv' || !isMobile.value) {
    mobileTab.value = newTab
  }
})

const effectiveTab = computed(() => (isMobile.value ? mobileTab.value : sourceTab.value))

watch(effectiveTab, (newTab) => {
  const params = new URLSearchParams(window.location.search)
  params.set('tab', newTab)
  const newUrl = `${window.location.pathname}?${params.toString()}`
  window.history.replaceState({}, '', newUrl)
})

const showToast = (message, type = 'info') => {
  // Clear any existing timeout to prevent memory leaks
  if (toastTimeout.value) {
    clearTimeout(toastTimeout.value)
  }
  toast.value = { show: true, message, type }
  toastTimeout.value = setTimeout(() => {
    toast.value.show = false
  }, 4000)
}

const showPreview = (image, isLocal) => {
  previewImage.value = image
  previewIsLocal.value = isLocal
}

const refreshTV = () => {
  tvPanel.value?.loadArtwork()
}

const handleTvConnected = (tv) => {
  showTvModal.value = false
  tvName.value = tv.name
  tvStatus.value = { connected: true }
  showToast(`Connected to ${tv.name}`, 'success')
  // Refresh TV panel
  tvPanel.value?.loadArtwork()
}

const openTvSettings = () => {
  showTvModal.value = true
}

onMounted(async () => {
  try {
    const res = await fetch('/api/tv/settings')
    const settings = await res.json()

    if (!settings.configured) {
      showTvModal.value = true
    } else {
      tvName.value = settings.selected_tv_name || ''
      // Check actual connection status
      const statusRes = await fetch('/api/tv/status')
      tvStatus.value = await statusRes.json()
    }
  } catch (e) {
    console.error('Failed to get TV settings:', e)
    showTvModal.value = true
  }
})

onUnmounted(() => {
  if (toastTimeout.value) {
    clearTimeout(toastTimeout.value)
  }
})
</script>

<style scoped>
.app {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 2rem;
  background: #1a1a2e;
  color: white;
  flex-shrink: 0;
}

.header h1 {
  margin: 0;
  font-size: 1.5rem;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-shrink: 0;
}

.tv-settings-btn {
  position: relative;
  background: none;
  border: none;
  cursor: pointer;
  padding: 0.5rem;
  border-radius: 8px;
  transition: background 0.2s;
  color: white;
}

.tv-settings-btn:hover {
  background: rgba(255, 255, 255, 0.1);
}

.tv-icon {
  font-size: 1.5rem;
}

.tv-status-label {
  font-size: 0.8rem;
  font-weight: 500;
  color: #ccc;
}

.tv-settings-btn .status-dot {
  position: absolute;
  bottom: 4px;
  right: 4px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ff4444;
}

.tv-settings-btn .status-dot.connected {
  background: #44ff44;
}

.main {
  flex: 1;
  display: grid;
  grid-template-columns: 1fr 1px 1fr;
  grid-template-rows: auto auto 1fr auto; /* tabs, header, content, action bar */
  overflow: hidden;
  min-height: 0;
}

.main.mobile {
  display: flex;
  flex-direction: column;
}

.panel {
  display: grid;
  grid-template-rows: subgrid;
  grid-row: 1 / -1; /* Span all 4 rows */
  overflow: hidden;
  min-height: 0;
}

.main.mobile .panel {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.divider {
  grid-row: 1 / -1; /* Span all rows */
  background: #2a2a4e;
}

.mobile-bottom-nav {
  display: flex;
  align-items: stretch;
  background: #141426;
  border-top: 1px solid #2a2a4e;
  min-height: calc(var(--mobile-nav-height, 56px) + var(--safe-bottom, 0px));
  padding-bottom: var(--safe-bottom, 0px);
  flex-shrink: 0;
  z-index: 100;
}

.mobile-nav-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.2rem;
  min-height: var(--mobile-nav-height, 56px);
  padding: 0.35rem 0.25rem;
  border: none;
  background: transparent;
  color: #8a8aa8;
  cursor: pointer;
  font-size: 0.72rem;
  font-weight: 500;
  position: relative;
  transition: color 0.15s ease;
  -webkit-tap-highlight-color: transparent;
}

.mobile-nav-item.active {
  color: #4a90d9;
}

.mobile-nav-item.active::before {
  content: '';
  position: absolute;
  top: 0;
  left: 20%;
  right: 20%;
  height: 2px;
  background: #4a90d9;
  border-radius: 0 0 2px 2px;
}

.nav-icon-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
}

.nav-icon {
  width: 22px;
  height: 22px;
}

.nav-status-dot {
  position: absolute;
  top: -1px;
  right: -4px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ff4444;
  border: 1.5px solid #141426;
}

.nav-status-dot.connected {
  background: #44ff44;
}

.toast {
  position: fixed;
  bottom: 2rem;
  left: 50%;
  transform: translateX(-50%);
  padding: 0.75rem 1.5rem;
  background: #2a2a4e;
  color: white;
  border-radius: 8px;
  display: flex;
  align-items: center;
  gap: 1rem;
  z-index: 1001;
  animation: slideUp 0.3s ease;
}

.toast.success {
  background: #2d5a3d;
}

.toast.error {
  background: #5a2d2d;
}

.toast-action {
  background: rgba(255, 255, 255, 0.2);
  border: none;
  color: white;
  padding: 0.25rem 0.75rem;
  border-radius: 4px;
  cursor: pointer;
}

@keyframes slideUp {
  from {
    opacity: 0;
    transform: translateX(-50%) translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
  }
}

@media (max-width: 767px) {
  .header {
    padding: calc(0.5rem + var(--safe-top, 0px)) 1rem 0.5rem;
    gap: 0.75rem;
    border-bottom: 1px solid #2a2a4e;
  }

  .header h1 {
    font-size: 1.05rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    min-width: 0;
  }

  .tv-settings-btn {
    min-width: 44px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 0.35rem;
    padding: 0.4rem 0.65rem;
    background: rgba(255, 255, 255, 0.06);
  }

  .tv-icon {
    font-size: 1.2rem;
  }

  .tv-settings-btn .status-dot {
    bottom: 6px;
    right: 6px;
    width: 8px;
    height: 8px;
    border: 1.5px solid #1a1a2e;
  }

  .toast {
    bottom: calc(var(--mobile-nav-height, 56px) + var(--safe-bottom, 0px) + 4.5rem);
    max-width: calc(100vw - 2rem);
    padding: 0.65rem 1rem;
    font-size: 0.9rem;
  }
}
</style>
