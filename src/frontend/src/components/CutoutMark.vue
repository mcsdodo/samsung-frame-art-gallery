<template>
  <!-- On a picture with an own cutout -->
  <span class="cutout-mark" role="img" aria-label="Edited" title="Edited">
    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 2v12h12M2 6h12v12" /></svg>
  </span>
</template>

<style scoped>
.cutout-mark {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 2;
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  background: #4a90d9;
}

svg {
  width: 14px;
  fill: none;
  stroke: white;
  stroke-width: 2;
}
</style>
