<script setup lang="ts">
import * as echarts from 'echarts'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

/** ECharts 容器（docs/frontend.html 组件映射：尺寸由容器决定，ResizeObserver 自适应）。 */
const props = defineProps<{ option: Record<string, unknown> }>()
const el = ref<HTMLElement | null>(null)
let chart: echarts.ECharts | null = null
let ro: ResizeObserver | null = null

function render() {
  if (chart) chart.setOption(props.option, true)
}

onMounted(() => {
  chart = echarts.init(el.value!)
  render()
  ro = new ResizeObserver(() => chart?.resize())
  ro.observe(el.value!)
})
watch(() => props.option, render, { deep: true })
onBeforeUnmount(() => (ro?.disconnect(), chart?.dispose()))
</script>

<template>
  <div ref="el" style="width: 100%; height: 100%; min-height: 0" />
</template>
