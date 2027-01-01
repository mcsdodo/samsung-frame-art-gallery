<template>
  <div class="phone-preview" role="dialog" aria-modal="true" aria-label="Preview">
    <div class="preview-header">
      <h2>Preview</h2>
      <template v-if="pictures.length > 1">
        <span class="position">{{ current + 1 }} of {{ pictures.length }}</span>
        <button class="next-btn" @click="index = (current + 1) % pictures.length">Next</button>
      </template>
      <button class="close-btn" aria-label="Close" @click="$emit('close')">&times;</button>
    </div>

    <div class="wall">
      <div
        ref="frame"
        class="tv-frame"
        :class="{ ready: styles, movable: reframe }"
        @pointerdown="startDrag"
        @pointermove="onDrag"
        @pointerup="drag = null"
        @pointercancel="drag = null"
      >
        <p v-if="failed[picture.key]">Could not load the picture</p>
        <div v-else v-show="styles" class="tv-picture" :style="styles?.box">
          <img
            :key="picture.key"
            :src="picture.src"
            :alt="picture.name"
            :style="styles?.image"
            draggable="false"
            @load="onLoad"
            @error="failed[picture.key] = true"
          />
        </div>
      </div>
    </div>

    <div class="settings">
      <template v-if="!reframe">
        <label class="slider">
          <span>Matte <output>{{ matte || 0 }}%</output></span>
          <input v-model.number="matte" type="range" min="0" :max="matteMax" />
        </label>
        <label class="slider">
          <span>Crop <output>{{ crop || 0 }}%</output></span>
          <input v-model.number="crop" type="range" min="0" :max="cropMax" />
        </label>
      </template>
      <label v-if="allowReframe" class="reframe">
        <input v-model="reframe" type="checkbox" />
        Re-framing: fill the screen
      </label>
      <p v-if="reframe">Drag the picture to choose the visible part.</p>
    </div>

    <SelectionActions
      :count="pictures.length"
      :uploading="uploading"
      :can-preview="false"
      @upload="(display) => $emit('upload', display)"
    />
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import SelectionActions from './SelectionActions.vue'
import { useBackLayer } from '../composables/useBack.js'
import { tvGeometry, tvStyles, dragOffsets } from '../utils/geometry.js'

const props = defineProps({
  // [{ key, name, src, width, height }]. Without a size, the size of the loaded image counts.
  pictures: { type: Array, required: true },
  allowReframe: { type: Boolean, default: false },
  uploading: { type: Boolean, default: false }
})

const index = defineModel('index', { type: Number, default: 0 })
const crop = defineModel('crop', { type: [Number, String] })
const matte = defineModel('matte', { type: [Number, String] })
const reframe = defineModel('reframe', { type: Boolean })
const offsets = defineModel('offsets', { type: Object, default: () => ({}) }) // key -> {x, y}

const emit = defineEmits(['close', 'upload'])

useBackLayer(() => emit('close'))

// The number fields of a wide window accept larger values. The slider must show them too.
const matteMax = Math.max(30, matte.value)
const cropMax = Math.max(20, crop.value)

const frame = ref(null)
const loaded = reactive({}) // key -> size of the loaded image
const failed = reactive({})
const drag = ref(null)

const current = computed(() => Math.min(index.value, props.pictures.length - 1))
const picture = computed(() => props.pictures[current.value])
const offset = computed(() => offsets.value[picture.value.key] || { x: 0.5, y: 0.5 })

const size = computed(() => {
  const { key, width, height } = picture.value
  return width && height ? { width, height } : loaded[key]
})

const geometry = computed(() => size.value && tvGeometry({
  ...size.value,
  crop: crop.value || 0,
  matte: matte.value || 0,
  reframe: reframe.value,
  offsetX: offset.value.x,
  offsetY: offset.value.y
}))

const styles = computed(() =>
  loaded[picture.value.key] && tvStyles(geometry.value, size.value)
)

const onLoad = (e) => {
  loaded[picture.value.key] = { width: e.target.naturalWidth, height: e.target.naturalHeight }
}

const startDrag = (e) => {
  if (!reframe.value || !styles.value) return
  e.preventDefault()
  frame.value.setPointerCapture(e.pointerId)
  drag.value = { x: e.clientX, y: e.clientY, offset: offset.value }
}

const onDrag = (e) => {
  if (!drag.value) return
  const { width, height } = frame.value.getBoundingClientRect()
  const moved = { x: (e.clientX - drag.value.x) / width, y: (e.clientY - drag.value.y) / height }
  offsets.value = {
    ...offsets.value,
    [picture.value.key]: dragOffsets(drag.value.offset, moved, geometry.value, size.value)
  }
}
</script>

<style scoped>
.phone-preview {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  flex-direction: column;
  background: #1a1a2e;
}

.preview-header {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: calc(56px + env(safe-area-inset-top));
  padding: env(safe-area-inset-top) 8px 0 16px;
  border-bottom: 1px solid #2a2a4e;
}

.preview-header h2 {
  flex: 1;
  font-size: 1.1rem;
  color: white;
}

.position {
  color: #ccc;
  font-size: 14px;
}

.preview-header button {
  min-width: 44px;
  height: 44px;
  border: none;
  background: none;
  color: #ccc;
  cursor: pointer;
}

.next-btn {
  padding: 0 8px;
  font-size: 14px;
  font-weight: 500;
}

.close-btn {
  font-size: 1.5rem;
  line-height: 1;
}

.wall {
  flex: none;
  padding: 16px;
  background: #07070d;
}

.tv-frame {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  background: #2a2a4e;
}

.tv-frame.ready {
  background: white;
}

.tv-frame.movable {
  touch-action: none;
  cursor: grab;
}

.tv-frame p {
  padding: 1rem;
  color: #ff9999;
}

.tv-picture {
  position: absolute;
  overflow: hidden;
}

.tv-picture img {
  position: absolute;
  display: block;
  user-select: none;
  -webkit-touch-callout: none;
}

.settings {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: grid;
  align-content: start;
  gap: 8px;
  padding: 16px;
  color: #ccc;
}

.slider span {
  display: flex;
  justify-content: space-between;
}

.slider input {
  display: block;
  width: 100%;
  height: 44px;
  margin: 0;
  accent-color: #4a90d9;
}

.reframe {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
}

.reframe input {
  width: 20px;
  height: 20px;
}

.settings p {
  font-size: 15px;
}

/* A turned phone: the picture is at the left, and the controls are at the right */
@media (max-width: 767.98px) and (max-height: 640px) and (orientation: landscape) {
  .phone-preview {
    display: grid;
    grid-template: auto minmax(0, 1fr) auto / minmax(0, 1fr) 280px;
    padding: 0 env(safe-area-inset-right) 0 env(safe-area-inset-left);
  }

  .preview-header {
    grid-column: 1 / -1;
  }

  .wall {
    grid-row: 2 / 4;
    display: grid;
    align-content: center;
    justify-items: center;
  }

  .tv-frame {
    width: 100%;
    /* The height of the screen without the header and the padding of the wall */
    max-width: calc((100dvh - 89px - env(safe-area-inset-top)) * 16 / 9);
  }

  .settings {
    padding: 8px 16px;
  }
}
</style>
