<template>
  <div
    ref="cardRef"
    class="image-card"
    :class="{ selected, current: isCurrent }"
    :style="{ aspectRatio: computedAspectRatio }"
    @click="onCardClick"
    @dblclick.stop="$emit('preview')"
    @touchstart="onTouchStart"
    @touchend="onTouchEnd"
    @touchmove="onTouchMove"
    @touchcancel="onTouchCancel"
  >
    <div class="checkbox" @click.stop="onCardClick">
      <input type="checkbox" :checked="selected" tabindex="-1" aria-hidden="true" />
    </div>
    <button
      type="button"
      class="preview-trigger"
      @click.stop="$emit('preview')"
      @touchstart.stop
      aria-label="Preview image"
      title="View full image"
    >
      <span class="preview-trigger-icon" aria-hidden="true">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="15 3 21 3 21 9" />
          <polyline points="9 21 3 21 3 15" />
          <line x1="21" y1="3" x2="14" y2="10" />
          <line x1="3" y1="21" x2="10" y2="14" />
        </svg>
      </span>
    </button>
    <img
      v-if="isVisible && thumbnailUrl && !imgError"
      :src="thumbnailUrl"
      :alt="displayName"
      @error="imgError = true"
      @load="imgLoaded = true"
      :class="{ loaded: imgLoaded }"
    />
    <div v-else class="placeholder">
      <span>{{ displayName.slice(0, 2).toUpperCase() }}</span>
    </div>
    <div class="overlay">
      <span class="name">{{ displayName }}</span>
      <span v-if="isCurrent" class="current-badge">NOW</span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, inject, onMounted, onUnmounted, nextTick } from 'vue'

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
const longPressTimer = ref(null)
const LONG_PRESS_DELAY = 500
const LONG_PRESS_MOVE_THRESHOLD = 10
let touchStartPos = { x: 0, y: 0 }
let longPressTriggered = false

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
  if (longPressTimer.value) {
    clearTimeout(longPressTimer.value)
    longPressTimer.value = null
  }
  if (observer && cardRef.value) {
    observer.unobserve(cardRef.value)
  }
  observer = null
})

const clearLongPressTimer = () => {
  if (longPressTimer.value) {
    clearTimeout(longPressTimer.value)
    longPressTimer.value = null
  }
}

const onTouchStart = (e) => {
  clearLongPressTimer()
  longPressTriggered = false
  if (e.touches && e.touches.length > 0) {
    touchStartPos = {
      x: e.touches[0].clientX,
      y: e.touches[0].clientY
    }
  }
  longPressTimer.value = setTimeout(() => {
    longPressTimer.value = null
    longPressTriggered = true
    emit('preview')
  }, LONG_PRESS_DELAY)
}

const onTouchMove = (e) => {
  if (!longPressTimer.value || !e.touches || e.touches.length === 0) return
  const dx = e.touches[0].clientX - touchStartPos.x
  const dy = e.touches[0].clientY - touchStartPos.y
  if (Math.hypot(dx, dy) > LONG_PRESS_MOVE_THRESHOLD) {
    clearLongPressTimer()
  }
}

const onTouchEnd = () => {
  clearLongPressTimer()
}

const onTouchCancel = () => {
  clearLongPressTimer()
}

const onCardClick = (e) => {
  if (longPressTriggered) {
    longPressTriggered = false
    e.preventDefault()
    e.stopPropagation()
    return
  }
  emit('toggle')
}

const thumbnailUrl = computed(() => {
  if (imgError.value) return null
  // Met images have direct thumbnail URL
  if (props.image.thumbnail) {
    return props.image.thumbnail
  }
  if (props.isLocal) {
    return `/api/images/${encodeURIComponent(props.image.path)}/thumbnail`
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
  // Met images have title
  if (props.image.title) {
    return props.image.title
  }
  return props.image.content_id || 'Unknown'
})

const computedAspectRatio = computed(() => {
  const w = props.image.width
  const h = props.image.height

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
  border: 3px solid transparent;
  transition: border-color 0.2s, transform 0.2s;
  background: #2a2a4e;
  -webkit-touch-callout: none;
  user-select: none;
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
  width: 44px;
  height: 44px;
  display: flex;
  align-items: flex-start;
  justify-content: flex-start;
  padding: 8px;
  box-sizing: border-box;
}

.checkbox input {
  width: 20px;
  height: 20px;
  margin: 0;
  cursor: pointer;
  pointer-events: none;
}

.preview-trigger {
  position: absolute;
  top: 0;
  right: 0;
  z-index: 2;
  width: 44px;
  height: 44px;
  padding: 0;
  border: none;
  background: transparent;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.2s ease;
}

.preview-trigger:focus-visible {
  opacity: 1;
}

.preview-trigger-icon {
  width: 28px;
  height: 28px;
  border-radius: 9999px;
  background: rgba(15, 15, 26, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  backdrop-filter: blur(4px);
}

@media (hover: hover) and (pointer: fine) {
  .image-card:hover {
    transform: scale(1.02);
  }

  .image-card:hover .preview-trigger {
    opacity: 1;
  }
}

@media (hover: none), (max-width: 767px) {
  .image-card:hover {
    transform: none;
  }

  .preview-trigger {
    opacity: 0.9;
  }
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
  -webkit-user-drag: none;
  user-select: none;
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
</style>
