<template>
  <div class="modal-overlay" @click.self="$emit('close')">
    <div class="modal-content">
      <div class="modal-header">
        <h2 v-if="reframeEnabled">
          Re-framing Preview
          <span v-if="evenMatte && mattePercent > 0" class="header-sub">· Even Mat {{ mattePercent }}%</span>
        </h2>
        <h2 v-else>
          Preview (Crop: {{ cropPercent }}%, {{ evenMatte ? 'Even ' : '' }}Matte: {{ mattePercent }}%)
        </h2>
        <button class="close-btn" @click="$emit('close')">&times;</button>
      </div>

      <!-- Reframe info message for multiple images -->
      <div v-if="reframeEnabled && selectedPaths.length > 1" class="info-banner">
        Re-framing uses center crop for multiple images. Select a single image for manual positioning &amp; zoom.
      </div>

      <div v-if="loading" class="loading-state">
        <div class="spinner"></div>
        <p>Generating previews...</p>
      </div>

      <!-- Single image reframe mode with drag & zoom -->
      <div v-else-if="reframeEnabled && selectedPaths.length === 1" class="reframe-container">
        <div class="reframe-instructions">
          Drag to position and use the slider to zoom. Darkened areas will be cropped.
        </div>
        <div
          class="reframe-canvas"
          ref="viewportRef"
          @mousedown="startDrag"
          @touchstart="startDrag"
        >
          <img
            v-if="originalImageUrl"
            :src="originalImageUrl"
            class="reframe-image"
            :style="canvasImageStyle"
            draggable="false"
            @load="onImageLoad"
          />
          <!-- Frame overlay showing crop boundaries -->
          <div class="crop-overlay">
            <div
              class="crop-window"
              :class="{ 'has-even-matte': evenMatte && mattePercent > 0 }"
              :style="cropWindowStyle"
            ></div>
          </div>
        </div>
        <div class="zoom-controls">
          <button
            type="button"
            class="zoom-step-btn"
            :disabled="zoom <= 1"
            aria-label="Zoom out"
            @click="adjustZoom(-0.1)"
          >&minus;</button>
          <input
            type="range"
            class="zoom-slider"
            min="1"
            max="3"
            step="0.05"
            v-model.number="zoom"
            aria-label="Zoom level"
            @input="onZoomChange"
          />
          <button
            type="button"
            class="zoom-step-btn"
            :disabled="zoom >= 3"
            aria-label="Zoom in"
            @click="adjustZoom(0.1)"
          >+</button>
          <span class="zoom-value">{{ Math.round(zoom * 100) }}%</span>
          <button
            type="button"
            class="zoom-reset-btn"
            :disabled="zoom === 1 && offsetX === 0.5 && offsetY === 0.5"
            @click="resetReframe"
          >
            Reset
          </button>
        </div>
      </div>

      <!-- Standard preview mode -->
      <div v-else-if="previews.length === 0" class="empty-state">
        <p>No previews available</p>
      </div>

      <div v-else class="previews-container">
        <div v-for="preview in previews" :key="preview.name" class="preview-item">
          <h3>{{ preview.name }}</h3>
          <div class="comparison">
            <div class="image-box">
              <h4>Original</h4>
              <img :src="preview.original_url" :alt="`Original ${preview.name}`" />
            </div>
            <div class="image-box">
              <h4>Processed</h4>
              <img :src="preview.processed_url" :alt="`Processed ${preview.name}`" />
            </div>
          </div>
        </div>
      </div>

      <div class="modal-footer">
        <button class="secondary" @click="$emit('close')">Cancel</button>
        <button
          class="primary"
          @click="$emit('upload')"
          :disabled="loading || (previews.length === 0 && !reframeEnabled)"
        >
          Upload All
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onUnmounted, watch } from 'vue'

const emit = defineEmits(['close', 'upload', 'offset-change'])
const props = defineProps({
  previews: {
    type: Array,
    default: () => []
  },
  cropPercent: {
    type: Number,
    default: 0
  },
  mattePercent: {
    type: Number,
    default: 10
  },
  loading: {
    type: Boolean,
    default: false
  },
  reframeEnabled: {
    type: Boolean,
    default: false
  },
  evenMatte: {
    type: Boolean,
    default: false
  },
  selectedPaths: {
    type: Array,
    default: () => []
  },
  imageUrl: {
    type: String,
    default: ''
  },
  reframeKey: {
    type: String,
    default: ''
  }
})

// Reframe drag & zoom state
const viewportRef = ref(null)
const originalImageUrl = ref(null)
const imageNaturalWidth = ref(0)
const imageNaturalHeight = ref(0)
const offsetX = ref(0.5)
const offsetY = ref(0.5)
const zoom = ref(1.0)
const isDragging = ref(false)
const dragStartX = ref(0)
const dragStartY = ref(0)
const dragStartOffsetX = ref(0)
const dragStartOffsetY = ref(0)

const TARGET_RATIO = 16 / 9
const effectiveTargetRatio = computed(() => {
  if (props.evenMatte && props.mattePercent > 0) {
    const p = Math.min(40, Math.max(0, props.mattePercent)) / 100
    return (TARGET_RATIO - 2 * p) / (1 - 2 * p)
  }
  return TARGET_RATIO
})
const canvasWidth = ref(800)
const canvasHeight = ref(500)
let resizeObserver = null

const updateCanvasSize = () => {
  const el = viewportRef.value
  if (!el) return
  const width = el.clientWidth
  const height = el.clientHeight
  if (width > 0 && height > 0) {
    canvasWidth.value = width
    canvasHeight.value = height
  }
}

const detachResizeObserver = () => {
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
}

watch(
  viewportRef,
  (el) => {
    detachResizeObserver()
    if (!el) return
    updateCanvasSize()
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver((entries) => {
        for (const entry of entries) {
          const width = entry.target.clientWidth || entry.contentRect.width
          const height = entry.target.clientHeight || entry.contentRect.height
          if (width > 0 && height > 0) {
            canvasWidth.value = width
            canvasHeight.value = height
          }
        }
      })
      resizeObserver.observe(el)
    }
  },
  { immediate: true }
)

// Calculate image dimensions for the canvas view
const canvasImageStyle = computed(() => {
  if (!imageNaturalWidth.value || !imageNaturalHeight.value) return {}
  const cw = canvasWidth.value
  const ch = canvasHeight.value
  if (!cw || !ch) return {}

  const imgRatio = imageNaturalWidth.value / imageNaturalHeight.value

  // Scale image to fit within canvas while showing full image
  let imgDisplayWidth, imgDisplayHeight

  if (imgRatio > cw / ch) {
    // Image is wider - fit to canvas width
    imgDisplayWidth = cw
    imgDisplayHeight = cw / imgRatio
  } else {
    // Image is taller - fit to canvas height
    imgDisplayHeight = ch
    imgDisplayWidth = ch * imgRatio
  }

  return {
    width: `${imgDisplayWidth}px`,
    height: `${imgDisplayHeight}px`
  }
})

// Calculate crop window position and size
const cropWindowStyle = computed(() => {
  if (!imageNaturalWidth.value || !imageNaturalHeight.value) return {}
  const cw = canvasWidth.value
  const ch = canvasHeight.value
  if (!cw || !ch) return {}

  const imgRatio = imageNaturalWidth.value / imageNaturalHeight.value

  // Get displayed image dimensions
  let imgDisplayWidth, imgDisplayHeight
  if (imgRatio > cw / ch) {
    imgDisplayWidth = cw
    imgDisplayHeight = cw / imgRatio
  } else {
    imgDisplayHeight = ch
    imgDisplayWidth = ch * imgRatio
  }

  // Calculate crop window size based on image aspect ratio, target ratio, and zoom
  const ratio = effectiveTargetRatio.value
  let baseCropWidth, baseCropHeight

  if (imgRatio > ratio) {
    // Image wider than target - base crop height = image height
    baseCropHeight = imgDisplayHeight
    baseCropWidth = baseCropHeight * ratio
  } else {
    // Image taller than target - base crop width = image width
    baseCropWidth = imgDisplayWidth
    baseCropHeight = baseCropWidth / ratio
  }

  const cropWidth = baseCropWidth / zoom.value
  const cropHeight = baseCropHeight / zoom.value

  // Calculate max offset for crop window positioning
  const maxOffsetX = Math.max(0, imgDisplayWidth - cropWidth)
  const maxOffsetY = Math.max(0, imgDisplayHeight - cropHeight)

  // Position crop window based on offset
  const cropLeft = (cw - imgDisplayWidth) / 2 + maxOffsetX * offsetX.value
  const cropTop = (ch - imgDisplayHeight) / 2 + maxOffsetY * offsetY.value

  const style = {
    width: `${cropWidth}px`,
    height: `${cropHeight}px`,
    left: `${cropLeft}px`,
    top: `${cropTop}px`
  }

  if (props.evenMatte && props.mattePercent > 0) {
    const p = Math.min(40, Math.max(0, props.mattePercent)) / 100
    const matteBorderPx = Math.max(2, Math.round((cropHeight * p) / (1 - 2 * p)))
    style.outline = `${matteBorderPx}px solid rgba(255, 255, 255, 0.92)`
  }

  return style
})

// Keep old imageStyle for backwards compatibility (used in drag calculations)
const imageStyle = computed(() => {
  if (!imageNaturalWidth.value || !imageNaturalHeight.value) return {}
  const cw = canvasWidth.value
  const ch = canvasHeight.value
  if (!cw || !ch) return {}

  const imgRatio = imageNaturalWidth.value / imageNaturalHeight.value
  const viewportWidth = cw / ch > TARGET_RATIO ? ch * TARGET_RATIO : cw
  const viewportHeight = viewportWidth / TARGET_RATIO

  let imgDisplayWidth, imgDisplayHeight

  if (imgRatio > TARGET_RATIO) {
    // Image wider than viewport - fit height, overflow width
    imgDisplayHeight = viewportHeight
    imgDisplayWidth = viewportHeight * imgRatio
  } else {
    // Image taller than viewport - fit width, overflow height
    imgDisplayWidth = viewportWidth
    imgDisplayHeight = viewportWidth / imgRatio
  }

  // Calculate max offset in pixels
  const maxOffsetX = imgDisplayWidth - viewportWidth
  const maxOffsetY = imgDisplayHeight - viewportHeight

  // Apply offset
  const translateX = -maxOffsetX * offsetX.value
  const translateY = -maxOffsetY * offsetY.value

  return {
    width: `${imgDisplayWidth}px`,
    height: `${imgDisplayHeight}px`,
    transform: `translate(${translateX}px, ${translateY}px)`
  }
})

const onImageLoad = (e) => {
  imageNaturalWidth.value = e.target.naturalWidth
  imageNaturalHeight.value = e.target.naturalHeight
  updateCanvasSize()
}

const startDrag = (e) => {
  if (e.cancelable) e.preventDefault()
  const point = e.touches ? e.touches[0] : e
  if (!point) return

  isDragging.value = true

  dragStartX.value = point.clientX
  dragStartY.value = point.clientY
  dragStartOffsetX.value = offsetX.value
  dragStartOffsetY.value = offsetY.value

  document.addEventListener('mousemove', onDrag)
  document.addEventListener('mouseup', stopDrag)
  document.addEventListener('touchmove', onDrag, { passive: false })
  document.addEventListener('touchend', stopDrag)
  document.addEventListener('touchcancel', stopDrag)
}

const onDrag = (e) => {
  if (!isDragging.value) return
  if (e.cancelable) e.preventDefault()

  if (!imageNaturalWidth.value || !imageNaturalHeight.value) return
  const cw = canvasWidth.value
  const ch = canvasHeight.value
  if (!cw || !ch) return

  const point = e.touches ? e.touches[0] : e
  if (!point) return

  const deltaX = point.clientX - dragStartX.value
  const deltaY = point.clientY - dragStartY.value

  const imgRatio = imageNaturalWidth.value / imageNaturalHeight.value

  // Get displayed image dimensions (same calc as canvasImageStyle)
  let imgDisplayWidth, imgDisplayHeight
  if (imgRatio > cw / ch) {
    imgDisplayWidth = cw
    imgDisplayHeight = cw / imgRatio
  } else {
    imgDisplayHeight = ch
    imgDisplayWidth = ch * imgRatio
  }

  // Get crop window dimensions
  const ratio = effectiveTargetRatio.value
  let baseCropWidth, baseCropHeight
  if (imgRatio > ratio) {
    baseCropHeight = imgDisplayHeight
    baseCropWidth = baseCropHeight * ratio
  } else {
    baseCropWidth = imgDisplayWidth
    baseCropHeight = baseCropWidth / ratio
  }

  const cropWidth = baseCropWidth / zoom.value
  const cropHeight = baseCropHeight / zoom.value

  // Calculate max offset (how far crop window can move)
  const maxOffsetX = Math.max(0, imgDisplayWidth - cropWidth)
  const maxOffsetY = Math.max(0, imgDisplayHeight - cropHeight)

  // Calculate new offset (drag moves the crop window, so positive delta = positive offset)
  if (maxOffsetX > 0) {
    offsetX.value = Math.max(0, Math.min(1, dragStartOffsetX.value + deltaX / maxOffsetX))
  }
  if (maxOffsetY > 0) {
    offsetY.value = Math.max(0, Math.min(1, dragStartOffsetY.value + deltaY / maxOffsetY))
  }
}

const emitOffsetChange = () => {
  const key = props.reframeKey || (props.selectedPaths.length === 1 ? props.selectedPaths[0] : '')
  if (key) {
    emit('offset-change', key, offsetX.value, offsetY.value, zoom.value)
  }
}

const onZoomChange = () => {
  zoom.value = Math.max(1.0, Math.min(3.0, Number(zoom.value) || 1.0))
  emitOffsetChange()
}

const adjustZoom = (delta) => {
  const next = Math.round((zoom.value + delta) * 20) / 20
  zoom.value = Math.max(1.0, Math.min(3.0, next))
  emitOffsetChange()
}

const resetReframe = () => {
  zoom.value = 1.0
  offsetX.value = 0.5
  offsetY.value = 0.5
  emitOffsetChange()
}

const stopDrag = () => {
  if (!isDragging.value) return
  isDragging.value = false

  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', stopDrag)
  document.removeEventListener('touchmove', onDrag)
  document.removeEventListener('touchend', stopDrag)
  document.removeEventListener('touchcancel', stopDrag)

  // Emit offset & zoom change to parent
  emitOffsetChange()
}

// Load original image for reframe mode (only reset zoom/pan when the target image actually changes)
let lastLoadedReframeTarget = ''

const loadOriginalImage = () => {
  if (!props.reframeEnabled || props.selectedPaths.length !== 1) {
    lastLoadedReframeTarget = ''
    return
  }

  const nextUrl = props.imageUrl
    ? props.imageUrl
    : `/api/images/${encodeURIComponent(props.selectedPaths[0])}/thumbnail?size=1200`

  const targetSignature = `${props.reframeKey || props.selectedPaths[0]}|${nextUrl}`
  if (targetSignature === lastLoadedReframeTarget) {
    return
  }
  lastLoadedReframeTarget = targetSignature
  originalImageUrl.value = nextUrl

  // Reset offset & zoom to defaults only for a newly loaded target image
  offsetX.value = 0.5
  offsetY.value = 0.5
  zoom.value = 1.0
}

watch(
  () => [
    props.reframeEnabled,
    props.selectedPaths.length === 1 ? props.selectedPaths[0] : '',
    props.imageUrl,
    props.reframeKey
  ],
  loadOriginalImage,
  { immediate: true }
)

onUnmounted(() => {
  detachResizeObserver()
  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', stopDrag)
  document.removeEventListener('touchmove', onDrag)
  document.removeEventListener('touchend', stopDrag)
  document.removeEventListener('touchcancel', stopDrag)
})
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 1rem;
}

.modal-content {
  background: #1a1a2e;
  border-radius: 8px;
  max-width: 1400px;
  max-height: 90vh;
  width: 100%;
  display: flex;
  flex-direction: column;
  border: 1px solid #2a2a4e;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid #2a2a4e;
}

.modal-header h2 {
  margin: 0;
  font-size: 1.2rem;
  color: white;
}

.header-sub {
  font-size: 0.9rem;
  font-weight: 400;
  color: #8ab4f8;
}

.close-btn {
  background: transparent;
  border: none;
  color: #aaa;
  font-size: 2rem;
  cursor: pointer;
  padding: 0;
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  flex-shrink: 0;
}

.close-btn:hover {
  color: white;
}

.loading-state,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 3rem;
  color: #aaa;
}

.spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #2a2a4e;
  border-top-color: #4a90d9;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.previews-container {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem;
}

.preview-item {
  margin-bottom: 2rem;
}

.preview-item:last-child {
  margin-bottom: 0;
}

.preview-item h3 {
  margin: 0 0 1rem 0;
  font-size: 1rem;
  color: white;
  font-weight: 500;
}

.comparison {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
}

.image-box {
  background: #12121f;
  border: 1px solid #2a2a4e;
  border-radius: 4px;
  padding: 0.75rem;
}

.image-box h4 {
  margin: 0 0 0.5rem 0;
  font-size: 0.9rem;
  color: #aaa;
  font-weight: 500;
}

.image-box img {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 2px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
  padding: 1rem 1.5rem;
  border-top: 1px solid #2a2a4e;
}

.modal-footer button {
  padding: 0.5rem 1rem;
  border-radius: 4px;
  border: none;
  cursor: pointer;
  font-weight: 500;
  transition: opacity 0.2s;
}

.modal-footer button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.modal-footer button.primary {
  background: #4a90d9;
  color: white;
}

.modal-footer button.secondary {
  background: #3a3a5e;
  color: white;
}

/* Mobile responsiveness */
@media (max-width: 768px) {
  .comparison {
    grid-template-columns: 1fr;
  }

  .modal-content {
    max-height: 95vh;
  }
}

/* Reframe mode styles */
.info-banner {
  background: #2a3a5e;
  color: #8ab4f8;
  padding: 0.75rem 1.5rem;
  font-size: 0.9rem;
  border-bottom: 1px solid #3a4a6e;
}

.reframe-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 1.5rem;
  overflow: hidden;
}

.reframe-instructions {
  color: #aaa;
  font-size: 0.9rem;
  margin-bottom: 1rem;
  text-align: center;
}

.zoom-controls {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  width: 100%;
  max-width: 520px;
  margin-top: 1rem;
}

.zoom-slider {
  flex: 1;
  accent-color: #4a90d9;
  cursor: pointer;
  min-height: 36px;
}

.zoom-step-btn {
  width: 36px;
  height: 36px;
  border-radius: 6px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
  font-size: 1.15rem;
  line-height: 1;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.zoom-step-btn:disabled,
.zoom-reset-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.zoom-value {
  min-width: 46px;
  text-align: right;
  font-size: 0.85rem;
  color: #ccc;
  font-variant-numeric: tabular-nums;
}

.zoom-reset-btn {
  padding: 0.35rem 0.65rem;
  min-height: 36px;
  border-radius: 6px;
  border: 1px solid #3a3a5e;
  background: transparent;
  color: #aaa;
  font-size: 0.82rem;
  cursor: pointer;
  flex-shrink: 0;
}

.zoom-reset-btn:hover:not(:disabled) {
  background: #2a2a4e;
  color: white;
}

.reframe-canvas {
  position: relative;
  width: 800px;
  height: 500px;
  max-width: 100%;
  cursor: grab;
  border-radius: 4px;
  background: #1a1a2e;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}

.reframe-canvas:active {
  cursor: grabbing;
}

.reframe-image {
  user-select: none;
  pointer-events: none;
  position: relative;
  z-index: 1;
}

.crop-overlay {
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
}

.crop-window {
  position: absolute;
  /* Transparent window showing the crop area */
  background: transparent;
  border: 2px solid #4a90d9;
  border-radius: 2px;
  box-shadow:
    0 0 0 9999px rgba(0, 0, 0, 0.6),
    inset 0 0 0 1px rgba(255, 255, 255, 0.2);
}

/* Corner indicators */
.crop-window::before,
.crop-window::after {
  content: '';
  position: absolute;
  width: 20px;
  height: 20px;
  border-color: #fff;
  border-style: solid;
}

.crop-window::before {
  top: -2px;
  left: -2px;
  border-width: 3px 0 0 3px;
}

.crop-window::after {
  bottom: -2px;
  right: -2px;
  border-width: 0 3px 3px 0;
}

@media (max-width: 767px) {
  .modal-overlay {
    padding: 0;
    align-items: flex-end;
  }

  .modal-content {
    max-height: 94vh;
    max-height: 94dvh;
    border-radius: 16px 16px 0 0;
    border-bottom: none;
  }

  .modal-header {
    padding: 0.75rem 1rem;
  }

  .close-btn {
    width: 44px;
    height: 44px;
  }

  .reframe-container {
    padding: 1rem;
  }

  .reframe-instructions {
    text-align: center;
    font-size: 0.85rem;
    margin-bottom: 0.75rem;
  }

  .reframe-canvas {
    width: 100%;
    height: min(52vh, 360px);
    height: min(52dvh, 360px);
  }

  .previews-container {
    padding: 1rem;
  }

  .modal-footer {
    padding: 1rem;
    padding-bottom: calc(1rem + var(--safe-bottom, 0px));
    gap: 0.75rem;
  }

  .modal-footer button {
    flex: 1;
    min-height: 44px;
  }
}
</style>
