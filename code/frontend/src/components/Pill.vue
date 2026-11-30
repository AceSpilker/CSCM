<script setup lang="ts">
/** 状态胶囊（prototype P.pill）：按状态映射取色与文案，未命中回落为灰色 + 原文。 */
import type { StatusMap } from './ui/status'
defineProps<{ map: StatusMap | Record<string, readonly [string, string]>; k: string; text?: string }>()
</script>

<template>
  <span class="pill" :class="'pill-' + (map[k]?.[0] || 'gray')"><span class="dot" />{{ text ?? map[k]?.[1] ?? k }}<slot /></span>
</template>
