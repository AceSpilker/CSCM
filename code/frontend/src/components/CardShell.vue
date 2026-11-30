<script setup lang="ts">
/** 卡片骨架（docs/frontend.html 布局约束）：头 auto / 体 minmax(0,1fr)，只有体滚动。 */
defineProps<{ title?: string; sub?: string; flush?: boolean }>()
</script>

<template>
  <section class="card">
    <div v-if="title || $slots.head" class="card-head">
      <slot name="head">
        <h3 class="card-title">{{ title }}</h3>
        <span style="color: var(--t3); font-size: 12.5px">{{ sub }}</span>
        <div style="flex: 1" />
        <slot name="extra" />
      </slot>
    </div>
    <div class="card-body" :class="{ flush }">
      <slot />
    </div>
  </section>
</template>
