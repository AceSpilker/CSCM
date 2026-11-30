<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, toastLink, confirm } from '@/components/ui/feedback'
import { M, TTYPE } from '@/components/ui/status'
import { taskApi } from '@/api/task'

const route = useRoute()
const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.task_type || query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  query.task_type = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, ACTIVE: 0, SUCCESS: 0, FAILED: 0, DONE: 0 })
/** 预置筛选（docs：/ops/tasks?status=FAILED 为「失败任务」菜单项） */
const presetTab = () => (route.name === 'OpsFailedTask' || route.query.status === 'FAILED' ? 'FAILED' : ['ACTIVE', 'SUCCESS', 'DONE'].includes(String(route.query.status)) ? String(route.query.status) : 'ALL')
const tab = ref(presetTab())
const query = reactive({ page: 1, page_size: 20, search: '', task_type: '' })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'ACTIVE', label: '等待 / 执行中' }, { key: 'SUCCESS', label: '成功' },
  { key: 'FAILED', label: '失败', cntClass: 'danger' }, { key: 'DONE', label: '取消 / 跳过' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

async function load() {
  loading.value = true
  try {
    const data: any = await taskApi.list({ ...query, tab: tab.value })
    list.value = data.list
    total.value = data.total
    Object.assign(counts, data.counts || {})
  } finally {
    loading.value = false
  }
}
let searchTimer: number | null = null
watch(() => query.search, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => ((query.page = 1), load()), 180)
})
watch(() => query.task_type, () => ((query.page = 1), load()))
// 同一组件被「任务管理 / 失败任务」两个菜单复用：路由切换时切换预置标签
watch(() => route.fullPath, () => { const t = presetTab(); if (t !== tab.value) { tab.value = t; query.page = 1; load() } })

const duration = (t: any) => (t.durationMs != null ? (t.durationMs < 1000 ? `${t.durationMs} ms` : `${Math.round(t.durationMs / 1000)} 秒`) : '—')
const FINAL = ['SUCCESS', 'FAILED', 'SKIPPED', 'CANCELLED']

const TRIGGER: Record<string, string> = { manual: '手动', scheduled: '定时', hook: 'Hook', system: '系统', retry: '重试', compensate: '补偿' }

/** 人工重试（docs/workflows 任务状态机）：为失败 / 已取消任务各新建一条任务，原任务记录保留 */
async function retry(row: any) {
  const res: any = await taskApi.retry(row.id)
  toastLink('info', '重试任务已创建', `${res.taskNo || ''} · 参数继承自 ${row.taskNo}，已进入后台队列`, '查看任务', () => router.push(`/ops/tasks/${res.id || res.task_id}`))
  await load()
}
async function retryAll() {
  const n = counts.FAILED ?? 0
  const ok = await confirm({ title: '重试全部失败任务', okText: '全部重试', icon: 'refresh',
    html: `将为全部 <b>${n}</b> 个失败任务各新建一条重试任务（原任务记录保留，重试计数从 0 起）。<br>已存在同类进行中任务的对象会被跳过，不会并发执行。` })
  if (!ok) return
  const r: any = await taskApi.retryAll()
  toast.success(`已创建 ${r.count} 条重试任务`, r.count ? '可在任务管理中查看进度' : '没有可重试的失败任务')
  await load()
}
async function cancel(row: any) {
  const ok = await confirm({ title: '取消任务', danger: true, okText: '确认取消', icon: 'x', text: `取消任务「${row.taskNo}」？尚未开始执行的任务将被撤销，不会在目标服务器上执行任何动作。` })
  if (!ok) return
  await taskApi.cancel(row.id)
  toast.info('任务已取消', row.taskNo)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="任务管理" desc="证书申请、续期、部署与检测均为异步任务；同任务编号可追溯完整执行步骤与日志">
    <template #actions>
      <button v-if="$can('ops:task:retry') && (counts.FAILED ?? 0) > 0" class="btn" type="button" @click="retryAll"><CIcon name="refresh" />重试全部失败任务</button>
      <button class="btn btn-primary" type="button" @click="load(); toast.info('已刷新')"><CIcon name="check" />刷新</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索任务编号、名称" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.task_type" class="fselect" style="width: auto; min-width: 140px">
          <option value="">全部类型</option>
          <option v-for="(v, k) in TTYPE" :key="k" :value="k">{{ v[1] }}</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>任务编号</th><th>类型</th><th>任务名称</th><th>状态</th><th>开始 / 结束</th><th>重试</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in list" :key="t.id" class="clickable" :class="{ 'hl-red': t.taskStatus === 'FAILED' }" @click="router.push(`/ops/tasks/${t.id}`)">
                <td>
                  <b class="mono" style="font-size: 12.5px">{{ t.taskNo }}</b>
                  <div class="sub">{{ TRIGGER[t.triggerType as string] || '系统' }}<template v-if="t.triggeredByName"> · {{ t.triggeredByName }}</template><template v-if="t.retryOfId"> · <span class="link" @click.stop="router.push(`/ops/tasks/${t.retryOfId}`)">重试自 #{{ t.retryOfId }}</span></template></div>
                </td>
                <td>
                  <div class="ncell">
                    <span class="ticon" :class="'bg-' + (TTYPE[t.taskType]?.[2] || 'gray')"><CIcon :name="TTYPE[t.taskType]?.[0] || 'hash'" /></span>
                    <span style="font-size: 12.5px">{{ TTYPE[t.taskType]?.[1] || t.taskType }}</span>
                  </div>
                </td>
                <td><span style="font-weight: 500">{{ t.taskName }}</span></td>
                <td>
                  <Pill :map="M.TASK" :k="t.taskStatus" />
                  <div v-if="t.taskStatus === 'RUNNING'" class="bar" style="width: 84px; margin-top: 6px"><i :style="{ width: t.progress + '%', background: 'var(--p-grad)' }" /></div>
                </td>
                <td>
                  <span class="mono" style="font-size: 12px">{{ t.startTime ? t.startTime.slice(5, 16) : '—' }}</span>
                  <div class="sub mono">{{ t.endTime ? t.endTime.slice(5, 16) : '—' }} · {{ duration(t) }}</div>
                </td>
                <td><span class="num" style="font-weight: 600">{{ t.retryCount }} <span class="muted" style="font-weight: 400">/ {{ t.maxRetry }}</span></span></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button class="btn btn-soft btn-xs" type="button" @click="router.push(`/ops/tasks/${t.id}`)"><CIcon name="eye" />详情</button>
                    <button v-if="t.canRetry && $can('ops:task:retry')" class="btn btn-ghost btn-xs" type="button" @click="retry(t)"><CIcon name="refresh" />重试</button>
                    <button v-if="t.canCancel && $can('ops:task:cancel')" class="btn btn-ghost btn-xs link-danger" type="button" @click="cancel(t)"><CIcon name="x" />取消</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="list-checks"
          title="暂无任务"
          desc="申请 / 续期 / 部署 / 检测任务会在这里留痕"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
.link-danger { color: var(--red-text); }
</style>
