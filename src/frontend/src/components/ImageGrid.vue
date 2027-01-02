<template>
  <div class="image-grid-container">
    <!-- On the phone, the header of the app has these controls while pictures are selected -->
    <div v-if="!isPhone" class="grid-header">
      <div class="select-controls">
        <label class="select-all">
          <input
            type="checkbox"
            :checked="allSelected"
            @change="$emit('select-all', $event.target.checked)"
          />
          Select All ({{ selectedCount }}/{{ images.length }}<template v-if="hasUnloaded"> loaded, {{ totalCount }} total</template>)
        </label>
        <button
          v-if="selectedCount > 0"
          class="deselect-btn"
          @click="$emit('select-all', false)"
        >
          Deselect All
        </button>
      </div>
      <slot name="header-actions"></slot>
    </div>

    <div v-if="loading && images.length === 0" class="loading">Loading...</div>

    <div v-else-if="error && images.length === 0" class="load-error" role="alert">
      <p>{{ error }}</p>
      <button @click="$emit('retry')">Try again</button>
    </div>

    <div v-else-if="!loading && images.length === 0" class="empty">
      No images found
    </div>

    <!-- v-show, not v-else: MasonryWall throws if it unmounts while it redraws -->
    <div v-show="images.length > 0" ref="gridRef" class="grid-container" @scroll="onScroll">
      <MasonryWall
        :items="visibleImages"
        :column-width="isPhone ? 150 : 180"
        :gap="isPhone ? 12 : 16"
        :ssr-columns="4"
        :scroll-container="gridRef"
      >
        <template #default="{ item }">
          <ImageCard
            :image="item"
            :selected="selectedIds.has(item._id || item.path || item.object_id || item.content_id)"
            :is-current="currentId === (item.content_id)"
            :is-local="isLocal"
            @toggle="$emit('toggle', item)"
            @preview="$emit(selectedIds.size > 0 ? 'toggle' : 'preview', item)"
          />
        </template>
      </MasonryWall>
      <div v-if="hasMore" ref="sentinelRef" class="load-more-sentinel">
        <div v-if="loadingMore" class="loading-spinner">
          <div class="spinner"></div>
          <span>Loading more...</span>
        </div>
        <!-- The next page failed. A short list cannot scroll to ask for it again -->
        <div v-else-if="error && !hasMoreInternal" class="load-error" role="alert">
          <p>{{ error }}</p>
          <button @click="$emit('retry')">Try again</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, onMounted, onUnmounted, provide } from 'vue'
import MasonryWall from '@yeger/vue-masonry-wall'
import ImageCard from './ImageCard.vue'
import { isPhone } from '../composables/useScreen.js'
import { nextCount } from '../utils/sort.js'

const BATCH_SIZE = 24

const props = defineProps({
  images: { type: Array, default: () => [] },
  selectedIds: { type: Set, default: () => new Set() },
  currentId: { type: String, default: null },
  loading: { type: Boolean, default: false },
  loadingMore: { type: Boolean, default: false },
  isLocal: { type: Boolean, default: true },
  hasMoreExternal: { type: Boolean, default: false },
  totalCount: { type: Number, default: null },
  error: { type: String, default: null }
})

const emit = defineEmits(['toggle', 'select-all', 'preview', 'load-more', 'retry'])

const gridRef = ref(null)
const sentinelRef = ref(null)
const displayCount = ref(BATCH_SIZE)
let observer = null

// Provide scroll container to child ImageCards for IntersectionObserver
provide('scrollContainer', gridRef)

const visibleImages = computed(() => props.images.slice(0, displayCount.value))
const hasMoreInternal = computed(() => displayCount.value < props.images.length)
const hasMore = computed(() => hasMoreInternal.value || props.hasMoreExternal)
const selectedCount = computed(() => props.selectedIds.size)
const hasUnloaded = computed(() => props.totalCount !== null && props.totalCount > props.images.length)
const allSelected = computed(() =>
  props.images.length > 0 && props.selectedIds.size === props.images.length
)

// Start from the top when the list changes. The same list with some images more or less keeps the place
// of the user: a next page of the museum, or an upload that changes the TV list or "Hide on TV"
watch(() => props.images, (next, old) => {
  displayCount.value = nextCount(displayCount.value, next, old, BATCH_SIZE)
}, { deep: false })

const loadMore = () => {
  if (hasMoreInternal.value) {
    // Still have local images to reveal
    displayCount.value = Math.min(displayCount.value + BATCH_SIZE, props.images.length)
  } else if (props.hasMoreExternal && !props.error) {
    // Need to fetch more from API. After an error only the button asks again: the message changes the
    // height of the list, and that is a new scroll
    emit('load-more')
  }
}

const onScroll = () => {
  // Fallback scroll handler if IntersectionObserver doesn't work
  if (!gridRef.value || !hasMore.value) return
  const { scrollTop, scrollHeight, clientHeight } = gridRef.value
  if (scrollTop + clientHeight >= scrollHeight - 200) {
    loadMore()
  }
}

onMounted(() => {
  // Use IntersectionObserver for infinite scroll
  observer = new IntersectionObserver(
    (entries) => {
      if (entries[0]?.isIntersecting) {
        loadMore()
      }
    },
    {
      root: gridRef.value,
      rootMargin: '200px',
      threshold: 0
    }
  )

  if (sentinelRef.value) {
    observer.observe(sentinelRef.value)
  }
})

// Re-observe sentinel when it changes
watch(sentinelRef, (newSentinel, oldSentinel) => {
  if (observer) {
    if (oldSentinel) observer.unobserve(oldSentinel)
    if (newSentinel) observer.observe(newSentinel)
  }
})

onUnmounted(() => {
  if (observer) {
    observer.disconnect()
    observer = null
  }
})
</script>

<style scoped>
.image-grid-container {
  display: flex;
  flex-direction: column;
  min-height: 0; /* Allow flex child to shrink below content size */
  overflow: hidden;
  background: #12121f;
}

.grid-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.5rem 1rem;
  background: #1a1a2e;
  border-bottom: 1px solid #2a2a4e;
}

.select-controls {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.select-all {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  cursor: pointer;
}

.select-all input {
  width: 18px;
  height: 18px;
}

.deselect-btn {
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: transparent;
  color: #aaa;
  cursor: pointer;
  font-size: 0.8rem;
}

.deselect-btn:hover {
  background: #2a2a4e;
  color: white;
}

.grid-container {
  padding: 1rem;
  padding-bottom: calc(1rem + var(--dock-space, 0px)); /* see App.vue */
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}

@media (max-width: 767.98px) {
  .image-grid-container {
    flex: 1;
  }

  .grid-container {
    padding: 12px;
    padding-bottom: calc(12px + var(--dock-space, 0px));
  }
}

.load-more-sentinel {
  grid-column: 1 / -1;
  min-height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.loading-spinner {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: #888;
  padding: 1rem;
}

.spinner {
  width: 24px;
  height: 24px;
  border: 3px solid #333;
  border-top-color: #4a90d9;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.load-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1rem;
  min-height: 200px;
  padding: 1rem;
  color: #ff9999;
  text-align: center;
  overflow-wrap: anywhere;
}

.load-error button {
  padding: 0.5rem 1rem;
  border-radius: 4px;
  border: none;
  background: #3a3a5e;
  color: white;
  cursor: pointer;
}

.loading, .empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: #888;
}
</style>
