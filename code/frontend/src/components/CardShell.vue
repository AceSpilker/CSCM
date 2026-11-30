<script setup lang="ts">
/** 卡片骨架（prototype .card）：头 auto / 体 minmax(0,1fr)，只有体滚动。 */
defineProps<{ title?: string; sub?: string; icon?: string; flush?: boolean }>()
</script>

<template>
  <section class="card">
    <div v-if="title || $slots.head" class="card-head">
      <slot name="head">
        <h3 class="card-title">
          <el-icon v-if="icon" :size="16" style="color: var(--p)"><component :is="icon" /></el-icon>
          {{ title }}
        </h3>
        <span class="card-sub">{{ sub }}</span>
        <div style="flex: 1" />
        <slot name="extra" />
      </slot>
    </div>
    <div class="card-body" :class="{ flush }">
      <slot />
    </div>
  </section>
</template>
