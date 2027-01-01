<template>
  <div class="museums-panel">
    <div class="panel-header">
      <div class="header-controls">
        <div class="first-line">
          <select v-model="source" class="source" aria-label="Museum" @change="onSourceChange">
            <option v-for="m in MUSEUMS" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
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
        </div>
        <select v-if="'medium' in filters" v-model="filters.medium" @change="onFilterChange('medium')">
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
        <select v-if="'type' in filters" v-model="filters.type" @change="onFilterChange('type')">
          <option value="Painting">Paintings</option>
          <option value="Print">Prints</option>
          <option value="Drawing">Drawings</option>
          <option value="Photograph">Photographs</option>
          <option value="">All Types</option>
        </select>
        <select v-if="'department' in filters" class="department" v-model="filters.department" @change="onFilterChange('department')">
          <option :value="null">All Departments</option>
          <option
            v-for="dept in departments"
            :key="dept.departmentId"
            :value="dept.departmentId"
          >
            {{ dept.displayName }}
          </option>
        </select>
        <label v-if="'highlights' in filters" class="highlights-filter">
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
      @retry="loadArtwork(artwork.length > 0)"
      @toggle="toggleSelection"
      @select-all="selectAll"
      @preview="(img) => $emit('preview', img)"
      @load-more="loadMore"
    />

    <SelectionActions
      v-if="isPhone && selectedIds.size > 0"
      :count="selectedIds.size"
      @edit="showEditor = true"
      @upload="upload"
    />
    <ActionBar v-if="!isPhone">
      <template #left>
        <button class="secondary" :disabled="selectedIds.size === 0" @click="showEditor = true">Edit</button>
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
        :disabled="selectedIds.size === 0"
        @click="upload(false)"
      >
        Upload ({{ selectedIds.size }})
      </button>
      <button
        class="primary"
        :disabled="selectedIds.size === 0"
        @click="upload(true)"
      >
        Upload & Display
      </button>
    </ActionBar>

    <PictureEditor
      v-if="showEditor"
      :pictures="pictures"
      @close="showEditor = false"
      @upload="upload"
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
import { ref, watch, onMounted, computed, inject } from 'vue'
import ImageGrid from '../components/ImageGrid.vue'
import ActionBar from '../components/ActionBar.vue'
import PictureEditor from '../components/PictureEditor.vue'
import SelectionActions from '../components/SelectionActions.vue'
import CollectionPicker from '../components/CollectionPicker.vue'
import { place, setUrlParams, startSearch } from '../composables/useBack.js'
import { useEditor } from '../composables/useEditor.js'
import { isPhone } from '../composables/useScreen.js'
import { useSelection } from '../composables/useSelection.js'
import { useStored } from '../composables/useStored.js'
import { useTvMarks } from '../composables/useTvMarks.js'
import {
  MUSEUMS, MUSEUM_IDS, artworkKey, filtersFor, findMuseum, readFilters, readUrl, searchUrl, toGridItem, urlParams
} from '../utils/museums.js'
import { requestJson, itemCount } from '../utils/api.js'

defineEmits(['preview'])
const showToast = inject('showToast')

const initial = readUrl(startSearch)

// A link can open another museum. It does not change the choice of the user
const storedSource = useStored('museum', MUSEUM_IDS)
const source = ref(initial.source || storedSource.value)

const departments = ref([])
// Each museum keeps its own filters. userSet: the filters that the user changed
const filterStates = ref(Object.fromEntries(MUSEUM_IDS.map(id =>
  [id, readFilters(id === source.value ? startSearch : '', id)]
)))
const filters = computed(() => filterStates.value[source.value].filters)
const artwork = ref([])
const selectedIds = ref(new Set()) // the _id of each picture: the museum and the object id
const loading = ref(false)
const loadError = ref(null)
const loadingMore = ref(false)
const currentPage = ref(1)
const hasMore = ref(false)
const totalCount = ref(0)

// Search state
const searchQuery = ref(initial.q)
const activeSearch = ref(initial.q)
let searchDebounceTimer = null

// Collection picker state
const showCollectionPicker = ref(false)

const selectedArtwork = computed(() => {
  const byId = new Map(artwork.value.map(img => [img._id, img]))
  return Array.from(selectedIds.value).map(id => byId.get(id))
})

const selectedItemsForCollection = computed(() =>
  selectedArtwork.value.map(({ source, object_id, image_url, image_url_small }) => ({
    type: source,
    object_id,
    image_url,
    image_url_small
  }))
)

const { showEditor, pictures, upload } = useEditor(selectedIds, selectedArtwork)

const loadDepartments = async () => {
  if (source.value !== 'met' || departments.value.length > 0) return
  try {
    departments.value = (await requestJson('/api/museums/met/departments')).departments || []
  } catch (e) {
    console.error('Failed to load departments:', e)
  }
}

// Without a search text, the same endpoint lists all artworks that match the filters
const fetchPage = (page) => requestJson(searchUrl(source.value, activeSearch.value, filters.value, page))

const MAX_PAGES = 5 // for one load
const MIN_PICTURES = 24

// Loads a page, and the next ones if there are too few pictures: the server removes the pictures that
// are not free, and a list that does not fill the window cannot scroll to ask for more
const fetchPictures = async (page, isOld) => {
  let data = await fetchPage(page)
  const objects = [...(data.objects || [])]
  for (let i = 1; i < MAX_PAGES && objects.length < MIN_PICTURES && data.has_more && !data.skipped && !isOld(); i++) {
    try {
      data = await fetchPage(page + 1)
    } catch (e) {
      if (objects.length === 0) throw e
      break
    }
    page++
    objects.push(...data.objects)
  }
  return { ...data, objects, page }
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
    const { objects, page, has_more, skipped, total } = await fetchPictures(
      append ? currentPage.value + 1 : 1, () => number !== searchNumber
    )
    // The user started another search in the meantime
    if (number !== searchNumber) return
    loadError.value = null
    currentPage.value = page
    const newArtwork = objects.map(toGridItem)

    if (append) {
      artwork.value = [...artwork.value, ...newArtwork]
    } else {
      artwork.value = newArtwork
    }

    if (skipped > 0) {
      showToast(`${itemCount(skipped, 'image')} from ${findMuseum(source.value).name} could not load. Try again later`, 'error')
    }

    hasMore.value = has_more
    totalCount.value = total || artwork.value.length
  } catch (e) {
    console.error('Failed to load artwork:', e)
    if (number !== searchNumber) return
    // "Try again" asks for the same page
    if (!append) hasMore.value = false
    loadError.value = `Could not load ${append ? 'more' : 'the'} artwork: ${e.message}`
    if (append) showToast(loadError.value, 'error')
  } finally {
    if (number === searchNumber) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

useTvMarks('museums', {
  load: async () => {
    const objects = []
    for (let page = 1; page <= currentPage.value; page++) {
      objects.push(...(await fetchPage(page)).objects)
    }
    return objects
  },
  items: () => artwork.value,
  key: artworkKey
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
  const state = filterStates.value[source.value]
  state.filters = filtersFor(source.value, activeSearch.value, state.filters, state.userSet)
  setUrlParams(urlParams(source.value, activeSearch.value, state.filters))
  loadArtwork()
}

const clearSearch = () => {
  searchQuery.value = ''
  submit()
}

// The user set this filter, so it also applies to the next search text
const onFilterChange = (name) => {
  filterStates.value[source.value].userSet[name] = true
  submit()
}

// Keeps the search text. The selection clears, because the new list does not have these pictures
const onSourceChange = () => {
  storedSource.value = source.value
  loadDepartments()
  submit()
}

const loadMore = async () => {
  if (hasMore.value && !loading.value && !loadingMore.value) await loadArtwork(true)
}

const toggleSelection = (image) => {
  const newSet = new Set(selectedIds.value)
  const id = image._id
  if (newSet.has(id)) {
    newSet.delete(id)
  } else {
    newSet.add(id)
  }
  selectedIds.value = newSet
}

const selectAll = (checked) => {
  if (checked) {
    selectedIds.value = new Set(artwork.value.map(a => a._id))
  } else {
    selectedIds.value = new Set()
  }
}

useSelection('museums', selectedIds, {
  selectAll,
  action: { label: '+ Collection', run: () => { showCollectionPicker.value = true } }
})

const onAddedToCollection = (collection) => {
  console.log(`Added ${selectedIds.value.size} items to collection: ${collection.name}`)
}

// The address names the museum, so that a link opens the same one
watch(place, (id) => {
  if (id === 'museums') setUrlParams({ museum: source.value })
}, { immediate: true })

onMounted(() => {
  loadDepartments()
  loadArtwork()
})

defineExpose({ loadMore, hasMore })
</script>

<style scoped>
.museums-panel {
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

/* One more line only on a phone */
.first-line {
  display: contents;
}

/* As wide as the name of the museum, so that the filters stay on one line */
.source {
  field-sizing: content;
}

/* Some names are long. This is the room that the list of the museums needs on the same line */
@media (min-width: 768px) {
  .department {
    max-width: 188px;
  }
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

  /* The museum and the search share the first line, and the filters have the second one */
  .first-line {
    display: flex;
    flex: 1 0 100%;
    gap: 0.5rem;
  }

  .header-controls .source {
    flex: none;
  }

  /* No text, so no room for the clear button */
  .search-box input:placeholder-shown {
    padding-right: 0.3rem;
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
