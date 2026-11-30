<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import StepList from '@/components/StepList.vue'
import ListState from '@/components/ListState.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { M, TTYPE, TONE_VAR } from '@/components/ui/status'
import { depStepsOf, inferSteps, type StepRow } from '@/components/ui/taskSteps'
import { deploymentApi, taskApi } from '@/api/task'
import { FINAL_STATUS, useTaskPolling } from '@/composables/useTaskPolling'

const route = useRoute()
const router = useRouter()
const logs = ref<any[]>([])
const logsEl = ref<HTMLElement | null>(null)
const depSteps = ref<any[]>([])

/** 统一任务轮询（docs/frontend.html）：2s → 60s 后 5s；连续 5 次失败间隔加倍（上限 30s）并置 livePaused；终态停止 */
const { task, paused: livePaused, error: loadError, start: startPoll, stop: stopPoll, refresh: refreshTask } = useTaskPolling({
  onUpdate: (t, newLogs, initial) => {
    if (initial) { logs.value = []; depSteps.value = [] }
    if (newLogs.length) {
      const el = logsEl.value
      // 用户已向上翻看旧日志时不强制吸底
      const stick = initial || !el || !logs.value.length || el.scrollHeight - el.scrollTop - el.clientHeight < 40
      logs.value.push(...newLogs)
      if (stick) requestAnimationFrame(() => logsEl.value?.scrollTo({ top: logsEl.value.scrollHeight }))
    }
    if (initial && t.taskType === 'CERT_DEPLOY') {
      if (t.steps?.length) depSteps.value = t.steps
      else if (t.deploymentId) deploymentApi.detail(t.deploymentId).then((d: any) => { depSteps.value = d.steps || [] }).catch(() => { /* 部署记录缺失时按日志推断 */ })
    }
  },
})
const final = computed(() => !!task.value && FINAL_STATUS.includes(task.value.taskStatus))
const TRIGGER: Record<string, string> = { manual: '手动', scheduled: '定时', hook: 'Hook', system: '系统', retry: '重试', compensate: '补偿' }
const triggerText = computed(() => TRIGGER[task.value?.triggerType] || '系统')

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

function enter() {
  stopPoll()
  logs.value = []
  depSteps.value = []
  startPoll(Number(route.params.id))
}
async function retry() {
  const ok = await confirm({ title: '重试任务', okText: '创建重试任务', icon: 'refresh', text: `将以任务「${task.value.taskNo}」的参数新建一条任务，原任务记录保留不变。` })
  if (!ok) return
  const res: any = await taskApi.retry(task.value.id)
  toast.success('已创建重试任务', res.taskNo || res.task_no || '')
  router.replace(`/ops/tasks/${res.id || res.task_id}`)
}
async function cancel() {
  const ok = await confirm({ title: '取消任务', danger: true, okText: '确认取消', icon: 'x', text: `取消任务「${task.value.taskNo}」？尚未开始执行的任务将被撤销，不会在目标服务器上执行任何动作。` })
  if (!ok) return
  await taskApi.cancel(task.value.id)
  toast.info('任务已取消', task.value.taskNo)
  refreshTask()
}
async function copyNo() {
  try { await navigator.clipboard.writeText(task.value.taskNo) } catch { /* 非安全上下文下不可用 */ }
  toast.success('已复制', task.value.taskNo)
}

onMounted(enter)
// 同一路由组件内切换任务（重试链路跳转、⌘K 搜索跳转）时重新加载；离开页面时由 composable 自动停止轮询
watch(() => route.params.id, (nv, ov) => { if (nv && nv !== ov) enter() })
</script>

<template>
  <PageShell v-if="task" :title="task.taskNo" back back-text="任务列表" @back="router.push('/ops/tasks')">
    <template #title>
      <span class="detail-ico sm" :style="{ background: typeGrad }"><CIcon :name="typeMeta[0]" /></span>
      <span class="mono" style="font-size: 19px">{{ task.taskNo }}</span>
      <Pill :map="M.TASK" :k="task.taskStatus" />
    </template>
    <template #desc>
      {{ task.taskName }} · {{ triggerText }} · {{ task.triggeredByName || '系统' }} · <span class="mono">{{ task.createTime }}</span>
    </template>
    <template #actions>
      <button v-if="task.canRetry && $can('ops:task:retry')" class="btn btn-primary" type="button" @click="retry"><CIcon name="refresh" />重试任务</button>
      <button v-if="task.canCancel && $can('ops:task:cancel')" class="btn btn-danger" type="button" @click="cancel"><CIcon name="x" />取消任务</button>
      <button class="btn" type="button" @click="copyNo"><CIcon name="copy" />复制编号</button>
    </template>

    <div v-if="livePaused" class="notice warn mb" data-testid="live-paused">
      <CIcon name="pause" /><div><b>实时更新已暂停</b><div>与服务的连接不稳定，页面正在以更低频率自动重试；恢复后会补齐期间产生的日志。</div></div>
    </div>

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
            <div class="kv-item"><span>触发方式</span><b>{{ triggerText }} · {{ task.triggeredByName || '系统' }}</b></div>
            <div v-if="task.retryOfTaskNo || task.retriedTaskNo" class="kv-item"><span>重试链路</span><b>
              <a v-if="task.retryOfTaskNo" class="link" @click="router.push(`/ops/tasks/${task.retryOfId}`)">← {{ task.retryOfTaskNo }}</a>
              <span v-if="task.retryOfTaskNo && task.retriedTaskNo"> · </span>
              <a v-if="task.retriedTaskNo" class="link" @click="router.push(`/ops/tasks/${task.retriedTaskId}`)">{{ task.retriedTaskNo }} →</a>
            </b></div>
            <div class="kv-item"><span>关联证书</span><b><a v-if="task.certificateId" class="link" @click="router.push(`/cert/certificates/${task.certificateId}`)">{{ task.certificateName || '证书 #' + task.certificateId }}</a><span v-else>—</span></b></div>
            <div class="kv-item"><span>关联服务器</span><b><a v-if="task.serverId" class="link" @click="router.push(`/resource/servers/${task.serverId}`)">{{ task.serverName || '服务器 #' + task.serverId }}</a><span v-else>—</span></b></div>
            <div class="kv-item"><span>关联域名</span><b class="mono">{{ task.domainName || '—' }}</b></div>
            <div class="kv-item"><span>创建时间</span><b class="mono">{{ task.createTime }}</b></div>
            <div class="kv-item"><span>开始时间</span><b class="mono">{{ task.startTime || '—' }}</b></div>
            <div class="kv-item"><span>结束时间</span><b class="mono">{{ task.endTime || '—' }}</b></div>
            <div class="kv-item"><span>执行耗时</span><b>{{ duration }}</b></div>
            <div class="kv-item"><span>自动重试</span><b>{{ task.retryCount }} / {{ task.maxRetry }}<template v-if="task.taskStatus === 'RETRYING' && task.nextRetryAt"> · {{ task.nextRetryAt }} 后重试</template></b></div>
            <div class="kv-item"><span>任务编号</span><b class="mono">{{ task.taskNo }}</b></div>
          </div>
        </CardShell>
        <div v-if="task.errorMessage" class="notice danger"><CIcon name="alert-circle" /><div><b>错误信息</b><div><span v-if="task.errorCode" class="mono">{{ task.errorCode }}</span> · {{ task.errorMessage }}</div></div></div>
      </div>
    </div>
  </PageShell>
  <PageShell v-else :title="loadError ? '任务加载失败' : '任务详情'" back back-text="任务列表" @back="router.push('/ops/tasks')">
    <template v-if="loadError" #actions><button class="btn btn-primary" type="button" @click="enter"><CIcon name="refresh" />重新加载</button></template>
    <ListState :loading="!loadError" icon="terminal" title="任务加载失败" desc="任务可能已被清理，或服务暂时不可用；可返回列表或重新加载。" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
:deep(.page-title) { gap: 10px; }
:deep(.console .ln .lv) { font-weight: 700; }
</style>
