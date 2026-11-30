<script setup lang="ts">
/** 分页器（prototype P.pager）：共 N 条 · 每页 size 条 + 页码（>7 页时仅显示首尾与当前±1）。 */
import { computed } from 'vue'

const props = withDefaults(defineProps<{ total: number; page: number; pageSize?: number }>(), { pageSize: 10 })
const emit = defineEmits<{ (e: 'update:page', v: number): void }>()

const pages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))
const nums = computed(() => {
  const out: number[] = []
  for (let i = 1; i <= pages.value; i++) {
    if (pages.value <= 7 || i === 1 || i === pages.value || Math.abs(i - props.page) <= 1) out.push(i)
  }
  return out
})
function go(n: number) {
  if (n < 1 || n > pages.value || n === props.page) return
  emit('update:page', n)
}
</script>

<template>
  <div class="pager">
    <span>共 {{ total }} 条 · 每页 {{ pageSize }} 条</span>
    <span class="spacer" />
    <button class="pg" :class="{ dis: page <= 1 }" type="button" aria-label="上一页" @click="go(page - 1)"><CIcon name="chevron-left" /></button>
    <button v-for="n in nums" :key="n" class="pg" :class="{ active: n === page }" type="button" @click="go(n)">{{ n }}</button>
    <button class="pg" :class="{ dis: page >= pages }" type="button" aria-label="下一页" @click="go(page + 1)"><CIcon name="chevron-right" /></button>
  </div>
</template>
