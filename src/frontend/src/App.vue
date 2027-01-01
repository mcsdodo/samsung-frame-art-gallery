<template>
  <div class="app" :style="isPhone ? dockSpace : null">
    <header v-if="phoneSelection" class="header selection-header">
      <button class="deselect" aria-label="Deselect All" @click="phoneSelection.clear()">&times;</button>
      <h1>{{ phoneSelection.count.value }} selected</h1>
      <button @click="phoneSelection.selectAll(true)">Select All</button>
      <button v-if="phoneSelection.action" class="place-action" @click="phoneSelection.action.run()">
        {{ phoneSelection.action.label }}
      </button>
    </header>
    <header v-else class="header">
      <h1>{{ isPhone ? placeTitle : 'Samsung Frame Art Gallery' }}</h1>
      <div class="header-right">
        <button class="tv-settings-btn" @click="openTvSettings" :title="tvName || 'TV Settings'">
          <span class="tv-icon">📺</span>
          <span class="status-dot" :class="{ connected: tvStatus.connected }"></span>
        </button>
      </div>
    </header>

    <!-- One instance of each panel: the phone shows one of them, a wide window shows both.
         v-show, not v-if: a turn of the phone must not lose the state of a panel -->
    <main class="main" :class="{ mobile: isPhone }">
      <SourcePanel
        v-show="!isPhone || place !== 'tv'"
        class="panel"
        @preview="showPreview"
      />
      <div v-show="!isPhone" class="divider"></div>
      <TVPanel
        v-show="!isPhone || place === 'tv'"
        ref="tvPanel"
        class="panel tv"
        :style="isPhone ? null : dockSpace"
        @preview="showPreview"
      />
      <!-- At the bottom of the TV list, or above the bar at the bottom of the phone -->
      <div ref="dock" class="dock-place">
        <UploadDock />
      </div>
    </main>

    <BottomNav v-if="isPhone && !phoneSelection" />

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
      :can-install="way !== null"
      @close="showTvModal = false"
      @connected="handleTvConnected"
      @install="showTvModal = false; showInstall = true"
    />

    <InstallSheet
      v-if="showInstall"
      :way="way"
      @close="closeInstall"
      @install="closeInstall(); install()"
    />

    <!-- Toast Notification -->
    <div v-if="toast.show" class="toast" :class="toast.type">
      {{ toast.message }}
      <button v-if="toast.settings" class="toast-action" @click="showTvModal = true">
        Settings
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, provide, onMounted, onUnmounted } from 'vue'
import SourcePanel from './components/SourcePanel.vue'
import TVPanel from './views/TVPanel.vue'
import ImagePreview from './components/ImagePreview.vue'
import TvConnectionModal from './components/TvConnectionModal.vue'
import BottomNav from './components/BottomNav.vue'
import InstallSheet from './components/InstallSheet.vue'
import UploadDock from './components/UploadDock.vue'
import { loadBorderPercent } from './composables/useEditor.js'
import { PLACES, place, dialogOpen } from './composables/useBack.js'
import { isPhone } from './composables/useScreen.js'
import { phoneSelection } from './composables/useSelection.js'
import { tvChanged } from './composables/useTvMarks.js'
import { uploadQueue } from './stores/uploadQueue.js'
import { way, answered, saveAnswer, install } from './composables/useInstall.js'
import { requestJson, jsonBody } from './utils/api.js'
import { shouldOffer } from './utils/install.js'

const tvStatus = ref({ connected: false })
const tvPanel = ref(null)
const previewImage = ref(null)
const previewIsLocal = ref(true)
const showTvModal = ref(false)
const tvChecked = ref(false) // the app knows if it must show the TV dialog
const showInstall = ref(false)
const tvName = ref('')
const toast = ref({ show: false, message: '', type: 'info', settings: false })
const toastTimeout = ref(null)

const placeTitle = computed(() => PLACES.find(p => p.id === place.value).title)

// settings: true adds a button that opens the TV connection dialog
const showToast = (message, type = 'info', { settings = false } = {}) => {
  // Clear any existing timeout to prevent memory leaks
  if (toastTimeout.value) {
    clearTimeout(toastTimeout.value)
  }
  toast.value = { show: true, message, type, settings }
  toastTimeout.value = setTimeout(() => {
    toast.value.show = false
  }, type === 'error' ? 8000 : 4000)
}

const setTvConnected = (connected) => {
  tvStatus.value = { ...tvStatus.value, connected }
}

const refreshTvStatus = async () => {
  try {
    tvStatus.value = await requestJson('/api/tv/status')
  } catch (e) {
    setTvConnected(false)
  }
}

// The TV can go off while the page is in the background
const onVisibilityChange = () => {
  if (document.visibilityState === 'visible' && tvName.value) refreshTvStatus()
}

provide('showToast', showToast)
provide('setTvConnected', setTvConnected)
provide('refreshTvStatus', refreshTvStatus)

const showPreview = (image, isLocal) => {
  previewImage.value = image
  previewIsLocal.value = isLocal
}

const refreshTV = () => {
  tvChanged() // do not wait for the list of the TV
  tvPanel.value?.loadArtwork()
}

uploadQueue.listen({
  // Also after an error: a picture that the TV did not confirm can be there
  finished: refreshTV,
  displayFailed: (message) => showToast(`Could not display the image: ${message}`, 'error')
})

// The lists of pictures end above the upload progress, so that it does not hide the last row
const dock = ref(null)
const dockSpace = ref(null)
const dockObserver = new ResizeObserver(([{ target }]) => {
  dockSpace.value = target.offsetHeight > 0 ? { '--dock-space': `${target.offsetHeight + 16}px` } : null
})

const handleTvConnected = (tv) => {
  showTvModal.value = false
  tvName.value = tv.name
  tvStatus.value = { connected: true }
  showToast(`Connected to ${tv.name}`, 'success')
  // Refresh TV panel
  tvPanel.value?.loadArtwork()
}

// The TV shows a prompt on the first connection. The request waits until the user answers it
const pairTv = async (settings) => {
  showToast('Press Allow on the TV to connect this app', 'info')
  try {
    await requestJson('/api/tv/settings', jsonBody('POST', {
      ip: settings.selected_tv_ip,
      name: settings.selected_tv_name || 'Samsung TV',
      manual_entry: Boolean(settings.manual_entry)
    }))
    handleTvConnected({ name: settings.selected_tv_name || 'Samsung TV' })
  } catch (e) {
    showToast(e.message, 'error', { settings: true })
  }
}

const openTvSettings = () => {
  showTvModal.value = true
}

const offerInstall = computed(() => shouldOffer({
  way: way.value,
  isPhone: isPhone.value,
  answered: answered.value,
  tvChecked: tvChecked.value,
  dialogOpen: showTvModal.value || dialogOpen.value
}))
watch(offerInstall, (offer) => {
  if (offer) showInstall.value = true
})

const closeInstall = () => {
  showInstall.value = false
  saveAnswer()
}

onMounted(async () => {
  dockObserver.observe(dock.value)
  document.addEventListener('visibilitychange', onVisibilityChange)
  loadBorderPercent()

  try {
    const res = await fetch('/api/tv/settings')
    const settings = await res.json()

    if (!settings.configured) {
      showTvModal.value = true
    } else {
      tvName.value = settings.selected_tv_name || ''
      // Check actual connection status
      await refreshTvStatus()
      if (tvStatus.value.needs_pairing) await pairTv(settings)
    }
  } catch (e) {
    console.error('Failed to get TV settings:', e)
    showTvModal.value = true
  } finally {
    tvChecked.value = true
    uploadQueue.restore() // after the pairing: the uploads need the TV
  }
})

onUnmounted(() => {
  dockObserver.disconnect()
  document.removeEventListener('visibilitychange', onVisibilityChange)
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
  /* 0 on a PC. A phone in landscape has the camera at one side. */
  padding-left: env(safe-area-inset-left);
  padding-right: env(safe-area-inset-right);
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 2rem;
  background: #1a1a2e;
  color: white;
}

.header h1 {
  margin: 0;
  font-size: 1.5rem;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.tv-settings-btn {
  position: relative;
  background: none;
  border: none;
  cursor: pointer;
  padding: 0.5rem;
  border-radius: 8px;
  transition: background 0.2s;
}

.tv-settings-btn:hover {
  background: rgba(255, 255, 255, 0.1);
}

.tv-icon {
  font-size: 1.5rem;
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
  grid-column: 1;
  display: grid;
  grid-template-rows: subgrid;
  grid-row: 1 / -1; /* Span all 4 rows */
  overflow: hidden;
  min-height: 0;
}

.panel.tv {
  grid-column: 3;
}

.dock-place {
  grid-area: 3 / 3;
  place-self: end;
  z-index: 10;
  display: flex;
  flex-direction: column;
  width: min(360px, 100% - 32px);
  min-height: 0; /* the list must not make the row higher */
  max-height: calc(100% - 16px);
  margin: 0 16px 16px;
}

/* A phone in landscape has almost no room in that row. The title bar is free between its two ends */
@media (min-width: 768px) and (max-height: 500px) {
  /* The bars use all the height. The page scrolls, so that the pictures have a height too */
  .main {
    grid-template-rows: auto auto minmax(240px, 1fr) auto;
    overflow-y: auto;
  }

  .dock-place {
    position: fixed;
    top: 12px;
    right: calc(76px + env(safe-area-inset-right));
    width: 320px;
    max-height: calc(100dvh - 24px);
    margin: 0;
  }
}

.main.mobile .dock-place {
  position: fixed;
  left: calc(12px + env(safe-area-inset-left));
  right: calc(12px + env(safe-area-inset-right));
  bottom: calc(70px + env(safe-area-inset-bottom));
  width: auto;
  max-height: 50dvh;
  margin: 0;
  justify-self: stretch;
}

.main.mobile .panel {
  display: flex;
  flex-direction: column;
  flex: 1;
}

.divider {
  grid-column: 2;
  grid-row: 1 / -1; /* Span all rows */
  background: #2a2a4e;
}

.toast {
  position: fixed;
  bottom: 2rem;
  left: 50%;
  width: max-content;
  max-width: min(90vw, 600px);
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

@media (max-width: 767.98px) {
  .header {
    flex: none;
    min-height: calc(56px + env(safe-area-inset-top));
    padding: env(safe-area-inset-top) 8px 0 16px;
    border-bottom: 1px solid #2a2a4e;
  }

  .header h1 {
    font-size: 1.1rem;
  }

  .tv-settings-btn {
    min-width: 44px;
    min-height: 44px;
  }

  .selection-header {
    justify-content: flex-start;
    gap: 4px;
    padding-left: 4px;
  }

  .selection-header h1 {
    flex: 1;
    min-width: 0;
    white-space: nowrap;
  }

  .selection-header button {
    min-width: 44px;
    min-height: 44px;
    padding: 0 8px;
    border: none;
    background: none;
    color: #ccc;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
  }

  .selection-header .deselect {
    color: white;
    font-size: 1.5rem;
  }

  /* "Remove from Collection" has two lines on a narrow screen */
  .selection-header .place-action {
    max-width: 112px;
  }

  /* Above the navigation and the upload progress */
  .toast {
    bottom: calc(74px + env(safe-area-inset-bottom) + var(--dock-space, 0px));
  }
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
</style>
