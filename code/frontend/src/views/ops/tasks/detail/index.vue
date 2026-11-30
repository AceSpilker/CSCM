<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { fmtTime } from '@/api/request'
import { taskApi, taskStatusPill, taskStatusText, taskTypeName } from '@/api/task'

const route = useRoute()
const router = useRouter()
const task = ref<any>(null)
const logs = ref<any[]>([])
const logsEl = ref<HTMLElement | null>(null)
let timer: number | null = null
let slowCount = 0

const final = computed(() => task.value && ['SUCCESS', 'FAILED', 'SKIPPED', 'CANCELLED'].includes(task.value.taskStatus))

const LEVEL_CLASS: Record<string, string> = {
  INFO: 'ln-info', SUCCESS: 'ln-success', WARN: 'ln-warn', ERROR: 'ln-error', STEP: 'ln-step', DEBUG: 'ln-debug',
}

async function load(initial = false) {
  const after = logs.value.length ? logs.value[logs.value.length - 1].seq : -1
  const data: any = await taskApi.detail(Number(route.params.id), after)
  task.value = data
  if (data.logs?.length) {
    logs.value.push(...data.logs)
    requestAnimationFrame(() => logsEl.value?.scrollTo({ top: logsEl.value.scrollHeight }))
  }
}

function schedule() {
  if (final.value) return
  // docs：RUNNING 每 2 秒轮询，60 秒后改 5 秒；终态停止
  const interval = slowCount >= 30 ? 5000 : 2000
  timer = window.setTimeout(async () => {
    await load()
    slowCount++
    schedule()
  }, interval)
}

onMounted(async () => {
  await load()
  schedule()
})
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <PageShell :title="task?.taskNo || '任务详情'"
             :desc="task ? `${task.taskName} · ${task.triggerType === 'manual' ? '手动' : '定时'} · ${task.triggeredByName || '系统'} · ${fmtTime(task.createTime)}` : ''"
             back @back="router.push('/ops/tasks')">
    <template #actions>
      <span v-if="task" class="pill" :class="taskStatusPill[task.taskStatus]">
        <span class="dot" :class="{ pulse: !final }" />{{ taskStatusText[task.taskStatus] }} {{ task.progress ? `· ${task.progress}%` : '' }}
      </span>
      <el-button v-if="task && task.taskStatus === 'FAILED' && task.retryCount < task.maxRetry"
                 size="small" type="primary" plain @click="taskApi.retry(task.id).then(() => load())">重试</el-button>
    </template>
    <div class="pg-body detail-grid" v-if="task">
      <div class="col hold">
        <CardShell title="任务信息" icon="List">
          <div class="info-grid">
            <div class="kv-item"><span>类型</span><b>{{ taskTypeName[task.taskType] || task.taskType }}</b></div>
            <div class="kv-item"><span>队列</span><b class="mono">{{ task.queue }}</b></div>
            <div class="kv-item"><span>开始 / 结束</span><b class="mono">{{ task.startTime || '—' }} ~ {{ task.endTime || '—' }}</b></div>
            <div class="kv-item"><span>耗时</span><b>{{ task.durationMs != null ? Math.round(task.durationMs / 1000) + ' 秒' : '—' }}</b></div>
            <div class="kv-item"><span>重试</span><b>{{ task.retryCount }} / {{ task.maxRetry }}</b></div>
            <div class="kv-item"><span>当前步骤</span><b class="mono">{{ task.currentStep || '—' }}</b></div>
          </div>
          <div v-if="task.resultSummary" class="notice-tip ok" style="margin-top: 12px">
            <span class="dot dot-green" style="margin-top: 5px" /><div>{{ task.resultSummary }}</div>
          </div>
          <div v-if="task.errorMessage" class="notice-tip err" style="margin-top: 12px">
            <span class="dot dot-red" style="margin-top: 5px" />
            <div><b>{{ task.errorCode || '错误' }}</b><br />{{ task.errorMessage }}</div>
          </div>
        </CardShell>
        <CardShell title="执行日志" icon="Tickets" sub="敏感信息已自动脱敏" flush>
          <div ref="logsEl" class="console" style="max-height: 380px">
            <div v-for="l in logs" :key="l.seq" class="ln has-ts">
              <span class="ln-no">{{ l.seq }}</span>
              <span class="ts">{{ l.logTime }}</span>
              <span class="lv" :class="LEVEL_CLASS[l.level] || 'ln-info'">{{ l.level }}</span>
              <span class="msg">{{ l.message }}</span>
            </div>
            <div v-if="!logs.length" style="padding: 16px; color: #8d97b8">暂无日志输出</div>
          </div>
        </CardShell>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.detail-grid { grid-template-columns: minmax(0, 1fr); }
.info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 20px; }
.kv-item {
  display: flex; justify-content: space-between; gap: 12px; padding: 7px 2px;
  border-bottom: 1px dashed var(--border); font-size: 13px;
}
.kv-item span { color: var(--t3); }
.kv-item b { font-weight: 550; }
.notice-tip { display: flex; gap: 9px; padding: 11px 13px; border-radius: 10px; font-size: 12.5px; line-height: 1.6; }
.notice-tip.ok { background: var(--green-weak); color: var(--green-text); }
.notice-tip.err { background: var(--red-weak); color: var(--red-text); }
.mono, :deep(.mono) { font-family: var(--mono); }
:deep(.ln) { line-height: 1.75; }
:deep(.ln .lv) { font-weight: 700; }
:deep(.ln-success .lv), :deep(.ln-success) { color: #4ade80; }
:deep(.ln-error .lv), :deep(.ln-error) { color: #f87171; }
:deep(.ln-warn .lv), :deep(.ln-warn) { color: #fbbf24; }
:deep(.ln-step .lv), :deep(.ln-step) { color: #93c5fd; }
</style>
