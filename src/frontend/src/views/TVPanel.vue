<template>
  <div class="tv-panel">
    <!-- Row 1: Tabs placeholder to align with source tabs -->
    <div class="tabs-placeholder">
      <span class="placeholder-text">&nbsp;</span>
    </div>

    <!-- Row 2: Panel header with slideshow controls -->
    <div class="panel-header">
      <div class="header-left">
        <h2>TV Artwork</h2>
        <!-- Slideshow controls inline (only visible when TV connected) -->
        <div v-if="connected" class="slideshow-inline">
          <label class="toggle-label">
            <input
              type="checkbox"
              v-model="slideshowEnabled"
              @change="updateSlideshow"
              :disabled="slideshowLoading"
            />
            <span>Slideshow</span>
          </label>
          <template v-if="slideshowEnabled">
            <select v-model.number="slideshowDuration" @change="updateSlideshow" :disabled="slideshowLoading" class="duration-select">
              <option v-for="minutes in durations" :key="minutes" :value="minutes">{{ durationLabel(minutes) }}</option>
            </select>
            <label class="toggle-label">
              <input
                type="checkbox"
                v-model="slideshowShuffle"
                @change="updateSlideshow"
                :disabled="slideshowLoading"
              />
              <span>Shuffle</span>
            </label>
          </template>
        </div>
      </div>
      <div class="list-settings">
        <SortSelect v-model="sortOrder" :orders="SORT_ORDERS" />
        <button class="refresh-btn" @click="loadArtwork" :disabled="loading">
          Refresh
        </button>
      </div>
    </div>

    <!-- Row 3: Image grid -->
    <ImageGrid
      :images="shownArtwork"
      :selected-ids="selectedIds"
      :current-id="currentId"
      :loading="loading"
      :is-local="false"
      :error="loadError"
      @retry="loadArtwork"
      @toggle="toggleSelection"
      @select-all="selectAll"
      @preview="(img) => $emit('preview', img, false)"
    />

    <!-- Row 4: Action bar -->
    <ActionBar v-if="!isPhone">
      <template #left>
        <span class="selected-count">{{ selectedIds.size }} selected</span>
      </template>
      <button
        class="secondary"
        :disabled="selectedIds.size !== 1"
        @click="setAsCurrent"
      >
        Display
      </button>
      <button
        class="danger"
        :disabled="selectedIds.size === 0 || deleting"
        @click="deleteSelected"
      >
        Delete ({{ selectedIds.size }})
      </button>
    </ActionBar>
    <ActionBar v-else-if="selectedIds.size > 0">
      <button class="danger" :disabled="deleting" @click="deleteSelected">
        Delete ({{ selectedIds.size }})
      </button>
      <button class="primary" :disabled="selectedIds.size !== 1" @click="setAsCurrent">
        Display
      </button>
    </ActionBar>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, inject } from 'vue'
import ImageGrid from '../components/ImageGrid.vue'
import ActionBar from '../components/ActionBar.vue'
import SortSelect from '../components/SortSelect.vue'
import { isPhone } from '../composables/useScreen.js'
import { useSelection } from '../composables/useSelection.js'
import { useStored } from '../composables/useStored.js'
import { tvChanged } from '../composables/useTvMarks.js'
import { requestJson, jsonBody, itemCount } from '../utils/api.js'
import { sortTv } from '../utils/sort.js'

const SORT_ORDERS = ['newest', 'oldest']

defineEmits(['preview'])
const showToast = inject('showToast')
const setTvConnected = inject('setTvConnected')
const refreshTvStatus = inject('refreshTvStatus')

const artwork = ref([])
const currentId = ref(null)
const selectedIds = ref(new Set())
const loading = ref(false)
const loadError = ref(null)
const deleting = ref(false)
const sortOrder = useStored('tv-sort', SORT_ORDERS)
const shownArtwork = computed(() => sortTv(artwork.value, sortOrder.value))

// Slideshow state
const connected = ref(false)
const slideshowEnabled = ref(false)
const slideshowDuration = ref(15)
const slideshowShuffle = ref(true)
const slideshowLoading = ref(false)

// The TV can have another value, set with its remote control or the phone app
const durations = computed(() =>
  [...new Set([5, 10, 15, 30, 60, slideshowDuration.value])].sort((a, b) => a - b)
)

const durationLabel = (minutes) => {
  if (minutes % 1440 === 0) return itemCount(minutes / 1440, 'day')
  if (minutes % 60 === 0) return `${minutes / 60} hr`
  return `${minutes} min`
}

const loadArtwork = async () => {
  loading.value = true
  try {
    const [artData, currentData] = await Promise.all([
      requestJson('/api/tv/artwork'),
      requestJson('/api/tv/artwork/current')
    ])

    // The same object for the same picture, so that the grid keeps the place of the user
    const known = new Map(artwork.value.map(a => [a.content_id, a]))
    artwork.value = (artData.artwork || []).map(a => Object.assign(known.get(a.content_id) ?? {}, a))
    currentId.value = currentData?.content_id || null
    // The upload queue also loads the list, while the user selects pictures here
    const ids = new Set(artwork.value.map(a => a.content_id))
    selectedIds.value = new Set([...selectedIds.value].filter(id => ids.has(id)))
    loadError.value = null
    connected.value = true
    setTvConnected(true)

    // Load slideshow status when we successfully connect
    await loadSlideshowStatus()
  } catch (e) {
    console.error('Failed to load TV artwork:', e)
    artwork.value = []
    currentId.value = null
    selectedIds.value = new Set()
    loadError.value = `Could not load the artwork from the TV: ${e.message}`
    connected.value = false
    setTvConnected(false)
  } finally {
    loading.value = false
    // The server now knows what is on the TV
    tvChanged()
  }
}

const loadSlideshowStatus = async () => {
  try {
    const data = await requestJson('/api/tv/slideshow')
    if (!data.error) {
      // value: "off" or the minutes as text. type: "slideshow" or "shuffleslideshow"
      const minutes = parseInt(data.value)
      slideshowEnabled.value = minutes > 0
      if (minutes > 0) {
        slideshowDuration.value = minutes
        slideshowShuffle.value = data.type === 'shuffleslideshow'
      }
    }
  } catch (e) {
    console.error('Failed to load slideshow status:', e)
  }
}

const updateSlideshow = async () => {
  slideshowLoading.value = true
  try {
    await requestJson('/api/tv/slideshow', jsonBody('POST', {
      enabled: slideshowEnabled.value,
      duration: slideshowDuration.value,
      shuffle: slideshowShuffle.value
    }))
  } catch (e) {
    console.error('Failed to update slideshow:', e)
    showToast(`Could not change the slideshow: ${e.message}`, 'error', { settings: true })
    refreshTvStatus()
    // Show what the TV has, not what the user asked for
    await loadSlideshowStatus()
  } finally {
    slideshowLoading.value = false
  }
}

const toggleSelection = (image) => {
  const newSet = new Set(selectedIds.value)
  if (newSet.has(image.content_id)) {
    newSet.delete(image.content_id)
  } else {
    newSet.add(image.content_id)
  }
  selectedIds.value = newSet
}

const selectAll = (checked) => {
  if (checked) {
    selectedIds.value = new Set(artwork.value.map(a => a.content_id))
  } else {
    selectedIds.value = new Set()
  }
}

useSelection('tv', selectedIds, { selectAll })

const setAsCurrent = async () => {
  const contentId = Array.from(selectedIds.value)[0]
  if (!contentId) return

  try {
    await requestJson('/api/tv/artwork/current', jsonBody('POST', { content_id: contentId }))
    currentId.value = contentId
    selectedIds.value = new Set()
  } catch (e) {
    console.error('Failed to set current artwork:', e)
    showToast(`Could not display the image: ${e.message}`, 'error', { settings: true })
    refreshTvStatus()
  }
}

const deleteSelected = async () => {
  const ids = Array.from(selectedIds.value)
  if (ids.length === 0) return
  if (!confirm(`Delete ${itemCount(ids.length, 'image')} from the TV? This cannot be undone.`)) return

  deleting.value = true
  const errors = []
  try {
    for (const contentId of ids) {
      try {
        await requestJson(`/api/tv/artwork/${encodeURIComponent(contentId)}`, { method: 'DELETE' })
      } catch (e) {
        console.error('Failed to delete artwork:', contentId, e)
        errors.push(e.message)
      }
    }
    if (errors.length > 0) {
      showToast(`${errors.length} of ${itemCount(ids.length, 'image')} not deleted: ${errors[0]}`, 'error', { settings: true })
    }
    selectedIds.value = new Set()
    await loadArtwork()
  } finally {
    deleting.value = false
  }
}

onMounted(loadArtwork)

defineExpose({ loadArtwork })
</script>

<style scoped>
.tv-panel {
  display: contents; /* Let children participate in parent subgrid */
}

/* Row 1: Placeholder to align with source-tabs */
.tabs-placeholder {
  display: flex;
  background: #1a1a2e;
  border-bottom: 1px solid #2a2a4e;
}

/* Match source-tabs button styling exactly for same height */
.placeholder-text {
  padding: 0.75rem;
  font-size: 0.9rem;
}

/* Row 2: Panel header */
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid #2a2a4e;
  background: #12121f;
  gap: 1rem;
  flex-wrap: wrap;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 1.5rem;
  flex-wrap: wrap;
}

.panel-header h2 {
  font-size: 1.1rem;
  margin: 0;
}

.slideshow-inline {
  display: flex;
  align-items: center;
  gap: 1rem;
  font-size: 0.85rem;
  color: #ccc;
}

.duration-select {
  padding: 0.25rem 0.4rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
  font-size: 0.85rem;
  cursor: pointer;
}

.duration-select:focus {
  outline: none;
  border-color: #4a90d9;
}

.duration-select:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.list-settings {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

@media (min-width: 768px) {
  .list-settings :deep(select) {
    padding: 0.25rem 0.4rem;
  }
}

.refresh-btn {
  padding: 0.4rem 0.8rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: transparent;
  color: #aaa;
  cursor: pointer;
}

.refresh-btn:hover:not(:disabled) {
  background: #2a2a4e;
}

.selected-count {
  color: #888;
  font-size: 0.9rem;
}

/* Toggle label for slideshow checkboxes */
.toggle-label {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  cursor: pointer;
}

.toggle-label input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
}

/* On a phone, the header of the app shows the name, and there are no tabs to align with */
@media (max-width: 767.98px) {
  .tabs-placeholder,
  .panel-header h2 {
    display: none;
  }

  .panel-header {
    padding: 8px 12px;
    gap: 8px;
  }

  .slideshow-inline {
    gap: 8px;
  }

  .toggle-label {
    gap: 4px;
  }

  .refresh-btn {
    padding: 0 8px;
  }

  .toggle-label,
  .duration-select,
  .refresh-btn {
    min-height: 44px;
  }
}

@media (max-width: 374.98px) {
  .slideshow-inline,
  .duration-select {
    font-size: 12px;
  }

  .slideshow-inline {
    gap: 6px;
  }

  .duration-select {
    padding: 0 2px;
  }
}
</style>
