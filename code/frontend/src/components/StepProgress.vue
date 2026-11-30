<script setup lang="ts">
/**
 * 分步进度弹窗（prototype P.simulate）：执行远程检测时按步骤展示进度，完成后给出成功 / 失败提示。
 * 请求进行中步骤依次点亮（仅表达整体进度）；结束后以真实结果标注成功 / 失败位置。
 */
import { onBeforeUnmount, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  modelValue: boolean
  title: string
  sub?: string
  steps: string[]
  status: 'running' | 'done' | 'fail'
  failAt?: number
  doneText?: string
  failText?: string
  interval?: number
}>(), { interval: 480 })
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const cur = ref(0)
let timer: number | null = null
function stop() { if (timer) clearInterval(timer); timer = null }
watch(() => props.modelValue, (v) => {
  stop()
  if (v) {
    cur.value = 0
    timer = window.setInterval(() => { if (cur.value < props.steps.length - 1) cur.value++ }, props.interval)
  }
})
watch(() => props.status, (s) => { if (s !== 'running') stop() })
onBeforeUnmount(stop)

function rowCls(i: number) {
  if (props.status === 'running') return i < cur.value ? 'ok' : i === cur.value ? 'run' : 'wait'
  if (props.status === 'done') return 'ok'
  return i < (props.failAt ?? 0) ? 'ok' : i === (props.failAt ?? 0) ? 'fail' : 'wait'
}
const rowIcon = (i: number) => ({ ok: 'check-circle', fail: 'x-circle', run: 'refresh', wait: 'clock' }[rowCls(i)])
const metaOf = (i: number) => (rowCls(i) === 'run' ? '执行中…' : rowCls(i) === 'fail' ? '失败' : rowCls(i) === 'wait' ? '' : '完成')
</script>

<template>
  <Modal :model-value="modelValue" :title="title" :sub="sub" width="w-sm" :close-on-click-overlay="false" @update:model-value="emit('update:modelValue', $event)">
    <div class="chk">
      <div v-for="(s, i) in steps" :key="i" class="chk-row" :class="rowCls(i)">
        <CIcon :name="rowIcon(i)" :class="{ spin: rowCls(i) === 'run' }" />
        <b>{{ s }}</b>
        <span class="meta">{{ metaOf(i) }}</span>
      </div>
    </div>
    <div v-if="status === 'done'" class="mt notice success"><CIcon name="check-circle" /><div><b>执行完成</b><div>{{ doneText || '' }}</div></div></div>
    <div v-if="status === 'fail'" class="mt notice danger"><CIcon name="alert-circle" /><div><b>执行失败</b><div>{{ failText || '' }}</div></div></div>
    <template #foot>
      <button v-if="status === 'running'" class="btn" type="button" @click="emit('update:modelValue', false)">关闭</button>
      <button v-else class="btn btn-primary" type="button" @click="emit('update:modelValue', false)">知道了</button>
    </template>
  </Modal>
</template>
