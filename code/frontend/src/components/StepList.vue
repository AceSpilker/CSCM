<script setup lang="ts">
import { STEP_ICON, type StepRow } from '@/components/ui/taskSteps'

defineProps<{ steps: StepRow[]; numbered?: boolean }>()
</script>

<template>
  <div class="chk">
    <div v-for="(s, i) in steps" :key="i" class="chk-row" :class="s.status">
      <CIcon :name="STEP_ICON[s.status]" :class="{ spin: s.status === 'run' }" />
      <b>{{ numbered === false ? s.label : `${String(i + 1).padStart(2, '0')} · ${s.label}` }}</b>
      <span class="meta" :style="s.status === 'fail' ? 'color: var(--red-text)' : ''">{{ s.meta }}</span>
      <div v-if="s.output" class="mono" style="grid-column: 2 / -1; font-size: 12px; color: var(--t2); white-space: pre-wrap; word-break: break-all">{{ s.output.slice(0, 400) }}</div>
    </div>
  </div>
</template>
