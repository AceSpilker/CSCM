<script setup lang="ts">
/** 状态标签页（原型 .tabs/.tab/.cnt，docs/modules.html 列表页模板）。 */
export interface TabItem {
  key: string
  label: string
  count?: number | string
  cntClass?: '' | 'warn' | 'danger'
}
defineProps<{ items: TabItem[]; active: string }>()
defineEmits<{ (e: 'change', key: string): void }>()
</script>

<template>
  <div class="tabs">
    <div
      v-for="it in items"
      :key="it.key"
      class="tab"
      :class="{ active: it.key === active }"
      @click="$emit('change', it.key)"
    >
      {{ it.label }}
      <span v-if="it.count !== undefined" class="cnt" :class="it.cntClass">{{ it.count }}</span>
    </div>
  </div>
</template>
