<template>
  <div class="met-panel">
    <div class="panel-header">
      <div v-if="!isMobile" class="header-controls">
        <div class="search-box">
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Search artwork..."
            @input="onSearchInput"
            @keyup.enter="doSearch"
          />
          <button
            v-if="searchQuery"
            class="clear-search"
            @click="clearSearch"
            title="Clear search"
          >&times;</button>
        </div>
        <select v-model="selectedMedium" @change="onFilterChange">
          <option value="Paintings">Paintings</option>
          <option value="Sculpture">Sculpture</option>
          <option value="Photographs">Photographs</option>
          <option value="Drawings">Drawings</option>
          <option value="Prints">Prints</option>
          <option value="Ceramics">Ceramics</option>
          <option value="Textiles">Textiles</option>
          <option value="Furniture">Furniture</option>
          <option value="">All Media</option>
        </select>
        <select v-model="selectedDepartment" @change="onFilterChange">
          <option :value="null">All Departments</option>
          <option
            v-for="dept in departments"
            :key="dept.departmentId"
            :value="dept.departmentId"
          >
            {{ dept.displayName }}
          </option>
        </select>
        <label class="highlights-filter">
          <input
            type="checkbox"
            v-model="highlightsOnly"
            @change="onFilterChange"
          />
          Highlights
        </label>
      </div>

      <div v-else class="mobile-header-controls">
        <div class="mobile-search-row">
          <div class="search-box">
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Search The Met..."
              @input="onSearchInput"
              @keyup.enter="doSearch"
            />
            <button
              v-if="searchQuery"
              type="button"
              class="clear-search"
              @click="clearSearch"
              title="Clear search"
            >&times;</button>
          </div>
          <button
            type="button"
            class="filters-toggle-btn"
            :class="{ active: showMobileFilters || activeFilterCount > 0 }"
            :aria-expanded="showMobileFilters"
            @click="showMobileFilters = !showMobileFilters"
          >
            <span>Filters</span>
            <span v-if="activeFilterCount > 0" class="filter-badge">{{ activeFilterCount }}</span>
          </button>
        </div>

        <div v-if="showMobileFilters" class="mobile-filters-row">
          <select v-model="selectedMedium" aria-label="Medium" @change="onFilterChange">
            <option value="Paintings">Paintings</option>
            <option value="Sculpture">Sculpture</option>
            <option value="Photographs">Photographs</option>
            <option value="Drawings">Drawings</option>
            <option value="Prints">Prints</option>
            <option value="Ceramics">Ceramics</option>
            <option value="Textiles">Textiles</option>
            <option value="Furniture">Furniture</option>
            <option value="">All Media</option>
          </select>
          <select v-model="selectedDepartment" aria-label="Department" @change="onFilterChange">
            <option :value="null">All Departments</option>
            <option
              v-for="dept in departments"
              :key="dept.departmentId"
              :value="dept.departmentId"
            >
              {{ dept.displayName }}
            </option>
          </select>
          <label class="highlights-filter">
            <input
              type="checkbox"
              v-model="highlightsOnly"
              @change="onFilterChange"
            />
            Highlights
          </label>
        </div>
      </div>
    </div>

    <ImageGrid
      :images="artwork"
      :selected-ids="selectedIds"
      :loading="loading"
      :loading-more="loadingMore"
      :is-local="false"
      :has-more-external="hasMore"
      :total-count="totalCount"
      @toggle="toggleSelection"
      @select-all="selectAll"
      @preview="(img) => $emit('preview', img)"
      @load-more="loadMore"
    />

    <ActionBar v-if="!isMobile">
      <template #left>
        <CropSettings
          :has-selection="selectedIds.size > 0"
          :allow-reframe="true"
          :crop="cropPercent"
          :matte="mattePercent"
          :reframe="reframeEnabled"
          :even-matte="evenMatte"
          :initialized="settingsInitialized"
          @change="setSettings"
          @preview="loadPreviews"
        />
      </template>
      <button
        class="secondary"
        :disabled="selectedIds.size === 0"
        @click="showCollectionPicker = true"
      >
        + Collection
      </button>
      <button
        class="secondary"
        :disabled="selectedIds.size === 0 || uploading"
        @click="upload(false)"
      >
        Upload ({{ selectedIds.size }})
      </button>
      <button
        class="primary"
        :disabled="selectedIds.size === 0 || uploading"
        @click="upload(true)"
      >
        Upload & Display
      </button>
    </ActionBar>

    <template v-else>
      <div class="mobile-footer">
        <span class="selected-count">{{ selectedIds.size }} selected</span>
        <button
          type="button"
          class="framing-btn"
          aria-label="Framing and upload options"
          title="Framing & Options"
          @click="showFramingSheet = true"
        >
          ⚙️
        </button>
        <button
          type="button"
          class="secondary"
          :disabled="selectedIds.size === 0"
          @click="showCollectionPicker = true"
        >
          + Collection
        </button>
        <button
          type="button"
          class="primary"
          :disabled="selectedIds.size === 0 || uploading"
          @click="upload(true)"
        >
          Upload & Display
        </button>
      </div>

      <MobileFramingSheet
        :open="showFramingSheet"
        :has-selection="selectedIds.size > 0"
        :allow-reframe="true"
        :crop="cropPercent"
        :matte="mattePercent"
        :reframe="reframeEnabled"
        :even-matte="evenMatte"
        :initialized="settingsInitialized"
        @close="showFramingSheet = false"
        @change="setSettings"
        @preview="loadPreviews"
      >
        <button
          type="button"
          class="secondary"
          :disabled="selectedIds.size === 0 || uploading"
          @click="handleMobileUploadOnly"
        >
          Upload ({{ selectedIds.size }})
        </button>
      </MobileFramingSheet>
    </template>

    <PreviewModal
      v-if="showPreview"
      :previews="previews"
      :crop-percent="cropPercent"
      :matte-percent="mattePercent"
      :loading="previewLoading"
      :reframe-enabled="reframeEnabled"
      :even-matte="evenMatte"
      :selected-paths="selectedMetKeys"
      :image-url="singleSelectedMetImageUrl"
      :reframe-key="singleSelectedMetKey"
      @close="showPreview = false"
      @upload="uploadFromPreview"
      @offset-change="onReframeOffsetChange"
    />

    <ResolutionWarning
      v-if="showResolutionWarning"
      :images="lowResImages"
      @confirm="confirmUpload"
      @cancel="showResolutionWarning = false"
    />

    <CollectionPicker
      v-if="showCollectionPicker"
      :items="selectedItemsForCollection"
      @close="showCollectionPicker = false"
      @added="onAddedToCollection"
    />
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import ImageGrid from '../components/ImageGrid.vue'
import ActionBar from '../components/ActionBar.vue'
import CropSettings from '../components/CropSettings.vue'
import MobileFramingSheet from '../components/MobileFramingSheet.vue'
import PreviewModal from '../components/PreviewModal.vue'
import ResolutionWarning from '../components/ResolutionWarning.vue'
import CollectionPicker from '../components/CollectionPicker.vue'
import { useBreakpoint } from '../composables/useBreakpoint'

const emit = defineEmits(['uploaded', 'preview'])

const { isMobile } = useBreakpoint()

// Read initial values from URL
const getInitialParams = () => {
  const params = new URLSearchParams(window.location.search)
  return {
    q: params.get('q') || '',
    medium: params.get('medium') || 'Paintings',
    department: params.get('department') ? parseInt(params.get('department')) : null,
    highlights: params.get('highlights') !== 'false' // default true
  }
}

const initialParams = getInitialParams()

const departments = ref([])
const selectedDepartment = ref(initialParams.department)
const selectedMedium = ref(initialParams.medium)
const highlightsOnly = ref(initialParams.highlights)
const artwork = ref([])
const selectedIds = ref(new Set())
const loading = ref(false)
const loadingMore = ref(false)
const uploading = ref(false)
const cropPercent = ref(0)
const mattePercent = ref(10)
const reframeEnabled = ref(false)
const evenMatte = ref(false)
const reframeOffsets = ref({})  // str(object_id) -> {x, y, zoom}
const settingsInitialized = ref(false)
const showPreview = ref(false)
const previewLoading = ref(false)
const previews = ref([])
const currentPage = ref(1)
const hasMore = ref(false)
const totalCount = ref(0)
const showMobileFilters = ref(false)
const showFramingSheet = ref(false)

const activeFilterCount = computed(() => {
  let count = 0
  if (selectedMedium.value !== 'Paintings') count++
  if (selectedDepartment.value !== null) count++
  if (!highlightsOnly.value) count++
  return count
})

// Search state
const searchQuery = ref(initialParams.q)
const activeSearch = ref(initialParams.q)
let searchDebounceTimer = null

// Collection picker state
const showCollectionPicker = ref(false)

// Computed property for collection items (Met items use object_id)
const selectedItemsForCollection = computed(() => {
  return Array.from(selectedIds.value).map(object_id => ({
    type: 'met',
    object_id
  }))
})

const selectedMetKeys = computed(() =>
  Array.from(selectedIds.value).map(id => String(id))
)

const singleSelectedMetKey = computed(() =>
  selectedMetKeys.value.length === 1 ? selectedMetKeys.value[0] : ''
)

const singleSelectedMetImageUrl = computed(() => {
  if (selectedIds.value.size !== 1) return ''
  const id = Array.from(selectedIds.value)[0]
  const item = artwork.value.find(a => a.object_id === id)
  return item ? (item.image_url_small || item.image_url || '') : ''
})

// Update URL with current filter state
const updateUrl = () => {
  const params = new URLSearchParams(window.location.search)
  params.set('tab', 'met')

  if (activeSearch.value) {
    params.set('q', activeSearch.value)
  } else {
    params.delete('q')
  }

  if (selectedMedium.value) {
    params.set('medium', selectedMedium.value)
  } else {
    params.delete('medium')
  }

  if (selectedDepartment.value) {
    params.set('department', selectedDepartment.value)
  } else {
    params.delete('department')
  }

  if (!highlightsOnly.value) {
    params.set('highlights', 'false')
  } else {
    params.delete('highlights')
  }

  const newUrl = `${window.location.pathname}?${params.toString()}`
  window.history.replaceState({}, '', newUrl)
}

const showResolutionWarning = ref(false)
const pendingUpload = ref({ display: false })

// TV resolution threshold
const TV_WIDTH = 3840
const TV_HEIGHT = 2160

const lowResImages = computed(() => {
  return artwork.value.filter(img =>
    selectedIds.value.has(img.object_id) &&
    (img.width < TV_WIDTH || img.height < TV_HEIGHT)
  )
})

const loadDepartments = async () => {
  try {
    const res = await fetch('/api/met/departments')
    const data = await res.json()
    departments.value = data.departments || []
  } catch (e) {
    console.error('Failed to load departments:', e)
  }
}

let activeAbortController = null
let activeRequestId = 0

const loadArtwork = async (append = false) => {
  if (activeAbortController) {
    activeAbortController.abort()
  }
  const abortController = new AbortController()
  activeAbortController = abortController
  const requestId = ++activeRequestId

  if (!append) {
    currentPage.value = 1
    artwork.value = []
    totalCount.value = 0
  }

  if (append) {
    loadingMore.value = true
  } else {
    loading.value = true
  }

  try {
    let endpoint

    if (activeSearch.value) {
      // Search mode
      const params = new URLSearchParams({
        q: activeSearch.value,
        page: currentPage.value
      })
      if (selectedDepartment.value) {
        params.set('department_id', selectedDepartment.value)
      }
      if (selectedMedium.value) {
        params.set('medium', selectedMedium.value)
      }
      if (highlightsOnly.value) {
        params.set('highlights', 'true')
      }
      endpoint = `/api/met/search?${params}`
    } else if (selectedMedium.value) {
      // Medium browse mode (default: Paintings)
      const params = new URLSearchParams({
        page: currentPage.value
      })
      if (selectedDepartment.value) {
        params.set('department_id', selectedDepartment.value)
      }
      if (highlightsOnly.value) {
        params.set('highlights', 'true')
      }
      endpoint = `/api/met/medium/${encodeURIComponent(selectedMedium.value)}?${params}`
    } else if (selectedDepartment.value) {
      // Department browse mode
      const params = new URLSearchParams({
        department_id: selectedDepartment.value,
        page: currentPage.value
      })
      if (highlightsOnly.value) {
        params.set('highlights', 'true')
      }
      endpoint = `/api/met/objects?${params}`
    } else {
      // All artworks (no filter) - use highlights endpoint
      endpoint = `/api/met/highlights?page=${currentPage.value}`
    }

    const res = await fetch(endpoint, { signal: abortController.signal })
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`)
    }
    if (requestId !== activeRequestId) return
    const data = await res.json()
    if (requestId !== activeRequestId) return

    // Transform for ImageGrid compatibility
    const newArtwork = (data.objects || []).map(obj => ({
      ...obj,
      content_id: `met_${obj.object_id}`,
      thumbnail: obj.image_url_small || obj.image_url,
      path: null
    }))

    if (append) {
      const existingIds = new Set(artwork.value.map(a => a.object_id))
      const uniqueNew = newArtwork.filter(a => !existingIds.has(a.object_id))
      artwork.value = [...artwork.value, ...uniqueNew]
    } else {
      artwork.value = newArtwork
      selectedIds.value = new Set()
    }

    hasMore.value = Boolean(data.has_more)
    totalCount.value = hasMore.value ? (data.total || artwork.value.length) : artwork.value.length
  } catch (e) {
    if (append && currentPage.value > 1) {
      currentPage.value--
    }
    if (e.name !== 'AbortError') {
      console.error('Failed to load artwork:', e)
    }
  } finally {
    if (requestId === activeRequestId) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

// Search functions
const onSearchInput = () => {
  // Debounce search input
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer)
  }
  searchDebounceTimer = setTimeout(() => {
    doSearch()
  }, 500)
}

const doSearch = () => {
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
  activeSearch.value = searchQuery.value.trim()
  updateUrl()
  loadArtwork()
}

const clearSearch = () => {
  searchQuery.value = ''
  activeSearch.value = ''
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
  updateUrl()
  loadArtwork()
}

const onFilterChange = () => {
  updateUrl()
  loadArtwork()
}

const loadMore = async () => {
  if (hasMore.value && !loading.value && !loadingMore.value) {
    currentPage.value++
    await loadArtwork(true)
  }
}

const toggleSelection = (image) => {
  const newSet = new Set(selectedIds.value)
  const id = image.object_id
  if (newSet.has(id)) {
    newSet.delete(id)
  } else {
    newSet.add(id)
  }
  selectedIds.value = newSet
}

const selectAll = (checked) => {
  if (checked) {
    selectedIds.value = new Set(artwork.value.map(a => a.object_id))
  } else {
    selectedIds.value = new Set()
  }
}

const setSettings = (settings) => {
  cropPercent.value = settings.crop
  mattePercent.value = settings.matte
  reframeEnabled.value = settings.reframe || false
  evenMatte.value = settings.evenMatte || false
  settingsInitialized.value = true
}

const onReframeOffsetChange = (key, offsetX, offsetY, zoom = 1.0) => {
  reframeOffsets.value = {
    ...reframeOffsets.value,
    [String(key)]: { x: offsetX, y: offsetY, zoom }
  }
}

const handleMobileUploadOnly = () => {
  showFramingSheet.value = false
  upload(false)
}

// Get actual image dimensions by loading it
const getImageDimensions = (url) => {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => resolve({ width: img.naturalWidth, height: img.naturalHeight })
    img.onerror = () => resolve({ width: 0, height: 0 })
    img.src = url
  })
}

// Fetch real dimensions for images with unknown resolution
const fetchMissingDimensions = async () => {
  const selectedArtwork = artwork.value.filter(img =>
    selectedIds.value.has(img.object_id)
  )

  for (const img of selectedArtwork) {
    if (!img.width || !img.height) {
      const dims = await getImageDimensions(img.image_url)
      img.width = dims.width
      img.height = dims.height
    }
  }
}

const upload = async (display) => {
  if (selectedIds.value.size === 0) return

  // Fetch real dimensions for images with unknown resolution
  await fetchMissingDimensions()

  // Check for low resolution images
  if (lowResImages.value.length > 0) {
    pendingUpload.value = { display }
    showResolutionWarning.value = true
    return
  }

  await doUpload(display)
}

const loadPreviews = async () => {
  if (selectedIds.value.size === 0) return

  showPreview.value = true
  previewLoading.value = false
  previews.value = []
  reframeOffsets.value = {}

  // Single-image reframe uses the interactive drag/zoom canvas directly
  if (reframeEnabled.value && selectedIds.value.size === 1) {
    previewLoading.value = false
    return
  }

  previewLoading.value = true

  try {
    const res = await fetch('/api/met/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        object_ids: Array.from(selectedIds.value),
        crop_percent: cropPercent.value,
        matte_percent: mattePercent.value,
        reframe_enabled: reframeEnabled.value,
        reframe_offsets: reframeOffsets.value,
        even_matte: evenMatte.value
      })
    })
    const data = await res.json()
    previews.value = data.previews || []
  } catch (e) {
    console.error('Preview failed:', e)
  } finally {
    previewLoading.value = false
  }
}

const uploadFromPreview = async () => {
  showPreview.value = false
  await doUpload(false)
}

const confirmUpload = async () => {
  showResolutionWarning.value = false
  await doUpload(pendingUpload.value.display)
}

const doUpload = async (display) => {
  uploading.value = true
  try {
    const res = await fetch('/api/met/upload', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        object_ids: Array.from(selectedIds.value),
        crop_percent: cropPercent.value,
        matte_percent: mattePercent.value,
        display,
        reframe_enabled: reframeEnabled.value,
        reframe_offsets: reframeOffsets.value,
        even_matte: evenMatte.value
      })
    })
    const data = await res.json()
    console.log('Upload results:', data)
    selectedIds.value = new Set()
    emit('uploaded')
  } catch (e) {
    console.error('Upload failed:', e)
  } finally {
    uploading.value = false
  }
}

const onAddedToCollection = (collection) => {
  console.log(`Added ${selectedIds.value.size} items to collection: ${collection.name}`)
}

onMounted(() => {
  loadDepartments()
  loadArtwork()
})

defineExpose({ loadMore, hasMore })
</script>

<style scoped>
.met-panel {
  display: contents; /* Let children participate in parent subgrid */
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem;
  border-bottom: 1px solid #2a2a4e;
  flex-wrap: wrap;
  gap: 0.5rem;
  background: #12121f;
}

.panel-header h2 {
  font-size: 1.1rem;
  margin: 0;
}

.header-controls {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  flex-wrap: wrap;
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-box input {
  padding: 0.4rem 1.8rem 0.4rem 0.6rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
  width: 180px;
  font-size: 0.9rem;
}

.search-box input::placeholder {
  color: #666;
}

.search-box input:focus {
  outline: none;
  border-color: #4a90d9;
}

.clear-search {
  position: absolute;
  right: 4px;
  background: transparent;
  border: none;
  color: #888;
  font-size: 1.2rem;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}

.clear-search:hover {
  color: white;
}

.header-controls select {
  padding: 0.4rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
}

.highlights-filter {
  display: flex;
  align-items: center;
  gap: 0.3rem;
  cursor: pointer;
  white-space: nowrap;
  font-size: 0.9rem;
  color: #ccc;
}

.highlights-filter input {
  width: 16px;
  height: 16px;
  cursor: pointer;
}

.mobile-header-controls {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  width: 100%;
}

.mobile-search-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
}

.mobile-search-row .search-box {
  flex: 1;
  min-width: 0;
}

.mobile-search-row .search-box input {
  width: 100%;
  min-height: 40px;
  font-size: 1rem;
}

.filters-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  min-height: 40px;
  padding: 0 0.75rem;
  border-radius: 6px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: #ddd;
  font-size: 0.88rem;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
}

.filters-toggle-btn.active {
  border-color: #4a90d9;
  background: rgba(74, 144, 217, 0.2);
  color: white;
}

.filter-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 9px;
  background: #4a90d9;
  color: white;
  font-size: 0.72rem;
  font-weight: 600;
}

.mobile-filters-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
}

.mobile-filters-row select {
  flex: 1 1 130px;
  min-width: 0;
  min-height: 40px;
  padding: 0.4rem 0.6rem;
  border-radius: 6px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
  font-size: 1rem;
}

.mobile-filters-row .highlights-filter {
  min-height: 40px;
  padding: 0 0.35rem;
  font-size: 0.9rem;
}

.mobile-filters-row .highlights-filter input {
  width: 18px;
  height: 18px;
}

.mobile-footer {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.5rem 0.75rem;
  background: #1a1a2e;
  border-top: 1px solid #2a2a4e;
  flex-shrink: 0;
}

.mobile-footer .selected-count {
  flex: 1;
  min-width: 0;
  font-size: 0.82rem;
  color: #a0a0be;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mobile-footer button {
  min-height: 40px;
  border-radius: 6px;
  border: none;
  font-size: 0.82rem;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  transition: opacity 0.2s;
}

.mobile-footer button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.mobile-footer .framing-btn {
  min-width: 40px;
  padding: 0 0.5rem;
  background: #2a2a4e;
  color: white;
  font-size: 1.1rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.mobile-footer .secondary {
  padding: 0 0.6rem;
  background: #3a3a5e;
  color: white;
}

.mobile-footer .primary {
  padding: 0 0.75rem;
  background: #4a90d9;
  color: white;
  font-weight: 600;
}

/* Mobile responsiveness */
@media (max-width: 767px) {
  .panel-header {
    padding: 0.6rem 0.75rem;
  }
}
</style>
