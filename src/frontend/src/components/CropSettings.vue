<template>
  <div class="crop-settings">
    <div v-if="allowReframe" class="reframe-field">
      <label
        class="checkbox-label"
        title="Fill 16:9 frame by cropping the image. Drag to position the crop area."
      >
        <input
          type="checkbox"
          v-model="reframeValue"
          @change="emitChange"
        />
        Re-framing
      </label>
    </div>
    <div class="crop-field" :class="{ disabled: reframeValue && allowReframe }">
      <label title="Remove edges from all sides before adding matte">Crop:</label>
      <input
        type="number"
        v-model.number="cropValue"
        min="0"
        max="50"
        step="1"
        :disabled="reframeValue && allowReframe"
        @input="emitChange"
        title="Percentage of image to crop from each edge"
      />
      <span class="unit">%</span>
    </div>
    <div class="crop-field" :class="{ disabled: isMatteDisabled }">
      <label title="Add white border around the image">Matte:</label>
      <input
        type="number"
        v-model.number="matteValue"
        min="0"
        max="50"
        step="1"
        :disabled="isMatteDisabled"
        @input="emitChange"
        title="Percentage of white border to add around the image"
      />
      <span class="unit">%</span>
    </div>
    <div class="even-matte-field">
      <label
        class="checkbox-label"
        title="Crop image to fit evenly so all 4 sides have an identical matte width instead of thicker side borders."
      >
        <input
          type="checkbox"
          v-model="evenMatteValue"
          @change="emitChange"
        />
        Even Mat
      </label>
    </div>
    <button
      v-if="showPreview"
      class="preview-btn"
      @click="$emit('preview')"
      :disabled="!hasSelection"
      title="Preview how the image will look after processing"
    >
      Preview
    </button>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'

const emit = defineEmits(['change', 'preview'])
const props = defineProps({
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
  showPreview: {
    type: Boolean,
    default: true
  }
})

const reframeValue = ref(props.reframe ?? false)
const evenMatteValue = ref(props.evenMatte ?? false)
const cropValue = ref(props.crop ?? 0)
const matteValue = ref(props.matte ?? 10)

const isMatteDisabled = computed(() =>
  Boolean(reframeValue.value && props.allowReframe && !evenMatteValue.value)
)

watch(() => props.crop, (val) => {
  if (val !== undefined && val !== cropValue.value) {
    cropValue.value = val
  }
})

watch(() => props.matte, (val) => {
  if (val !== undefined && val !== matteValue.value) {
    matteValue.value = val
  }
})

watch(() => props.reframe, (val) => {
  if (val !== undefined && val !== reframeValue.value) {
    reframeValue.value = val
  }
})

watch(() => props.evenMatte, (val) => {
  if (val !== undefined && val !== evenMatteValue.value) {
    evenMatteValue.value = val
  }
})

const emitChange = () => {
  emit('change', {
    crop: cropValue.value,
    matte: matteValue.value,
    reframe: props.allowReframe ? reframeValue.value : false,
    evenMatte: evenMatteValue.value
  })
}

onMounted(async () => {
  // If parent already initialized settings (e.g., remounted in sheet or after resize),
  // preserve user edits instead of overwriting with server defaults.
  if (props.initialized) {
    return
  }

  try {
    const res = await fetch('/api/tv/config')
    const data = await res.json()
    if (data.default_crop_percent !== undefined) {
      cropValue.value = data.default_crop_percent
    }
    if (data.default_matte_percent !== undefined) {
      matteValue.value = data.default_matte_percent
    }
    emitChange()
  } catch (e) {
    // Use defaults if config fetch fails
    emitChange()
  }
})
</script>

<style scoped>
.crop-settings {
  display: flex;
  gap: 1rem;
  align-items: center;
}

.reframe-field,
.even-matte-field {
  display: flex;
  align-items: center;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.9rem;
  color: #ccc;
  cursor: pointer;
}

.checkbox-label input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
}

.crop-field {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  transition: opacity 0.2s;
}

.crop-field.disabled {
  opacity: 0.4;
  pointer-events: none;
}

.crop-field label {
  font-size: 0.9rem;
  color: #aaa;
}

.crop-field input[type="number"] {
  width: 70px;
  padding: 0.4rem 0.6rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #2a2a4e;
  color: white;
}

.crop-field input[type="number"]:focus {
  outline: none;
  border-color: #4a90d9;
}

.crop-field input[type="number"]:disabled {
  background: #1a1a2e;
  color: #666;
}

.crop-field .unit {
  font-size: 0.9rem;
  color: #aaa;
}

.preview-btn {
  padding: 0.4rem 0.8rem;
  border-radius: 4px;
  border: 1px solid #3a3a5e;
  background: #3a3a5e;
  color: white;
  cursor: pointer;
  font-size: 0.9rem;
  transition: background 0.2s;
}

.preview-btn:hover:not(:disabled) {
  background: #4a4a6e;
}

.preview-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

@media (max-width: 767px) {
  .crop-settings {
    flex-wrap: wrap;
    gap: 0.75rem 1rem;
    width: 100%;
  }

  .reframe-field,
  .even-matte-field {
    flex: 1 1 130px;
  }

  .checkbox-label {
    min-height: 44px;
    font-size: 0.95rem;
    gap: 0.6rem;
    width: 100%;
  }

  .checkbox-label input[type="checkbox"] {
    width: 20px;
    height: 20px;
  }

  .crop-field {
    flex: 1 1 120px;
    min-height: 44px;
  }

  .crop-field label {
    font-size: 0.95rem;
    white-space: nowrap;
  }

  .crop-field input[type="number"] {
    flex: 1;
    min-width: 64px;
    width: auto;
    min-height: 44px;
    padding: 0.5rem 0.65rem;
    font-size: 1rem;
    border-radius: 6px;
  }

  .preview-btn {
    width: 100%;
    min-height: 44px;
    padding: 0.6rem 1rem;
    font-size: 0.95rem;
    border-radius: 6px;
  }
}
</style>
