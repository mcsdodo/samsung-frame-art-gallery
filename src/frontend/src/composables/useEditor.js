import { computed, ref, watch } from 'vue'
import { cutouts } from '../stores/cutouts.js'
import { uploadQueue, pictureJob } from '../stores/uploadQueue.js'
import { localThumbnail, requestJson } from '../utils/api.js'
import { pictureKey } from '../utils/museums.js'

// The border of "With border", in percent of the longer side. The server uses the same one
export const borderPercent = ref(10)

export const loadBorderPercent = async () => {
  try {
    borderPercent.value = (await requestJson('/api/tv/config')).default_matte_percent ?? borderPercent.value
  } catch (e) {
    // Keep the value above
  }
}

// The editor and the upload of a panel.
// selectedIds: ref with a Set. selectedItems: ref with the items of ImageGrid.vue, in the order of the upload
export function useEditor(selectedIds, selectedItems) {
  const showEditor = ref(false)

  // src: the picture that the grid has already. large: a better one for the large screen
  const pictures = computed(() => selectedItems.value.map(item => ({
    key: pictureKey(item),
    name: item.title || item.name,
    src: item.thumbnail || localThumbnail(item.path),
    large: item.object_id === undefined ? localThumbnail(item.path, 1200) : null,
    width: item.width,
    height: item.height
  })))

  // "Hide on TV" can remove the last selected picture while the editor is open
  watch(selectedIds, (ids) => {
    if (ids.size === 0) showEditor.value = false
  })

  const upload = (display) => {
    showEditor.value = false
    uploadQueue.enqueue(
      selectedItems.value.map(item => pictureJob(item, cutouts.get(pictureKey(item)))),
      { display }
    )
    selectedIds.value = new Set()
  }

  return { showEditor, pictures, upload }
}
