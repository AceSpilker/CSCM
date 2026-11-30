<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import StepList from '@/components/StepList.vue'
import { toast, confirm, taskToast } from '@/components/ui/feedback'
import { M, TTYPE, TONE_VAR } from '@/components/ui/status'
import { depStepsOf, inferSteps, type StepRow } from '@/components/ui/taskSteps'
import { deploymentApi, taskApi } from '@/api/task'

const route = useRoute()
const router = useRouter()
const task = ref<any>(null)
const logs = ref<any[]>([])
const logsEl = ref<HTMLElement | null>(null)
const depSteps = ref<any[]>([])
let timer: number | null = null
let slowCount = 0

const FINAL = ['SUCCESS', 'FAILED', 'SKIPPED', 'CANCELLED']
const final = computed(() => !!task.value && FINAL.includes(task.value.taskStatus))

/** 步骤状态：部署 / 回滚任务取真实部署步骤记录；其余按日志推进量推断，终态按任务结果标注 */
const steps = computed<StepRow[]>(() => {
  const t = task.value
  if (!t) return []
  if (t.taskType === 'CERT_DEPLOY' && depSteps.value.length) return depStepsOf(depSteps.value)
  return inferSteps(t.taskType, t.taskStatus, t.progress, logs.value.filter((l) => l.level !== 'DEBUG').length)
})
const duration = computed(() => {
  const t = task.value
  if (!t) return '—'
  if (t.durationMs == null) return t.taskStatus === 'RUNNING' ? '进行中' : '—'
  const s = Math.round(t.durationMs / 1000)
  return s < 60 ? `${s} 秒` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`
})
const typeMeta = computed(() => TTYPE[task.value?.taskType] || ['hash', task.value?.taskType, 'blue'])
const typeGrad = computed(() => ({ green: 'linear-gradient(135deg,#12b76a,#4ade9a)', red: 'linear-gradient(135deg,#ef4444,#fb7f87)', violet: 'linear-gradient(135deg,#7b61ff,#b388ff)', orange: 'linear-gradient(135deg,#f97316,#fbbf24)', cyan: 'linear-gradient(135deg,#06b6d4,#67e8f9)', amber: 'linear-gradient(135deg,#f59e0b,#fcd34d)', pink: 'linear-gradient(135deg,#ec4899,#f9a8d4)', blue: 'linear-gradient(135deg,#3d63f5,#6f8bff)' }[typeMeta.value[2]] || 'linear-gradient(135deg,#3d63f5,#6f8bff)'))
void TONE_VAR

async function load(initial = false) {
  const after = initial ? -1 : logs.value.length ? logs.value[logs.value.length - 1].seq : -1
  const data: any = await taskApi.detail(Number(route.params.id), after)
  task.value = data
  if (data.logs?.length) {
    logs.value.push(...data.logs)
    requestAnimationFrame(() => logsEl.value?.scrollTo({ top: logsEl.value.scrollHeight }))
  }
  if (initial && data.taskType === 'CERT_DEPLOY' && data.deploymentId) {
    try { const d: any = await deploymentApi.detail(data.deploymentId); depSteps.value = d.steps || [] } catch { /* 部署记录缺失时按日志推断 */ }
  }
}
function schedule() {
  if (final.value) return
  // docs：RUNNING 每 2 秒轮询，60 秒后改 5 秒；终态停止
  const interval = slowCount >= 30 ? 5000 : 2000
  timer = window.setTimeout(async () => { await load(); slowCount++; schedule() }, interval)
}
async function retry() {
  const res: any = await taskApi.retry(task.value.id)
  taskToast('重试', res.taskNo || task.value.taskNo)
  logs.value = []; depSteps.value = []; slowCount = 0
  await load(true)
  schedule()
}
async function cancel() {
  const ok = await confirm({ title: '取消任务', danger: true, okText: '确认取消', icon: 'x', text: `取消任务「${task.value.taskNo}」？进行中的远端动作会尽力终止。` })
  if (!ok) return
  await taskApi.cancel(task.value.id)
  toast.info('任务已取消', task.value.taskNo)
  await load(true)
}
async function copyNo() {
  try { await navigator.clipboard.writeText(task.value.taskNo) } catch { /* 非安全上下文下不可用 */ }
  toast.success('已复制', task.value.taskNo)
}

onMounted(async () => { await load(true); schedule() })
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <PageShell v-if="task" :title="task.taskNo" back back-text="任务列表" @back="router.push('/ops/tasks')">
    <template #title>
      <span class="detail-ico sm" :style="{ background: typeGrad }"><CIcon :name="typeMeta[0]" /></span>
      <span class="mono" style="font-size: 19px">{{ task.taskNo }}</span>
      <Pill :map="M.TASK" :k="task.taskStatus" />
    </template>
    <template #desc>
      {{ task.taskName }} · {{ task.triggerType === 'manual' ? '手动' : task.triggerType === 'schedule' ? '定时' : '系统' }} · {{ task.triggeredByName || '系统' }} · <span class="mono">{{ task.createTime }}</span>
    </template>
    <template #actions>
      <button v-if="(task.taskStatus === 'FAILED' || task.taskStatus === 'CANCELLED') && $can('ops:task:retry')" class="btn btn-primary" type="button" @click="retry"><CIcon name="refresh" />重试任务</button>
      <button v-if="['PENDING', 'QUEUED'].includes(task.taskStatus) && $can('ops:task:cancel')" class="btn btn-danger" type="button" @click="cancel"><CIcon name="x" />取消任务</button>
      <button class="btn" type="button" @click="copyNo"><CIcon name="copy" />复制编号</button>
    </template>

    <div class="detail-grid">
      <div class="col hold">
        <CardShell title="执行步骤" icon="list-checks">
          <StepList :steps="steps" :numbered="false" />
          <div v-if="task.taskStatus === 'RUNNING'" class="mt">
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: var(--t3); margin-bottom: 6px"><span>整体进度</span><b style="color: var(--p-strong)">{{ task.progress }}%</b></div>
            <div class="bar" style="width: 100%; height: 8px"><i :style="{ width: task.progress + '%', background: 'var(--p-grad)' }" /></div>
          </div>
          <div v-if="task.resultSummary" class="notice success mt"><CIcon name="check-circle" /><div><b>执行完成</b><div>{{ task.resultSummary }}</div></div></div>
        </CardShell>
        <section class="card console-card">
          <div class="card-body">
            <div class="console-head"><span class="dots"><i style="background: #ff5f57" /><i style="background: #febc2e" /><i style="background: #28c840" /></span>celery@{{ task.queue }}-worker1 · {{ task.taskNo }}</div>
            <div ref="logsEl" class="console has-head">
              <div v-for="l in logs" :key="l.seq" class="ln has-ts">
                <span class="no">{{ l.seq }}</span>
                <span class="ts">{{ l.logTime }}</span>
                <span class="lv" :class="'lv-' + (l.level || 'INFO').toLowerCase()">{{ l.level }}</span>
                <span>{{ l.message }}</span>
              </div>
              <div v-if="!logs.length" class="dim">暂无日志输出</div>
            </div>
          </div>
        </section>
      </div>
      <div class="col">
        <CardShell title="任务信息" icon="hash">
          <div class="kv">
            <div class="kv-item"><span>任务类型</span><b>{{ typeMeta[1] }}</b></div>
            <div class="kv-item"><span>队列</span><b class="mono">cscm.{{ task.queue }}</b></div>
            <div class="kv-item"><span>触发方式</span><b>{{ task.triggerType === 'manual' ? '手动' : task.triggerType === 'schedule' ? '定时' : '系统' }} · {{ task.triggeredByName || '系统' }}</b></div>
            <div class="kv-item"><span>关联证书</span><b><a v-if="task.certificateId" class="link" @click="router.push(`/cert/certificates/${task.certificateId}`)">{{ task.certificateName || '证书 #' + task.certificateId }}</a><span v-else>—</span></b></div>
            <div class="kv-item"><span>关联服务器</span><b><a v-if="task.serverId" class="link" @click="router.push(`/resource/servers/${task.serverId}`)">{{ task.serverName || '服务器 #' + task.serverId }}</a><span v-else>—</span></b></div>
            <div class="kv-item"><span>关联域名</span><b class="mono">{{ task.domainName || '—' }}</b></div>
            <div class="kv-item"><span>创建时间</span><b class="mono">{{ task.createTime }}</b></div>
            <div class="kv-item"><span>开始时间</span><b class="mono">{{ task.startTime || '—' }}</b></div>
            <div class="kv-item"><span>结束时间</span><b class="mono">{{ task.endTime || '—' }}</b></div>
            <div class="kv-item"><span>执行耗时</span><b>{{ duration }}</b></div>
            <div class="kv-item"><span>重试次数</span><b>{{ task.retryCount }} / {{ task.maxRetry }}</b></div>
            <div class="kv-item"><span>任务编号</span><b class="mono">{{ task.taskNo }}</b></div>
          </div>
        </CardShell>
        <div v-if="task.errorMessage" class="notice danger"><CIcon name="alert-circle" /><div><b>错误信息</b><div><span v-if="task.errorCode" class="mono">{{ task.errorCode }}</span> · {{ task.errorMessage }}</div></div></div>
      </div>
    </div>
  </PageShell>
  <PageShell v-else title="任务详情" />
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
:deep(.page-title) { gap: 10px; }
:deep(.console .ln .lv) { font-weight: 700; }
</style>
