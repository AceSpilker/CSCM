<script setup lang="ts">
/** 页面骨架（docs/frontend.html 布局约束）：页头 auto / 主体 minmax(0,1fr)，主区本身不滚动。 */
defineProps<{ title: string; desc?: string }>()
</script>

<template>
  <div class="page">
    <div class="pg-head">
      <div style="display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: end">
        <div style="min-width: 0">
          <div class="pg-title">{{ title }}</div>
          <div v-if="desc" class="pg-desc">{{ desc }}</div>
        </div>
        <div class="pg-actions">
          <slot name="actions" />
        </div>
      </div>
    </div>
    <div class="pg-body">
      <slot />
    </div>
  </div>
</template>
