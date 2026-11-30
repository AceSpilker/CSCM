<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Drawer from '@/components/ui/Drawer.vue'
import StepList from '@/components/StepList.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { M, TTYPE, ttypeName } from '@/components/ui/status'
import { depStepsOf, inferSteps, type StepRow } from '@/components/ui/taskSteps'
import { deploymentApi, taskApi } from '@/api/task'
import { logsApi } from '@/api/logs'

const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.search))
function clearFilter() {
  query.search = ''
  query.page = 1
  load()
}
const total = ref(0)
const query = reactive({ page: 1, page_size: 20, search: '' })
const drawer = reactive({ visible: false, loading: false, task: null as any, logs: [] as any[], steps: [] as StepRow[] })

async function load() {
  loading.value = true
  try {
    const data: any = await logsApi.tasks(query)
    list.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}
let timer: number | null = null
watch(() => query.search, () => {
  if (timer) clearTimeout(timer)
  timer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

/** 查看日志：任务信息 + 推断步骤 + 结构化日志（同原型 P.openTask 抽屉） */
async function openLogs(row: any) {
  drawer.visible = true
  drawer.loading = true
  drawer.task = null
  drawer.logs = []
  try {
    const [t, logs]: any[] = await Promise.all([taskApi.detail(row.taskId, -1), logsApi.taskLogs(row.taskId)])
    drawer.task = t
    drawer.logs = logs || t.logs || []
    let steps: StepRow[] = []
    if (t.taskType === 'CERT_DEPLOY' && t.deploymentId) {
      try { steps = depStepsOf(((await deploymentApi.detail(t.deploymentId)) as any).steps) } catch { /* 部署记录缺失时按日志推断 */ }
    }
    drawer.steps = steps.length ? steps : inferSteps(t.taskType, t.taskStatus, t.progress, drawer.logs.filter((l: any) => l.level !== 'DEBUG').length)
  } finally {
    drawer.loading = false
  }
}

const TRIGGER = (t: any) => ({ manual: '手动', scheduled: '定时', hook: 'Hook', system: '系统', retry: '重试', compensate: '补偿' } as Record<string, string>)[t?.triggerType] || '系统'
const duration = computed(() => {
  const t = drawer.task
  if (!t) return '—'
  if (t.durationMs == null) return t.taskStatus === 'RUNNING' ? '进行中' : '—'
  const s = Math.round(t.durationMs / 1000)
  return s < 60 ? `${s} 秒` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`
})

async function clean() {
  const ok = await confirm({ title: '清理过期日志', text: '删除 90 天前的任务日志（任务记录本身保留）。', okText: '开始清理', icon: 'trash' })
  if (!ok) return
  const r: any = await logsApi.cleanTaskLogs(90)
  toast.success('清理完成', `已删除 ${r.deleted} 条过期日志`)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="任务执行日志" desc="每个任务的步骤输出与结构化日志；敏感信息（私钥、Token）已自动脱敏">
    <template #actions>
      <button v-if="$can('log:task:clean')" class="btn" type="button" @click="clean"><CIcon name="trash" />清理 90 天前日志</button>
    </template>
    <section class="card list-card">
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索任务编号、名称、日志内容" @keyup.esc="((query.search = ''), load())" />
        </div>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr><th>任务</th><th>类型</th><th>日志行数</th><th>最后一条</th><th>状态</th><th class="r"></th></tr>
            </thead>
            <tbody>
              <tr v-for="t in list" :key="t.taskId" class="clickable" :class="{ 'hl-red': t.taskStatus === 'FAILED' }" @click="openLogs(t)">
                <td><b class="mono" style="font-size: 12.5px">{{ t.taskNo }}</b><div class="sub ellipsis" style="max-width: 260px">{{ t.taskName }}</div></td>
                <td><span class="tag tag-mono">{{ ttypeName(t.taskType) }}</span></td>
                <td><span class="num">{{ t.logLines }}</span> 行</td>
                <td><span class="mono ellipsis" style="font-size: 12px; max-width: 360px; display: inline-block; vertical-align: bottom">{{ t.lastMessage || '—' }}</span><div class="sub mono">{{ t.lastTime || '' }}</div></td>
                <td><Pill :map="M.TASK" :k="t.taskStatus" /></td>
                <td class="r" @click.stop><div class="actions">
                  <button class="btn btn-soft btn-xs" type="button" @click="openLogs(t)"><CIcon name="terminal" />查看日志</button>
                  <button class="btn btn-ghost btn-xs" type="button" title="任务详情" @click="router.push(`/ops/tasks/${t.taskId}`)"><CIcon name="arrow-right" /></button>
                </div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="terminal"
          title="暂无任务日志"
          desc=""
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Drawer v-model="drawer.visible" width="w-lg">
      <template #title>
        <span v-if="drawer.task" class="mono">{{ drawer.task.taskNo }}</span>
        <Pill v-if="drawer.task" :map="M.TASK" :k="drawer.task.taskStatus" />
      </template>
      <template #sub>{{ drawer.task ? `${drawer.task.taskName} · ${TRIGGER(drawer.task)} · ${drawer.task.triggeredByName || '系统'}` : '加载中…' }}</template>
      <div v-if="drawer.task">
        <StepList :steps="drawer.steps" :numbered="false" />
        <div class="mt">
          <div class="console-head"><span class="dots"><i style="background: #ff5f57" /><i style="background: #febc2e" /><i style="background: #28c840" /></span>celery@{{ drawer.task.queue || 'io' }}-worker1 · {{ drawer.task.taskNo }}</div>
          <div class="console has-head" style="max-height: 320px">
            <div v-for="l in drawer.logs" :key="l.seq" class="ln has-ts"><span class="no">{{ l.seq }}</span><span class="ts">{{ l.logTime }}</span><span class="lv" :class="'lv-' + (l.level || 'INFO').toLowerCase()">{{ l.level }}</span><span>{{ l.message }}</span></div>
            <div v-if="!drawer.logs.length" class="dim">暂无日志输出</div>
          </div>
        </div>
        <div class="mt notice danger" v-if="drawer.task.errorMessage"><CIcon name="alert-circle" /><div><b>错误信息</b><div>{{ drawer.task.errorMessage }}</div></div></div>
        <div class="mt">
          <div class="setting-title" style="font-size: 13px; margin-bottom: 10px"><CIcon name="hash" />任务信息</div>
          <div class="kv">
            <div class="kv-item"><span>关联证书</span><b><a v-if="drawer.task.certificateId" class="link" @click="router.push(`/cert/certificates/${drawer.task.certificateId}`)">{{ drawer.task.certificateName || '证书 #' + drawer.task.certificateId }}</a><template v-else>—</template></b></div>
            <div class="kv-item"><span>关联服务器</span><b><a v-if="drawer.task.serverId" class="link" @click="router.push(`/resource/servers/${drawer.task.serverId}`)">{{ drawer.task.serverName || '服务器 #' + drawer.task.serverId }}</a><template v-else>—</template></b></div>
            <div class="kv-item"><span>关联域名</span><b class="mono">{{ drawer.task.domainName || '—' }}</b></div>
            <div class="kv-item"><span>任务类型</span><b>{{ TTYPE[drawer.task.taskType]?.[1] || drawer.task.taskType }}</b></div>
            <div class="kv-item"><span>队列</span><b class="mono">cscm.{{ drawer.task.queue || 'io' }}</b></div>
            <div class="kv-item"><span>触发方式</span><b>{{ TRIGGER(drawer.task) }} · {{ drawer.task.triggeredByName || '系统' }}</b></div>
            <div class="kv-item"><span>创建时间</span><b class="mono">{{ drawer.task.createTime }}</b></div>
            <div class="kv-item"><span>开始 / 结束</span><b class="mono">{{ drawer.task.startTime || '—' }}<br />{{ drawer.task.endTime || '—' }}</b></div>
            <div class="kv-item"><span>执行耗时</span><b>{{ duration }}</b></div>
            <div class="kv-item"><span>重试次数</span><b>{{ drawer.task.retryCount }} / {{ drawer.task.maxRetry }}</b></div>
          </div>
        </div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="drawer.visible = false">关闭</button>
        <button class="btn btn-primary" type="button" @click="((drawer.visible = false), router.push(`/ops/tasks/${drawer.task.id}`))"><CIcon name="arrow-right" />任务详情</button>
      </template>
    </Drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
