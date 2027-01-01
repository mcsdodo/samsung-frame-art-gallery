<template>
  <!-- The action bar of the phone. It replaces the navigation while pictures are selected. -->
  <ActionBar>
    <button v-if="canPreview" class="secondary" @click="$emit('preview')">Preview</button>
    <button class="secondary" :disabled="uploading" @click="$emit('upload', false)">
      Upload ({{ count }})
    </button>
    <button class="primary" :disabled="uploading" @click="$emit('upload', true)">
      Upload & Display
    </button>
  </ActionBar>
</template>

<script setup>
import ActionBar from './ActionBar.vue'

defineProps({
  count: { type: Number, required: true },
  uploading: { type: Boolean, default: false },
  canPreview: { type: Boolean, default: true }
})

defineEmits(['preview', 'upload']) // upload: true if the TV must also display the picture
</script>
