<!-- The frame of the TV stays in its place, and the picture moves under it. The cutout is not in the
     state of Vue: a drag changes only the `transform` of one element. -->
<template>
  <div class="editor-overlay" @click.self="$emit('close')">
    <div
      ref="root"
      class="editor"
      role="dialog"
      aria-modal="true"
      aria-label="Edit"
      tabindex="-1"
      @gesturestart.prevent
      @gesturechange.prevent
    >
      <header class="head">
        <h2>{{ picture.name }}</h2>
        <span v-if="several" class="position">{{ index + 1 }} of {{ pictures.length }}</span>
        <button class="done" @click="$emit('close')">Done</button>
      </header>

      <div
        ref="stage"
        class="stage"
        role="group"
        tabindex="0"
        :aria-label="`${picture.name} on the TV. The arrow keys move the picture, plus and minus zoom.`"
        @pointerdown="onDown"
        @pointermove="onMove"
        @pointerup="onUp"
        @pointercancel="onUp"
        @touchmove.prevent
        @contextmenu.prevent
        @wheel.prevent="onWheel"
      >
        <div ref="frame" class="frame">
          <div v-show="ready && !failed" class="white"></div>
          <div v-show="ready && !failed" ref="layer" class="picture" :style="ratio">
            <img
              :key="picture.key"
              :data-key="picture.key"
              :src="picture.src"
              :alt="picture.name"
              draggable="false"
              @load="onLoad"
              @error="onError"
            />
            <img
              v-if="picture.large"
              :key="picture.large"
              class="large"
              :src="picture.large"
              alt=""
              decoding="async"
              draggable="false"
              @load="onLarge"
            />
          </div>
          <div class="mask"></div>
          <p v-if="failed" class="message" role="alert">Could not load the picture</p>
        </div>
        <p v-if="!learned && !failed" class="hint">{{ HINT }}</p>
      </div>

      <div class="controls">
        <div class="modes">
          <button
            v-for="mode in MODES"
            :key="mode"
            :class="{ active: active === mode }"
            :aria-pressed="active === mode"
            :disabled="!ready"
            @click="choose(mode)"
          >
            <svg viewBox="0 0 32 18" aria-hidden="true">
              <rect x="1" y="1" width="30" height="16" rx="1.5" class="tv" />
              <rect v-bind="ICONS[mode]" class="art" />
            </svg>
            {{ NAMES[mode] }}
          </button>
        </div>
        <button v-if="several" class="for-all" :disabled="!active || busy || modeOfAll !== null" @click="chooseForAll">
          {{ forAllText }}
        </button>
        <label class="zoom">
          <span>Zoom <strong v-show="lowRes" role="status">Low resolution</strong></span>
          <input
            ref="slider"
            type="range"
            min="0"
            max="1"
            step="any"
            :disabled="!ready"
            @input="onSlider"
            @change="settle"
          />
        </label>
        <div v-if="several" class="strip">
          <div ref="strip" class="thumbs">
            <button
              v-for="(p, i) in pictures"
              :key="p.key"
              :aria-label="`${i + 1}: ${p.name}`"
              :aria-current="i === index"
              @click="open(i)"
            >
              <img :src="p.src" alt="" loading="lazy" decoding="async" draggable="false" />
              <CutoutMark v-if="cutouts.has(p.key)" />
            </button>
          </div>
          <button class="next" @click="open((index + 1) % pictures.length)">Next</button>
        </div>
      </div>

      <SelectionActions
        class="actions"
        :count="pictures.length"
        :uploading="busy"
        :can-edit="false"
        @upload="upload"
      />
    </div>
  </div>
</template>

<script>
import { ref } from 'vue'

// The user moved a picture, and does not need the hint again until the page closes
const learned = ref(false)
</script>

<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onMounted, shallowReactive, watch } from 'vue'
import CutoutMark from './CutoutMark.vue'
import SelectionActions from './SelectionActions.vue'
import { useBackLayer } from '../composables/useBack.js'
import { borderPercent } from '../composables/useEditor.js'
import { cutouts } from '../stores/cutouts.js'
import {
  MODES, isLowRes, isSame, keepInside, limits, modeOf, move, presets, rubberBand, sliderToZoom, snapToCentre,
  snapZoom, startCutout, transformOf, zoom, zoomToSlider
} from '../utils/cutout.js'

const NAMES = { fill: 'Fill screen', whole: 'Whole picture', border: 'With border' }
const ICONS = {
  fill: { x: 1, y: 1, width: 30, height: 16 },
  whole: { x: 10, y: 1, width: 12, height: 16 },
  border: { x: 11.5, y: 4, width: 9, height: 10 }
}
const HINT = window.matchMedia('(pointer: coarse)').matches
  ? 'Drag to move, pinch to zoom'
  : 'Drag to move, scroll to zoom'

const SNAP_PX = 5
const TAP_PX = 8
const DOUBLE_TAP_MS = 320
const SLOW_MS = 10000 // the wait for the next small picture
const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }

const props = defineProps({
  // [{ key, name, src, large, width, height }]. Without a size, the size of the loaded image counts
  pictures: { type: Array, required: true }
})
const emit = defineEmits(['close', 'upload']) // upload: true if the TV must also display the picture

const showToast = inject('showToast')
useBackLayer(() => emit('close'))

const root = ref(null)
const stage = ref(null)
const frame = ref(null)
const layer = ref(null)
const slider = ref(null)
const strip = ref(null)

const key = ref(props.pictures[0].key)
// "Hide on TV" can remove a picture while the editor is open
const index = computed(() => Math.max(0, props.pictures.findIndex(p => p.key === key.value)))
const picture = computed(() => props.pictures[index.value])
const several = computed(() => props.pictures.length > 1)

const loaded = shallowReactive({}) // key -> size of the loaded image
const sizeOf = (p) => (p.width && p.height ? { width: p.width, height: p.height } : loaded[p.key])
const size = computed(() => sizeOf(picture.value))
const ratio = computed(() => size.value && { aspectRatio: `${size.value.width} / ${size.value.height}` })

const ready = ref(false)
const failed = ref(false)
const busy = ref(false)
const active = ref(null) // the button that has this cutout
const lowRes = ref(false)

// --- The cutout that the user sees ---

let cutout = null
let shape = null // the size of its picture
let subject = null // its picture
let lastMode = null
let changed = false // not in the memory yet
const touched = new Set() // the pictures that the user changed after the last "Use for all"

const draw = (shown = cutout) => {
  layer.value.style.transform = transformOf(shown, shape)
  // These change only a few times in a drag
  active.value = modeOf(cutout, shape, borderPercent.value, lastMode)
  // The Met gives no size. Then the row of the upload tells it
  lowRes.value = Boolean(picture.value.width) && isLowRes(cutout, shape)
}

const drawSlider = () => {
  const range = limits(shape)
  slider.value.value = zoomToSlider(cutout.w, range)
  slider.value.setAttribute('aria-valuetext', `${Math.round(presets(shape, 0).fill.w / cutout.w * 100)}%`)
}

const change = (next, { smooth = false } = {}) => {
  cutout = next
  touch()
  layer.value.classList.toggle('smooth', smooth)
  draw()
}

const touch = () => {
  changed = true
  touched.add(subject.key)
  modeOfAll.value = null
}

// A square small picture can come from a picture that is a little higher than wide. The server then starts
// with another button than the editor
const isSureStart = (p) => Boolean(p.width && p.height) || sizeOf(p).width !== sizeOf(p).height

// The start cutout needs no memory if the server uses the same one
const entryFor = (p, value) => {
  const isStart = isSame(value, startCutout(sizeOf(p), borderPercent.value), sizeOf(p))
  return [p.key, isStart && isSureStart(p) ? null : value]
}

const save = () => {
  if (!shape || (!changed && (isSureStart(subject) || cutouts.has(subject.key)))) return
  changed = false
  cutouts.save([entryFor(subject, cutout)])
}

const settle = () => {
  if (changed) learned.value = true
  clearTimeout(wheelTimer)
  wheel = null
  layer.value.classList.remove('moving')
  save()
}

const show = () => {
  save()
  if (subject?.key !== picture.value.key) {
    failed.value = false
    lastMode = null
    pointers.clear()
  }
  shape = size.value
  subject = picture.value
  ready.value = Boolean(shape)
  if (!shape) {
    active.value = null
    lowRes.value = false
    return
  }
  cutout = cutouts.get(subject.key) ?? startCutout(shape, borderPercent.value)
  layer.value.classList.remove('smooth')
  draw()
  drawSlider()
}

watch([() => picture.value.key, size, borderPercent], show, { flush: 'post' })

// The event can come from the picture before, which is not on the page any more
const onLoad = ({ target }) => {
  loaded[target.dataset.key] = { width: target.naturalWidth, height: target.naturalHeight }
}

const onError = ({ target }) => {
  if (target.dataset.key === picture.value.key) failed.value = true
}

const onLarge = async ({ target }) => {
  // Decode it first, so that the picture does not stop under the finger
  await target.decode().catch(() => {})
  target.classList.add('shown')
  const next = props.pictures[index.value + 1]
  if (next?.large) new Image().src = next.large
}

// --- Buttons, slider, keys ---

const choose = (mode) => {
  lastMode = mode
  change(presets(shape, borderPercent.value)[mode], { smooth: true })
  drawSlider()
  save()
}

const zoomTo = (w, at) => {
  change(zoom(cutout, shape, w, at))
}

const onSlider = () => {
  zoomTo(snapZoom(sliderToZoom(slider.value.valueAsNumber, limits(shape)), shape, borderPercent.value))
  slider.value.setAttribute('aria-valuetext', `${Math.round(presets(shape, 0).fill.w / cutout.w * 100)}%`)
}

const open = (i) => { key.value = props.pictures[i].key }

watch(index, async () => {
  await nextTick()
  strip.value?.children[index.value]?.scrollIntoView({ block: 'nearest', inline: 'center' })
})

// The button that all pictures have now
const modeOfAll = ref(null)

const forAllText = computed(() => {
  if (busy.value) return 'Loading the pictures...'
  if (!active.value) return 'Use for all'
  return modeOfAll.value
    ? `All ${props.pictures.length}: ${NAMES[modeOfAll.value]}`
    : `"${NAMES[active.value]}" for all ${props.pictures.length}`
})

// Stops if no picture comes for some time
const loadSizes = (all) => new Promise((resolve) => {
  let waiting = all.length
  let timer = setTimeout(resolve, SLOW_MS)
  for (const p of all) {
    const image = new Image()
    const next = () => {
      clearTimeout(timer)
      timer = setTimeout(resolve, --waiting ? SLOW_MS : 0)
    }
    image.onload = () => {
      loaded[p.key] = { width: image.naturalWidth, height: image.naturalHeight }
      next()
    }
    image.onerror = next
    image.src = p.src
  }
})

// The button, not the exact place. The Met gives no size, so the small pictures load first
const chooseForAll = async () => {
  const mode = active.value
  const all = props.pictures
  const use = (some) =>
    cutouts.save(some.map(p => entryFor(p, presets(sizeOf(p), borderPercent.value)[mode])))

  save()
  touched.clear()
  const missing = all.filter(p => !sizeOf(p))
  use(all.filter(sizeOf))
  if (missing.length > 0) {
    busy.value = true
    await loadSizes(missing)
    busy.value = false
    // The user can have changed one of them in this time
    const late = missing.filter(p => sizeOf(p) && !touched.has(p.key))
    use(late)
    if (layer.value && late.some(p => p.key === subject.key)) show()
    const lost = missing.filter(p => !sizeOf(p)).length
    if (lost > 0) {
      showToast(`Could not load ${lost} of ${all.length} pictures. "${NAMES[mode]}" is not set for them`, 'error')
      return
    }
  }
  if (touched.size === 0) modeOfAll.value = mode
}

// On the document: a button that goes off loses the focus to the page
const onKey = (e) => {
  if (e.target === document.body) stage.value.focus({ preventScroll: true })
  else if (!root.value.contains(e.target)) return
  const arrow = ARROWS[e.key]
  if (e.key === 'Escape') emit('close')
  else if (e.key === 'Tab') keepFocus(e)
  else if (e.ctrlKey || e.metaKey || e.altKey) return
  else if (several.value && e.key === 'PageDown') open((index.value + 1) % props.pictures.length)
  else if (several.value && e.key === 'PageUp') open((index.value + props.pictures.length - 1) % props.pictures.length)
  else if (!ready.value) return
  else if (arrow && e.target !== slider.value) {
    const step = e.shiftKey ? 0.1 : 0.01
    const next = move(cutout, shape, arrow[0] * step, arrow[1] * step * 16 / 9)
    change(keepInside(next, shape))
    settleLater()
  } else if (['+', '=', '-'].includes(e.key)) {
    zoomTo(cutout.w * (e.key === '-' ? 1.05 : 1 / 1.05))
    drawSlider()
    settleLater()
  } else return
  if (e.key !== 'Tab') e.preventDefault()
}

const keepFocus = (e) => {
  const all = [...root.value.querySelectorAll('button:not(:disabled), input:not(:disabled), [tabindex="0"]')]
  const [from, to] = e.shiftKey ? [all[0], all.at(-1)] : [all.at(-1), all[0]]
  if (document.activeElement !== from && document.activeElement !== root.value) return
  e.preventDefault()
  to.focus()
}

// --- Finger and mouse ---

const pointers = new Map() // id -> { x, y }
let start = null // of the movement with the current number of fingers
let box = null // the frame on the screen
let lastTap = null
let moved = false

const centreOf = () => {
  const [a, b = a] = pointers.values()
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) }
}

const inFrame = (x, y) => ({ x: (x - box.left) / box.width, y: (y - box.top) / box.height })

const onDown = (e) => {
  if (!ready.value || (e.pointerType === 'mouse' && e.button !== 0)) return
  if (pointers.size === 0) {
    moved = false
    settle()
  }
  stage.value.setPointerCapture(e.pointerId)
  box = frame.value.getBoundingClientRect()
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
  if (pointers.size > 1) moved = true
  start = { ...centreOf(), cutout }
  layer.value.classList.remove('smooth')
  layer.value.classList.add('moving')
}

const onMove = (e) => {
  const pointer = pointers.get(e.pointerId)
  if (!pointer) return
  pointer.x = e.clientX
  pointer.y = e.clientY
  const now = centreOf()
  if (!moved && Math.hypot(now.x - start.x, now.y - start.y) < TAP_PX / 2) return
  moved = true

  let next = start.cutout
  if (pointers.size > 1 && start.distance > 0 && now.distance > 0) {
    const w = snapZoom(next.w * start.distance / now.distance, shape, borderPercent.value)
    next = zoom(next, shape, w, inFrame(start.x, start.y))
  }
  const raw = move(next, shape, (now.x - start.x) / box.width, (now.y - start.y) / box.height)
  const near = { x: SNAP_PX / box.width, y: SNAP_PX / box.height }
  cutout = keepInside(snapToCentre(raw, shape, near), shape)
  touch()
  draw(rubberBand(raw, cutout))
}

const onUp = (e) => {
  if (!pointers.delete(e.pointerId)) return
  if (pointers.size > 0) {
    start = { ...centreOf(), cutout }
    return
  }
  layer.value.classList.add('smooth') // back from past the edge
  draw()
  drawSlider() // not in the movement: the slider needs a layout of the page
  if (moved) settle()
  else layer.value.classList.remove('moving')
  if (moved || e.type !== 'pointerup') {
    lastTap = null
    return
  }
  const tap = { x: e.clientX, y: e.clientY, time: e.timeStamp }
  if (lastTap && tap.time - lastTap.time < DOUBLE_TAP_MS && Math.hypot(tap.x - lastTap.x, tap.y - lastTap.y) < 30) {
    lastTap = null
    choose(active.value === 'fill' ? 'whole' : 'fill')
  } else {
    lastTap = tap
  }
}

// { width, cutout }: the width without the snap, so that a slow wheel can leave a snap, and the last result
let wheel = null
let wheelTimer = null

const settleLater = () => {
  clearTimeout(wheelTimer)
  wheelTimer = setTimeout(settle, 250)
}

const onWheel = (e) => {
  if (!ready.value || pointers.size > 0) return
  if (wheel?.cutout !== cutout) { // also after a button, a key or another picture
    wheel = { width: cutout.w }
    box = frame.value.getBoundingClientRect()
  }
  const lines = e.deltaMode === 1 ? 16 : 1
  const { min, max } = limits(shape)
  // ctrlKey: a pinch on a touchpad, which sends small numbers
  const factor = Math.exp(Math.max(-100, Math.min(100, e.deltaY * lines)) * (e.ctrlKey ? 0.01 : 0.0015))
  wheel.width = Math.max(min, Math.min(max, wheel.width * factor))
  zoomTo(snapZoom(wheel.width, shape, borderPercent.value), inFrame(e.clientX, e.clientY))
  wheel.cutout = cutout
  drawSlider()
  settleLater()
}

// --- Open, close, upload ---

const upload = (display) => {
  save()
  emit('upload', display)
}

const before = document.activeElement

onMounted(() => {
  document.addEventListener('keydown', onKey)
  show()
  stage.value.focus({ preventScroll: true })
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  clearTimeout(wheelTimer)
  save()
  before?.focus?.({ preventScroll: true })
})
</script>

<style scoped>
.editor-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  background: rgba(0, 0, 0, 0.8);
}

.editor {
  flex: 1;
  min-width: 0;
  display: grid;
  grid-template: auto minmax(0, 1fr) auto auto / minmax(0, 1fr);
  padding: env(safe-area-inset-top) env(safe-area-inset-right) 0 env(safe-area-inset-left);
  background: #1a1a2e;
  outline: none;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
  /* No page zoom and no pull-to-refresh, also next to the picture */
  touch-action: none;
}

.head {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  padding: 0 8px 0 16px;
}

.head h2 {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: white;
  font-size: 1rem;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position {
  flex: none;
  color: #ccc;
  font-size: 14px;
}

/* The picture */
.stage {
  position: relative;
  container-type: size;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: #07070d;
  cursor: grab;
  touch-action: none;
  outline: none;
}

.stage:active {
  cursor: grabbing;
}

.frame {
  position: relative;
  /* A touch at the left or right edge is the Back gesture of the phone */
  width: min(100cqw - 48px, (100cqh - 32px) * 16 / 9);
  aspect-ratio: 16 / 9;
}

/* On whole pixels. Without this, the browser rounds the frame and the picture to different pixels, and a
   white line shows that the TV does not have */
@supports (width: round(down, 1px, 1px)) {
  .frame {
    --width: round(down, min(100cqw - 48px, (100cqh - 32px) * 16 / 9), 16px);
    position: absolute;
    top: round(down, (100cqh - var(--width) * 9 / 16) / 2, 1px);
    left: round(down, (100cqw - var(--width)) / 2, 1px);
    width: var(--width);
  }
}

.white,
.mask {
  position: absolute;
  inset: 0;
}

.white {
  background: white;
}

.picture {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  transform-origin: 0 0;
}

.picture.moving {
  will-change: transform;
}

.picture.smooth {
  transition: transform 0.2s ease-out;
}

@media (prefers-reduced-motion: reduce) {
  .picture.smooth {
    transition: none;
  }
}

.picture img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none; /* no menu after a long press */
}

.picture .large:not(.shown) {
  visibility: hidden;
}

/* Dark outside of the frame */
.mask {
  box-shadow: 0 0 0 2px #4a90d9, 0 0 0 200vmax rgba(7, 7, 13, 0.7);
  pointer-events: none;
}

.stage:focus-visible .mask {
  box-shadow: 0 0 0 3px #4a90d9, 0 0 0 6px white, 0 0 0 200vmax rgba(7, 7, 13, 0.7);
}

.message {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: #ff9999;
}

.hint {
  position: absolute;
  bottom: 8px;
  left: 50%;
  padding: 4px 12px;
  transform: translateX(-50%);
  border-radius: 12px;
  background: rgba(7, 7, 13, 0.75);
  color: white;
  font-size: 13px;
  white-space: nowrap;
  pointer-events: none;
}

/* The controls */
.controls {
  display: grid;
  align-content: start;
  gap: 8px;
  min-height: 0;
  overflow-y: auto;
  padding: 12px;
  color: #ccc;
  font-size: 14px;
}

.editor button {
  border: none;
  border-radius: 4px;
  color: white;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
}

.editor button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.editor button:focus-visible,
.zoom input:focus-visible {
  outline: 2px solid white;
  outline-offset: -2px;
}

.editor .done {
  flex: none;
  min-height: 44px;
  padding: 0 12px;
  background: none;
  color: #ccc;
}

.editor .done:hover {
  color: white;
}

.modes {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.modes button {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 5px;
  height: 54px;
  padding: 0;
  background: #2a2a4e;
  color: #ccc;
  font-size: 13px;
  white-space: nowrap;
}

.modes svg {
  width: 32px;
  fill: none;
}

.modes .tv {
  stroke: currentColor;
  stroke-width: 1.5;
}

.modes .art {
  fill: currentColor;
}

.modes .active {
  background: #4a90d9;
  color: white;
}

.for-all {
  height: 44px;
  padding: 0 12px;
  background: #3a3a5e;
}

.zoom span {
  display: flex;
  justify-content: space-between;
}

.zoom strong {
  color: #ffaa00;
  font-weight: 500;
}

.zoom input {
  display: block;
  width: 100%;
  height: 44px;
  margin: 0;
  accent-color: #4a90d9;
  touch-action: none;
}

.strip {
  display: flex;
  gap: 8px;
  min-width: 0;
}

.thumbs {
  flex: 1;
  min-width: 0;
  display: flex;
  gap: 6px;
  overflow-x: auto;
  overscroll-behavior: contain;
  touch-action: pan-x;
  scrollbar-width: none;
}

.thumbs button {
  position: relative;
  flex: none;
  width: 48px;
  height: 48px;
  overflow: hidden;
  padding: 0;
  border: 2px solid transparent;
  background: #2a2a4e;
}

.thumbs button[aria-current='true'] {
  border-color: #4a90d9;
}

.thumbs img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.thumbs .cutout-mark {
  top: 2px;
  right: 2px;
}

.next {
  flex: none;
  padding: 0 16px;
  background: #3a3a5e;
}

.actions :deep(.actions) {
  flex: 1;
  flex-wrap: nowrap;
}

.actions :deep(button) {
  min-height: 44px;
  padding: 0 12px;
  white-space: nowrap;
}

.actions :deep(button.primary) {
  flex: 1;
}

/* A turned phone and a PC: the controls are at the right */
@media (orientation: landscape) {
  .editor {
    grid-template: auto minmax(0, 1fr) auto / minmax(0, 1fr) 288px;
  }

  .stage {
    grid-row: 1 / -1;
  }

  .head,
  .controls,
  .actions {
    grid-column: 2;
  }

  .head {
    grid-row: 1;
    min-height: 44px;
  }

  .controls {
    padding-block: 4px 8px;
  }
}

/* The room of a phone in landscape */
@media (orientation: landscape) and (max-height: 500px) {
  .controls {
    gap: 6px;
    overscroll-behavior: contain;
    touch-action: pan-y; /* with the address bar of the browser, they can need a scroll */
  }

  .modes button {
    height: 50px;
  }

  .actions {
    padding: 6px 12px;
  }
}

/* A dialog */
@media (orientation: landscape) and (min-width: 1000px) and (min-height: 560px) {
  .editor-overlay {
    align-items: center;
    justify-content: center;
    padding: 16px;
  }

  .editor {
    max-width: 1500px;
    height: 100%;
    max-height: 760px;
    overflow: hidden;
    border: 1px solid #2a2a4e;
    border-radius: 8px;
  }
}

@media (orientation: landscape) and (min-width: 1000px) and (min-height: 700px) {
  .editor {
    grid-template-columns: minmax(0, 1fr) 320px;
  }

  .controls {
    gap: 16px;
    padding: 12px 16px;
  }

  .thumbs {
    flex-wrap: wrap;
    max-height: 210px;
    overflow: hidden auto;
    touch-action: pan-y;
  }

  .next {
    height: 48px;
  }
}
</style>
