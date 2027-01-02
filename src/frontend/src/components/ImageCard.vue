<template>
  <div
    ref="cardRef"
    class="image-card"
    :class="{ selected, current: isCurrent }"
    :style="{ aspectRatio: computedAspectRatio }"
    @click="$emit('preview')"
    @contextmenu="onContextMenu"
    @touchstart.passive="onTouchStart"
    @touchend="onTouchEnd"
    @touchmove.passive="onTouchMove"
    @touchcancel="stopLongPress"
  >
    <div class="checkbox" @click.stop="$emit('toggle')">
      <input type="checkbox" :checked="selected" />
    </div>
    <img
      v-if="isVisible && thumbnailUrl && !imgError"
      :src="thumbnailUrl"
      :alt="displayName"
      @error="imgError = true"
      @load="onImageLoaded"
      :class="{ loaded: imgLoaded }"
    />
    <div v-else class="placeholder">
      <span>{{ displayName.slice(0, 2).toUpperCase() }}</span>
    </div>
    <CutoutMark v-if="cutouts.has(pictureKey(image))" />
    <div class="overlay">
      <span class="name">{{ displayName }}</span>
      <span v-if="isCurrent" class="current-badge">NOW</span>
      <span v-else-if="image.on_tv" class="current-badge on-tv">On TV</span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, inject, onMounted, onUnmounted, nextTick } from 'vue'
import CutoutMark from './CutoutMark.vue'
import { cutouts } from '../stores/cutouts.js'
import { localThumbnail } from '../utils/api.js'
import { pictureKey } from '../utils/museums.js'

// Get scroll container from parent ImageGrid for proper IntersectionObserver root
const scrollContainer = inject('scrollContainer', ref(null))

const props = defineProps({
  image: { type: Object, required: true },
  selected: { type: Boolean, default: false },
  isCurrent: { type: Boolean, default: false },
  isLocal: { type: Boolean, default: true }
})

const emit = defineEmits(['toggle', 'preview'])

const cardRef = ref(null)
const isVisible = ref(false)
const imgError = ref(false)
const imgLoaded = ref(false)
const loadedSize = ref(null)

const onImageLoaded = (e) => {
  imgLoaded.value = true
  loadedSize.value = { width: e.target.naturalWidth, height: e.target.naturalHeight }
}

const LONG_PRESS_DELAY = 500
const TOUCH_SLOP = 10 // a finger that rests still moves some pixels
let touch = null // the finger on this card: { x, y, timer, selected }

let observer = null

onMounted(() => {
  // Use nextTick to ensure DOM is fully rendered before observing
  nextTick(() => {
    // Use IntersectionObserver with scroll container as root
    observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            isVisible.value = true
            // Once visible, stop observing (image stays loaded)
            observer?.unobserve(entry.target)
          }
        })
      },
      {
        root: scrollContainer.value, // Use grid container as root
        rootMargin: '200px 0px', // Preload 200px ahead
        threshold: 0
      }
    )

    if (cardRef.value) {
      observer.observe(cardRef.value)
    }
  })
})

onUnmounted(() => {
  stopLongPress()
  if (observer && cardRef.value) {
    observer.unobserve(cardRef.value)
  }
  observer = null
})

// A long press selects the picture. A tap opens it, or selects it if others are selected (ImageGrid.vue)
const onTouchStart = (e) => {
  stopLongPress()
  if (e.touches.length > 1) return
  const { clientX: x, clientY: y } = e.touches[0]
  const press = { x, y, selected: false }
  press.timer = setTimeout(() => {
    press.selected = true
    emit('toggle')
  }, LONG_PRESS_DELAY)
  touch = press
}

const onTouchMove = (e) => {
  if (!touch) return
  const { clientX, clientY } = e.touches[0]
  if (Math.hypot(clientX - touch.x, clientY - touch.y) > TOUCH_SLOP) clearTimeout(touch.timer)
}

const stopLongPress = () => {
  clearTimeout(touch?.timer)
  touch = null
}

const onTouchEnd = (e) => {
  // Without this, the click that follows opens the picture, or the checkbox changes back
  if (touch?.selected) e.preventDefault()
  stopLongPress()
}

// The menu of the browser would stop the long press. The right mouse button keeps it
const onContextMenu = (e) => {
  if (touch) e.preventDefault()
}

const thumbnailUrl = computed(() => {
  if (imgError.value) return null
  // Museum images have a direct thumbnail URL
  if (props.image.thumbnail) {
    return props.image.thumbnail
  }
  if (props.isLocal) {
    return localThumbnail(props.image.path)
  }
  // TV artwork - fetch thumbnail from TV
  if (props.image.content_id) {
    return `/api/tv/artwork/${encodeURIComponent(props.image.content_id)}/thumbnail`
  }
  return null
})

const displayName = computed(() => {
  if (props.isLocal) {
    return props.image.name
  }
  // Museum images have a title
  if (props.image.title) {
    return props.image.title
  }
  // Local images in a collection have a file name
  return props.image.name || props.image.content_id || 'Unknown'
})

const computedAspectRatio = computed(() => {
  // The Met gives no image size, so use the size of the loaded thumbnail
  const w = props.image.width || loadedSize.value?.width
  const h = props.image.height || loadedSize.value?.height

  if (!w || !h) {
    return 16 / 9  // Default fallback
  }

  let ratio = w / h

  // Cap extreme ratios to prevent layout issues
  // Min 1:2 (portrait), Max 3:1 (landscape)
  ratio = Math.max(ratio, 0.5)   // No taller than 1:2
  ratio = Math.min(ratio, 3)     // No wider than 3:1

  return ratio
})
</script>

<style scoped>
.image-card {
  position: relative;
  width: 100%;
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none; /* iPhone: no image menu after a long press */
  border: 3px solid transparent;
  transition: border-color 0.2s, transform 0.2s;
  background: #2a2a4e;
}

.image-card:hover {
  transform: scale(1.02);
}

.image-card.selected {
  border-color: #4a90d9;
}

.image-card.current {
  border-color: #44ff44;
}

.checkbox {
  position: absolute;
  top: 0;
  left: 0;
  z-index: 2;
  /* 44 x 44 px for a finger */
  padding: 8px 16px 16px 8px;
}

.checkbox input {
  display: block;
  margin: 0;
  width: 20px;
  height: 20px;
  cursor: pointer;
}

img {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0;
  transition: opacity 0.3s ease;
}

img.loaded {
  opacity: 1;
}

.placeholder {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 2rem;
  font-weight: bold;
  color: #666;
  background: linear-gradient(135deg, #2a2a4e, #1a1a2e);
}

.overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  padding: 8px;
  background: linear-gradient(transparent, rgba(0,0,0,0.8));
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.name {
  font-size: 0.75rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 70%;
}

.current-badge {
  background: #44ff44;
  color: black;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 0.7rem;
  font-weight: bold;
}

.on-tv {
  flex: none;
  background: #3a3a5e;
  color: white;
}
</style>
