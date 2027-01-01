import { ref, watch, inject, onMounted } from 'vue'
import { isPhone } from './useScreen.js'
import { requestJson } from '../utils/api.js'

// The crop, matte and re-framing of a panel, and its preview. The phone preview draws the
// result itself. The dialog of a wide window shows the images of `fetchPreviews`.
// selectedIds: ref with a Set
export function useProcessing(selectedIds, fetchPreviews) {
  const showToast = inject('showToast')

  const cropPercent = ref(0)
  const mattePercent = ref(10)
  const reframeEnabled = ref(false)
  const reframeOffsets = ref({}) // path -> {x, y}

  const showPreview = ref(false)
  const previewIndex = ref(0) // the picture in the phone preview
  const previewLoading = ref(false)
  const previews = ref([])

  const loadPreviews = async () => {
    previewLoading.value = true
    previews.value = []
    try {
      previews.value = await fetchPreviews()
    } catch (e) {
      console.error('Preview failed:', e)
      showToast(`Could not make the preview: ${e.message}`, 'error')
    } finally {
      previewLoading.value = false
    }
  }

  const openPreview = () => {
    previewIndex.value = 0
    showPreview.value = true
    if (!isPhone.value) {
      reframeOffsets.value = {}
      loadPreviews()
    }
  }

  // The user turned the phone with an open preview
  watch(isPhone, (phone) => {
    if (showPreview.value && !phone) loadPreviews()
  })

  // "Hide on TV" can remove the last selected picture while the preview is open
  watch(selectedIds, (ids) => {
    if (ids.size === 0) showPreview.value = false
  })

  onMounted(async () => {
    try {
      const data = await requestJson('/api/tv/config')
      cropPercent.value = data.default_crop_percent ?? cropPercent.value
      mattePercent.value = data.default_matte_percent ?? mattePercent.value
    } catch (e) {
      // Keep the values above
    }
  })

  return {
    cropPercent, mattePercent, reframeEnabled, reframeOffsets,
    showPreview, previewIndex, previewLoading, previews, openPreview
  }
}
