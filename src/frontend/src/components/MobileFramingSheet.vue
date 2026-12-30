<template>
  <Teleport to="body">
    <Transition name="framing-sheet">
      <div
        v-show="open"
        class="framing-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
        @click.self="$emit('close')"
      >
        <div class="framing-sheet">
          <div class="sheet-handle" @click="$emit('close')">
            <div class="handle-bar"></div>
          </div>

          <div class="sheet-header">
            <h3>{{ title }}</h3>
            <button
              type="button"
              class="sheet-close"
              aria-label="Close"
              @click="$emit('close')"
            >
              &times;
            </button>
          </div>

          <div class="sheet-body">
            <CropSettings
              :has-selection="hasSelection"
              :allow-reframe="allowReframe"
              :crop="crop"
              :matte="matte"
              :reframe="reframe"
              :even-matte="evenMatte"
              :initialized="initialized"
              :show-preview="false"
              @change="$emit('change', $event)"
            />
          </div>

          <div class="sheet-actions">
            <button
              type="button"
              class="secondary"
              :disabled="!hasSelection"
              @click="onPreview"
            >
              Preview
            </button>
            <slot></slot>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { watch, onUnmounted } from 'vue'
import CropSettings from './CropSettings.vue'

const props = defineProps({
  open: {
    type: Boolean,
    required: true
  },
  hasSelection: {
    type: Boolean,
    default: false
  },
  allowReframe: {
    type: Boolean,
    default: true
  },
  crop: {
    type: Number,
    default: undefined
  },
  matte: {
    type: Number,
    default: undefined
  },
  reframe: {
    type: Boolean,
    default: undefined
  },
  evenMatte: {
    type: Boolean,
    default: undefined
  },
  initialized: {
    type: Boolean,
    default: false
  },
  title: {
    type: String,
    default: 'Framing & Options'
  }
})

const emit = defineEmits(['close', 'change', 'preview'])

const onPreview = () => {
  emit('close')
  emit('preview')
}

const onKeydown = (e) => {
  if (e.key === 'Escape' && props.open) {
    emit('close')
  }
}

watch(() => props.open, (isOpen) => {
  if (isOpen) {
    window.addEventListener('keydown', onKeydown)
  } else {
    window.removeEventListener('keydown', onKeydown)
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.framing-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.55);
  z-index: 1000;
  display: flex;
  align-items: flex-end;
}

.framing-sheet {
  width: 100%;
  background: #1a1a2e;
  border-top: 1px solid #2a2a4e;
  border-radius: 16px 16px 0 0;
  padding: 0 1rem calc(1.25rem + var(--safe-bottom, 0px));
  box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.4);
}

.sheet-handle {
  padding: 0.75rem 0 0.35rem;
  display: flex;
  justify-content: center;
  cursor: pointer;
}

.handle-bar {
  width: 40px;
  height: 4px;
  background: #3a3a5e;
  border-radius: 2px;
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.75rem;
}

.sheet-header h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 600;
  color: #f0f0f8;
}

.sheet-close {
  min-width: 36px;
  min-height: 36px;
  border: none;
  background: transparent;
  color: #9a9ab8;
  font-size: 1.5rem;
  line-height: 1;
  cursor: pointer;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.sheet-close:active {
  background: rgba(255, 255, 255, 0.08);
}

.sheet-body {
  padding-bottom: 0.25rem;
}

.sheet-actions {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  margin-top: 1rem;
}

.sheet-actions :deep(button) {
  width: 100%;
  min-height: 44px;
  padding: 0.7rem 1rem;
  border: none;
  border-radius: 8px;
  font-size: 0.95rem;
  font-weight: 500;
  cursor: pointer;
  transition: opacity 0.2s, background 0.2s;
}

.sheet-actions :deep(button:disabled) {
  opacity: 0.45;
  cursor: not-allowed;
}

.sheet-actions :deep(button.primary) {
  background: #4a90d9;
  color: white;
}

.sheet-actions :deep(button.secondary) {
  background: #2f2f52;
  color: white;
  border: 1px solid #3f3f68;
}

.sheet-actions :deep(button.danger) {
  background: #4a2a2e;
  color: #ff9999;
}

/* Slide-up transitions */
.framing-sheet-enter-active,
.framing-sheet-leave-active {
  transition: opacity 0.2s ease;
}

.framing-sheet-enter-active .framing-sheet,
.framing-sheet-leave-active .framing-sheet {
  transition: transform 0.22s ease;
}

.framing-sheet-enter-from,
.framing-sheet-leave-to {
  opacity: 0;
}

.framing-sheet-enter-from .framing-sheet,
.framing-sheet-leave-to .framing-sheet {
  transform: translateY(100%);
}
</style>
