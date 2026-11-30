<script setup lang="ts">
/** 环形进度（prototype P.ring）：size 尺寸、value 0-100、label 中心主文案、sub 副文案、color / track 描边色。 */
import { computed } from 'vue'

const props = withDefaults(defineProps<{ value: number; size?: number; stroke?: number; label?: string; sub?: string; color?: string; track?: string }>(), {
  size: 112, stroke: 10, track: 'var(--surface-3)',
})
const r = computed(() => (props.size - props.stroke) / 2)
const c = computed(() => 2 * Math.PI * r.value)
const dash = computed(() => `${(c.value * Math.max(0, Math.min(100, props.value)) / 100).toFixed(2)} ${c.value.toFixed(2)}`)
</script>

<template>
  <div class="ring-wrap" :style="{ width: size + 'px', height: size + 'px' }">
    <svg :viewBox="`0 0 ${size} ${size}`">
      <circle :cx="size / 2" :cy="size / 2" :r="r" fill="none" :stroke="track" :stroke-width="stroke" />
      <circle :cx="size / 2" :cy="size / 2" :r="r" fill="none" :stroke="color" :stroke-width="stroke" stroke-linecap="round" :stroke-dasharray="dash" />
    </svg>
    <div class="ring-center"><b>{{ label ?? Math.round(value) + '%' }}</b><span>{{ sub }}</span></div>
  </div>
</template>
