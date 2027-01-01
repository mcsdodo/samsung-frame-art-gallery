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
      :images="images"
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
      :uploading="uploading"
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
      v-model:reframe="reframeEnabled"
      v-model:offsets="reframeOffsets"
      :pictures="selectedPictures"
      :uploading="uploading"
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
import CollectionPicker from '../components/CollectionPicker.vue'
import { useProcessing } from '../composables/useProcessing.js'
import { isPhone } from '../composables/useScreen.js'
import { useSelection } from '../composables/useSelection.js'
import { useTvMarks } from '../composables/useTvMarks.js'
import { requestJson, jsonBody, uploadOutcome, photosOutcome } from '../utils/api.js'

const PHONE_FOLDER = 'From phone'

const emit = defineEmits(['uploaded', 'preview'])
const showToast = inject('showToast')
const refreshTvStatus = inject('refreshTvStatus')

const images = ref([])
const folders = ref([])
const currentFolder = ref(null)
const selectedIds = ref(new Set())
const loading = ref(false)
const loadError = ref(null)
const uploading = ref(false)
const showCollectionPicker = ref(false)
const photoInput = ref(null)
const addingPhotos = ref(false)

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
    selectedIds.value = new Set(images.value.map(i => i.path))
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

const uploadFromPreview = async (display) => {
  showPreview.value = false
  await upload(display)
}

const upload = async (display) => {
  if (selectedIds.value.size === 0) return

  uploading.value = true
  try {
    const data = await requestJson('/api/tv/upload', jsonBody('POST', {
      paths: Array.from(selectedIds.value),
      crop_percent: cropPercent.value,
      matte_percent: mattePercent.value,
      display,
      reframe_enabled: reframeEnabled.value,
      reframe_offsets: reframeOffsets.value
    }))
    const { failed, message, type } = uploadOutcome(data.results)
    // Failed images stay selected, so that a new try needs one click
    selectedIds.value = new Set(failed.map(r => r.path))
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
}

.panel-header h2 {
  font-size: 1.1rem;
  margin: 0;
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

@media (max-width: 767.98px) {
  .panel-header {
    gap: 8px;
    padding: 8px 12px;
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
    padding: 0 14px;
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
