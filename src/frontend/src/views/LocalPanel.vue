<template>
  <div class="local-panel">
    <div class="panel-header">
      <div class="folder-select">
        <button
          v-if="!isPhone"
          :class="{ active: !currentFolder }"
          @click="currentFolder = null"
        >All</button>
        <select v-if="folders.length" v-model="currentFolder">
          <option :value="null">All Folders</option>
          <option v-for="f in folders" :key="f" :value="f">{{ f }}</option>
        </select>
      </div>
      <button v-if="isPhone" class="add-photos" :disabled="addingPhotos" @click="photoInput.click()">
        {{ addingPhotos ? 'Adding...' : '+ From phone' }}
      </button>
      <div class="list-settings">
        <label class="hide-on-tv">
          <input v-model="hideOnTv" type="checkbox" true-value="on" false-value="off" />
          <span>Hide on TV ({{ onTvCount }})</span>
        </label>
        <SortSelect v-model="sortOrder" :orders="SORT_ORDERS" />
      </div>
      <!-- Always here: the phone can turn while its photo list is open -->
      <input
        ref="photoInput"
        type="file"
        accept="image/jpeg,image/png"
        multiple
        hidden
        @change="addPhotos"
      />
    </div>

    <ImageGrid
      :images="shownImages"
      :selected-ids="selectedIds"
      :loading="loading"
      :is-local="true"
      :error="loadError"
      @retry="loadImages"
      @toggle="toggleSelection"
      @select-all="selectAll"
      @preview="(img) => $emit('preview', img, true)"
    />

    <SelectionActions
      v-if="isPhone && selectedIds.size > 0"
      :count="selectedIds.size"
      @preview="openPreview"
      @upload="upload"
    />
    <ActionBar v-if="!isPhone">
      <template #left>
        <CropSettings
          v-model:crop="cropPercent"
          v-model:matte="mattePercent"
          v-model:reframe="reframeEnabled"
          :has-selection="selectedIds.size > 0"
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

    <PhonePreview
      v-if="showPreview && isPhone"
      v-model:index="previewIndex"
      v-model:crop="cropPercent"
      v-model:matte="mattePercent"
      v-model:reframe="reframeEnabled"
      v-model:offsets="reframeOffsets"
      :pictures="selectedPictures"
      allow-reframe
      @close="showPreview = false"
      @upload="uploadFromPreview"
    />
    <PreviewModal
      v-else-if="showPreview"
      :previews="previews"
      :crop-percent="cropPercent"
      :matte-percent="mattePercent"
      :loading="previewLoading"
      :reframe-enabled="reframeEnabled"
      :selected-paths="Array.from(selectedIds)"
      :offsets="reframeOffsets"
      @close="showPreview = false"
      @upload="uploadFromPreview(false)"
      @offset-change="fetchPreviewWithOffset"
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
import CropSettings from '../components/CropSettings.vue'
import PreviewModal from '../components/PreviewModal.vue'
import PhonePreview from '../components/PhonePreview.vue'
import SelectionActions from '../components/SelectionActions.vue'
import SortSelect from '../components/SortSelect.vue'
import CollectionPicker from '../components/CollectionPicker.vue'
import { useProcessing } from '../composables/useProcessing.js'
import { isPhone } from '../composables/useScreen.js'
import { useSelection } from '../composables/useSelection.js'
import { useStored } from '../composables/useStored.js'
import { useTvMarks } from '../composables/useTvMarks.js'
import { uploadQueue, localJob } from '../stores/uploadQueue.js'
import { requestJson, jsonBody, photosOutcome } from '../utils/api.js'
import { sortLocal } from '../utils/sort.js'

const PHONE_FOLDER = 'From phone'
const SORT_ORDERS = ['newest', 'oldest', 'name']

defineEmits(['preview'])
const showToast = inject('showToast')

const images = ref([])
const folders = ref([])
const currentFolder = ref(null)
const selectedIds = ref(new Set())
const loading = ref(false)
const loadError = ref(null)
const showCollectionPicker = ref(false)
const photoInput = ref(null)
const addingPhotos = ref(false)

const sortOrder = useStored('local-sort', SORT_ORDERS)
const hideOnTv = useStored('local-hide-on-tv', ['off', 'on'])

const onTvCount = computed(() => images.value.filter(i => i.on_tv).length)
const shownImages = computed(() => {
  const list = hideOnTv.value === 'on' ? images.value.filter(i => !i.on_tv) : images.value
  return sortLocal(list, sortOrder.value)
})

// The user cannot see that a hidden image is selected
watch(shownImages, (shown) => {
  const paths = new Set(shown.map(i => i.path))
  const visible = [...selectedIds.value].filter(path => paths.has(path))
  if (visible.length < selectedIds.value.size) selectedIds.value = new Set(visible)
})

const selectedItemsForCollection = computed(() => {
  return Array.from(selectedIds.value).map(path => ({
    type: 'local',
    path
  }))
})

const selectedPictures = computed(() => {
  const byPath = new Map(images.value.map(i => [i.path, i]))
  return Array.from(selectedIds.value).map(path => ({
    ...byPath.get(path),
    key: path,
    src: `/api/images/${encodeURIComponent(path)}/thumbnail?size=1200`
  }))
})

const fetchImages = async () => {
  const url = currentFolder.value
    ? `/api/images?folder=${encodeURIComponent(currentFolder.value)}`
    : '/api/images'
  return (await requestJson(url)).images || []
}

const loadImages = async () => {
  loading.value = true
  try {
    images.value = await fetchImages()
    selectedIds.value = new Set()
    loadError.value = null
  } catch (e) {
    console.error('Failed to load images:', e)
    images.value = []
    selectedIds.value = new Set()
    loadError.value = `Could not load the images: ${e.message}`
  } finally {
    loading.value = false
  }
}

const loadFolders = async () => {
  try {
    const res = await fetch('/api/images/folders')
    const data = await res.json()
    folders.value = data.folders || []
  } catch (e) {
    console.error('Failed to load folders:', e)
  }
}

const addPhotos = async () => {
  const body = new FormData()
  for (const file of photoInput.value.files) body.append('files', file)
  photoInput.value.value = '' // the user can choose the same photo again
  if (!body.has('files')) return

  addingPhotos.value = true
  try {
    const result = await requestJson('/api/images/phone', { method: 'POST', body })
    const { message, type } = photosOutcome(result)
    showToast(message, type)
    if (result.images.length > 0) {
      await loadFolders()
      // Show the new photos
      if (currentFolder.value === PHONE_FOLDER) loadImages()
      else currentFolder.value = PHONE_FOLDER
    }
  } catch (e) {
    console.error('Failed to add photos:', e)
    showToast(`Could not add the photos: ${e.message}`, 'error')
  } finally {
    addingPhotos.value = false
  }
}

const toggleSelection = (image) => {
  const newSet = new Set(selectedIds.value)
  if (newSet.has(image.path)) {
    newSet.delete(image.path)
  } else {
    newSet.add(image.path)
  }
  selectedIds.value = newSet
}

const selectAll = (checked) => {
  if (checked) {
    selectedIds.value = new Set(shownImages.value.map(i => i.path))
  } else {
    selectedIds.value = new Set()
  }
}

const {
  cropPercent, mattePercent, reframeEnabled, reframeOffsets,
  showPreview, previewIndex, previewLoading, previews, openPreview
} = useProcessing(selectedIds, async () => {
  // The dialog shows a single image for re-framing itself
  if (reframeEnabled.value && selectedIds.value.size === 1) return []

  const data = await requestJson('/api/tv/preview', jsonBody('POST', {
    paths: Array.from(selectedIds.value),
    crop_percent: cropPercent.value,
    matte_percent: mattePercent.value,
    reframe_enabled: reframeEnabled.value,
    reframe_offsets: reframeOffsets.value
  }))
  return data.previews || []
})

useSelection('local', selectedIds, {
  selectAll,
  action: { label: '+ Collection', run: () => { showCollectionPicker.value = true } }
})

useTvMarks('local', {
  load: fetchImages,
  items: () => images.value,
  key: (image) => image.path
})

const fetchPreviewWithOffset = async (path, offsetX, offsetY) => {
  // Update stored offset
  reframeOffsets.value = {
    ...reframeOffsets.value,
    [path]: { x: offsetX, y: offsetY }
  }

  try {
    const res = await fetch('/api/tv/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        paths: [path],
        crop_percent: cropPercent.value,
        matte_percent: mattePercent.value,
        reframe_enabled: true,
        reframe_offsets: { [path]: { x: offsetX, y: offsetY } }
      })
    })
    const data = await res.json()
    if (data.previews && data.previews.length > 0) {
      previews.value = data.previews
    }
  } catch (e) {
    console.error('Preview update failed:', e)
  }
}

const uploadFromPreview = (display) => {
  showPreview.value = false
  upload(display)
}

const upload = (display) => {
  const names = new Map(images.value.map(i => [i.path, i.name]))
  uploadQueue.enqueue(Array.from(selectedIds.value).map(path => {
    const offset = reframeOffsets.value[path]
    return localJob({ path, name: names.get(path) }, {
      crop_percent: cropPercent.value,
      matte_percent: mattePercent.value,
      reframe_enabled: reframeEnabled.value,
      reframe_offsets: offset ? { [path]: { ...offset } } : {}
    })
  }), { display })
  selectedIds.value = new Set()
}

const onAddedToCollection = (collection) => {
  console.log(`Added ${selectedIds.value.size} items to collection: ${collection.name}`)
  // Optionally clear selection after adding
  // selectedIds.value = new Set()
}

watch(currentFolder, loadImages)

onMounted(() => {
  loadImages()
  loadFolders()
})
</script>

<style scoped>
.local-panel {
  display: contents; /* Let children participate in parent subgrid */
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem;
  border-bottom: 1px solid #2a2a4e;
  background: #12121f;
  gap: 0.5rem 1rem;
  flex-wrap: wrap;
}

.list-settings {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.hide-on-tv {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.85rem;
  color: #ccc;
  cursor: pointer;
}

.hide-on-tv input {
  flex: none;
  width: 16px;
  height: 16px;
  cursor: pointer;
}

.folder-select {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.folder-select button {
  padding: 0.4rem 0.8rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: transparent;
  color: #aaa;
  cursor: pointer;
}

.folder-select button.active {
  background: #4a90d9;
  color: white;
  border-color: #4a90d9;
}

.folder-select select {
  padding: 0.4rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
}

/* One row, if half of the window has the room for it */
@media (min-width: 1000px) {
  .crop-settings {
    flex-wrap: nowrap;
  }
}

@media (max-height: 500px) {
  .panel-header {
    padding-block: 0.5rem;
  }
}

@media (max-width: 767.98px) {
  .panel-header {
    gap: 8px;
    padding: 8px 12px;
    flex-wrap: nowrap;
  }

  .list-settings {
    flex: none;
    gap: 8px;
  }

  /* Two lines, so that the header has one row */
  .hide-on-tv {
    width: 78px;
    height: 44px;
    gap: 6px;
    font-size: 12px;
    line-height: 1.25;
  }

  .hide-on-tv input {
    width: 18px;
    height: 18px;
  }

  .folder-select {
    flex: 1;
    min-width: 0;
  }

  .folder-select select {
    width: 100%;
    height: 44px;
    padding: 0 8px;
    font-size: 16px;
  }

  .add-photos {
    flex: none;
    height: 44px;
    padding: 0 10px;
    border: none;
    border-radius: 4px;
    background: #3a3a5e;
    color: white;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
  }

  .add-photos:disabled {
    opacity: 0.5;
  }
}
</style>
