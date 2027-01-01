<template>
  <div class="met-panel">
    <div class="panel-header">
      <div class="header-controls">
        <div class="search-box">
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Search artwork..."
            @input="onSearchInput"
            @keyup.enter="submit"
          />
          <button
            v-if="searchQuery"
            class="clear-search"
            @click="clearSearch"
            title="Clear search"
          >&times;</button>
        </div>
        <select v-model="filters.medium" @change="onFilterChange('medium')">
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
        <select v-model="selectedDepartment" @change="submit">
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
            v-model="filters.highlights"
            @change="onFilterChange('highlights')"
          />
          Highlights
        </label>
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
      :error="loadError"
      @retry="loadArtwork()"
      @toggle="toggleSelection"
      @select-all="selectAll"
      @preview="(img) => $emit('preview', img)"
      @load-more="loadMore"
    />

    <SelectionActions
      v-if="isPhone && selectedIds.size > 0"
      :count="selectedIds.size"
      :uploading="uploading"
      @preview="openPreview"
      @upload="upload"
    />
    <ActionBar v-if="!isPhone">
      <template #left>
        <CropSettings
          v-model:crop="cropPercent"
          v-model:matte="mattePercent"
          :has-selection="selectedIds.size > 0"
          :allow-reframe="false"
          @preview="openPreview"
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

    <PhonePreview
      v-if="showPreview && isPhone"
      v-model:index="previewIndex"
      v-model:crop="cropPercent"
      v-model:matte="mattePercent"
      :pictures="selectedPictures"
      :uploading="uploading"
      @close="showPreview = false"
      @upload="uploadFromPreview"
    />
    <PreviewModal
      v-else-if="showPreview"
      :previews="previews"
      :crop-percent="cropPercent"
      :matte-percent="mattePercent"
      :loading="previewLoading"
      @close="showPreview = false"
      @upload="uploadFromPreview(false)"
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
import { ref, onMounted, computed, inject } from 'vue'
import ImageGrid from '../components/ImageGrid.vue'
import ActionBar from '../components/ActionBar.vue'
import CropSettings from '../components/CropSettings.vue'
import PreviewModal from '../components/PreviewModal.vue'
import PhonePreview from '../components/PhonePreview.vue'
import SelectionActions from '../components/SelectionActions.vue'
import ResolutionWarning from '../components/ResolutionWarning.vue'
import CollectionPicker from '../components/CollectionPicker.vue'
import { setUrlParams } from '../composables/useBack.js'
import { useProcessing } from '../composables/useProcessing.js'
import { isPhone } from '../composables/useScreen.js'
import { useSelection } from '../composables/useSelection.js'
import { useTvMarks } from '../composables/useTvMarks.js'
import { filtersFor, readUrl, urlParams } from '../utils/metFilters.js'
import { requestJson, jsonBody, uploadOutcome, itemCount } from '../utils/api.js'

const emit = defineEmits(['uploaded', 'preview'])
const showToast = inject('showToast')
const refreshTvStatus = inject('refreshTvStatus')

const initial = readUrl(window.location.search)

const departments = ref([])
const selectedDepartment = ref(initial.department)
const filters = ref(initial.filters)
const userSet = initial.userSet // the filters that the user changed
const artwork = ref([])
const selectedIds = ref(new Set())
const loading = ref(false)
const loadError = ref(null)
const loadingMore = ref(false)
const uploading = ref(false)
const currentPage = ref(1)
const hasMore = ref(false)
const totalCount = ref(0)

// Search state
const searchQuery = ref(initial.q)
const activeSearch = ref(initial.q)
let searchDebounceTimer = null

// Collection picker state
const showCollectionPicker = ref(false)

// Computed property for collection items (Met items use object_id)
const selectedItemsForCollection = computed(() => {
  return artwork.value
    .filter(img => selectedIds.value.has(img.object_id))
    .map(({ object_id, image_url, image_url_small }) => ({
      type: 'met',
      object_id,
      image_url,
      image_url_small
    }))
})

const selectedPictures = computed(() =>
  artwork.value
    .filter(img => selectedIds.value.has(img.object_id))
    .map(img => ({
      key: img.object_id,
      name: img.title,
      src: img.thumbnail,
      width: img.width,
      height: img.height
    }))
)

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

// Without a search text, the same endpoint lists all artworks that match the filters
const fetchPage = (page) => {
  const params = new URLSearchParams({ page })
  if (activeSearch.value) params.set('q', activeSearch.value)
  if (selectedDepartment.value) params.set('department_id', selectedDepartment.value)
  if (filters.value.medium) params.set('medium', filters.value.medium)
  if (filters.value.highlights) params.set('highlights', 'true')
  return requestJson(`/api/met/search?${params}`)
}

let searchNumber = 0

const loadArtwork = async (append = false) => {
  if (!append) {
    searchNumber++
    currentPage.value = 1
    artwork.value = []
    selectedIds.value = new Set()
    totalCount.value = 0
  }
  const number = searchNumber

  loadingMore.value = append
  loading.value = !append

  try {
    const data = await fetchPage(currentPage.value)
    // The user started another search in the meantime
    if (number !== searchNumber) return
    loadError.value = null

    // Transform for ImageGrid compatibility
    const newArtwork = (data.objects || []).map(obj => ({
      ...obj,
      content_id: `met_${obj.object_id}`,
      thumbnail: obj.image_url_small || obj.image_url,
      path: null
    }))

    if (append) {
      artwork.value = [...artwork.value, ...newArtwork]
    } else {
      artwork.value = newArtwork
    }

    if (data.skipped > 0) {
      showToast(`${itemCount(data.skipped, 'image')} could not load: the museum limits the number of requests`, 'error')
    }

    hasMore.value = data.has_more
    totalCount.value = data.total || artwork.value.length
  } catch (e) {
    console.error('Failed to load artwork:', e)
    if (number !== searchNumber) return
    if (append) {
      // The page did not load: a new scroll must ask for the same page
      currentPage.value--
      showToast(`Could not load more artwork: ${e.message}`, 'error')
    } else {
      hasMore.value = false
      loadError.value = `Could not load the artwork: ${e.message}`
    }
  } finally {
    if (number === searchNumber) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

useTvMarks('met', {
  load: async () => {
    const objects = []
    for (let page = 1; page <= currentPage.value; page++) {
      objects.push(...(await fetchPage(page)).objects)
    }
    return objects
  },
  items: () => artwork.value,
  key: (object) => object.object_id
})

// Search functions
const onSearchInput = () => {
  // Debounce search input
  clearTimeout(searchDebounceTimer)
  searchDebounceTimer = setTimeout(() => {
    submit()
  }, 500)
}

// Applies the search text and the filters
const submit = () => {
  clearTimeout(searchDebounceTimer)
  activeSearch.value = searchQuery.value.trim()
  filters.value = filtersFor(activeSearch.value, filters.value, userSet)
  setUrlParams(urlParams(activeSearch.value, selectedDepartment.value, filters.value))
  loadArtwork()
}

const clearSearch = () => {
  searchQuery.value = ''
  submit()
}

// The user set this filter, so it also applies to the next search text
const onFilterChange = (name) => {
  userSet[name] = true
  submit()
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

useSelection('met', selectedIds, {
  selectAll,
  action: { label: '+ Collection', run: () => { showCollectionPicker.value = true } }
})

const {
  cropPercent, mattePercent,
  showPreview, previewIndex, previewLoading, previews, openPreview
} = useProcessing(selectedIds, async () => {
  const data = await requestJson('/api/met/preview', jsonBody('POST', {
    object_ids: Array.from(selectedIds.value),
    crop_percent: cropPercent.value,
    matte_percent: mattePercent.value
  }))
  return data.previews || []
})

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

const uploadFromPreview = async (display) => {
  showPreview.value = false
  await upload(display)
}

const confirmUpload = async () => {
  showResolutionWarning.value = false
  await doUpload(pendingUpload.value.display)
}

const doUpload = async (display) => {
  uploading.value = true
  try {
    const data = await requestJson('/api/met/upload', jsonBody('POST', {
      object_ids: Array.from(selectedIds.value),
      crop_percent: cropPercent.value,
      matte_percent: mattePercent.value,
      display
    }))
    const { failed, message, type } = uploadOutcome(data.results)
    // Failed images stay selected, so that a new try needs one click
    selectedIds.value = new Set(failed.map(r => r.object_id))
    showToast(message, type)
    if (failed.length > 0) refreshTvStatus()
    emit('uploaded')
  } catch (e) {
    console.error('Upload failed:', e)
    showToast(`Upload failed: ${e.message}`, 'error', { settings: true })
    refreshTvStatus()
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

/* Mobile responsiveness */
@media (max-width: 600px) {
  .panel-header {
    flex-direction: column;
    align-items: stretch;
  }

  .panel-header h2 {
    margin-bottom: 0.5rem;
  }

  .header-controls {
    justify-content: flex-start;
  }

  .search-box {
    flex: 1;
    min-width: 0;
  }

  .search-box input {
    width: 100%;
  }

  .header-controls select {
    flex: 1;
    min-width: 80px;
  }
}

@media (max-width: 767.98px) {
  .panel-header {
    padding: 8px 12px;
  }

  .search-box input,
  .header-controls select {
    height: 44px;
    font-size: 16px;
  }

  .search-box {
    flex: 1 0 100%;
  }

  .clear-search {
    width: 44px;
    height: 44px;
    right: 0;
  }

  .highlights-filter {
    min-height: 44px;
  }
}
</style>
