<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { opsApi } from '@/api/ops'

const list = ref<any[]>([])
const tab = ref('ALL')
const query = reactive({ search: '' })

const tabItems = computed<TabItem[]>(() => [
  { key: 'ALL', label: '全部', count: list.value.length }, { key: 'ON', label: '已启用', count: list.value.filter((r) => r.enabled).length },
  { key: 'OFF', label: '已暂停', count: list.value.filter((r) => !r.enabled).length },
])

async function load() {
  const data: any = await opsApi.schedules()
  list.value = data.list ?? data
}
const visible = computed(() => {
  let rows = list.value
  if (tab.value === 'ON') rows = rows.filter((r) => r.enabled)
  if (tab.value === 'OFF') rows = rows.filter((r) => !r.enabled)
  const q = query.search.trim().toLowerCase()
  if (q) rows = rows.filter((r) => (r.name + r.task + r.cron + r.description).toLowerCase().includes(q))
  return rows
})

// 下次执行时间：按 Cron 五段逐分钟扫描（分 时 日 月 周；支持 * 、步长 n、列表与区间）
function fieldMatch(expr: string, v: number, min: number, max: number): boolean {
  for (const part of expr.split(',')) {
    const [aRaw, bRaw, sRaw] = part.split(/[-/]/)
    const lo = aRaw === '*' || aRaw === undefined ? min : Number(aRaw)
    const hi = bRaw === undefined || bRaw === '*' ? (aRaw === '*' ? max : lo) : Number(bRaw)
    const st = sRaw === undefined ? 1 : Number(sRaw)
    if (v >= lo && v <= hi && (v - lo) % st === 0) return true
  }
  return false
}
function nextRun(row: any): string | null {
  if (!row.enabled) return null
  const f = row.cronFields || {}
  const d = new Date()
  d.setSeconds(0, 0)
  d.setMinutes(d.getMinutes() + 1)
  for (let i = 0; i < 60 * 24 * 8; i++) {
    const dow = d.getDay()
    if (fieldMatch(f.day_of_month || '*', d.getDate(), 1, 31) && fieldMatch(f.month_of_year || '*', d.getMonth() + 1, 1, 12)
      && fieldMatch(f.day_of_week || '*', dow === 0 ? 0 : dow, 0, 7) && fieldMatch(f.hour || '*', d.getHours(), 0, 23)
      && fieldMatch(f.minute || '*', d.getMinutes(), 0, 59)) {
      const sameDay = d.toDateString() === new Date().toDateString()
      const pad = (n: number) => String(n).padStart(2, '0')
      return sameDay ? `今天 ${pad(d.getHours())}:${pad(d.getMinutes())}` : `${d.getMonth() + 1}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
    }
    d.setMinutes(d.getMinutes() + 1)
  }
  return null
}

async function toggle(row: any) {
  await opsApi.toggleSchedule(row.id)
  toast.success(row.enabled ? `已停用「${row.name}」` : `已启用「${row.name}」`)
  await load()
}
async function run(row: any) {
  const res: any = await opsApi.runSchedule(row.id)
  toast.info('已投递执行', `${row.name} · 队列 ${res.queue} · Celery ID ${String(res.celeryId).slice(0, 12)}…`)
}
async function remove(row: any) {
  const ok = await confirm({ title: '删除定时任务', danger: true, okText: '确认删除', icon: 'trash', text: `删除自定义计划「${row.name}」？` })
  if (!ok) return
  await opsApi.removeSchedule(row.id)
  toast.success('已删除', row.name)
  await load()
}

/* 新增 */
const dlg = reactive({ visible: false, saving: false, name: '', task: '', cron: '0 3 * * *', description: '' })
const TASK_OPTIONS = ['cscm.tasks.certbot.renew_all', 'cscm.tasks.monitoring.scan_expiry', 'cscm.tasks.servers.check_all',
  'cscm.tasks.monitoring.check_https', 'cscm.tasks.certificates.verify_all', 'cscm.tasks.monitoring.check_dns',
  'cscm.tasks.deployments.compensate', 'cscm.tasks.system.clean_retention', 'cscm.tasks.reconcile']
async function create() {
  if (!dlg.name.trim() || dlg.cron.trim().split(/\s+/).length !== 5) return toast.error('请填写名称与五段 Cron 表达式')
  dlg.saving = true
  try {
    await opsApi.createSchedule({ name: dlg.name.trim(), task: dlg.task, cron: dlg.cron.trim(), description: dlg.description })
    dlg.visible = false
    toast.success('定时任务已创建', dlg.name)
    await load()
  } finally {
    dlg.saving = false
  }
}
const CRON_OK = computed(() => /^(\S+\s+){4}\S+$/.test(dlg.cron.trim()))

onMounted(load)
</script>

<template>
  <PageShell title="定时任务" desc="Celery Beat 调度计划（django-celery-beat，存储于 MySQL）；连续 3 次失败自动暂停并告警">
    <template #actions>
      <span class="tag tag-green" style="height: 26px"><CIcon name="activity" />Beat 运行中 · Asia/Shanghai</span>
      <button v-if="$can('monitor:task:manage')" class="btn btn-primary" type="button" @click="dlg.visible = true"><CIcon name="plus" />新增定时任务</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="tab = $event" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索名称、任务、Cron" />
        </div>
      </div>
      <div class="list-scroll">
        <div v-if="visible.length" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>任务</th><th>Cron</th><th class="col-xl">说明</th><th>上次执行</th><th>下次执行</th><th>状态</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in visible" :key="s.id">
                <td>
                  <div class="ncell">
                    <span class="ticon" :class="s.enabled ? 'bg-violet' : 'bg-gray'"><CIcon name="calendar" /></span>
                    <div style="min-width: 0" :title="s.description"><b style="font-size: 13px">{{ s.name }}<span v-if="s.builtin" class="tag" style="margin-left: 6px">内置</span></b><span class="sub mono ellipsis">{{ s.task }}</span></div>
                  </div>
                </td>
                <td><span class="tag tag-mono">{{ s.cron }}</span></td>
                <td class="col-xl"><span class="muted" style="font-size: 12.5px">{{ s.description }}</span></td>
                <td>
                  <span class="mono nw" style="font-size: 12.5px">{{ s.lastRunAt ? s.lastRunAt.slice(5) : '—' }}</span>
                  <div class="sub">已执行 {{ s.totalRunCount || 0 }} 次</div>
                </td>
                <td><span v-if="nextRun(s)" class="mono" style="font-size: 12.5px">{{ nextRun(s) }}</span><span v-else class="muted">—</span></td>
                <td><button v-if="$can('monitor:task:manage')" class="switch sm" :class="{ on: s.enabled }" type="button" @click="toggle(s)" /></td>
                <td class="r">
                  <div class="actions">
                    <button v-if="$can('monitor:task:manage')" class="btn btn-soft btn-xs" type="button" @click="run(s)"><CIcon name="play" />立即执行</button>
                    <button v-if="!s.builtin && $can('monitor:task:manage')" class="btn btn-ghost btn-xs link-danger" type="button" title="删除" @click="remove(s)"><CIcon name="trash" /></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="tbl-empty"><CIcon name="inbox" /><div>暂无定时任务</div></div>
      </div>
    </section>

    <Modal v-model="dlg.visible" title="新增定时任务" width="w-sm" sub="自定义计划可停用或删除；内置计划仅支持启停">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div class="field"><label>计划名称<span class="req">*</span></label><input v-model="dlg.name" class="finput" placeholder="如 工作时段证书巡检" /></div>
        <div class="field"><label>任务<span class="req">*</span></label>
          <select v-model="dlg.task" class="fselect"><option v-for="t in TASK_OPTIONS" :key="t" :value="t">{{ t.replace('cscm.tasks.', '') }}</option></select></div>
        <div class="field"><label>Cron（分 时 日 月 周）<span class="req">*</span></label><input v-model="dlg.cron" class="finput mono" :class="{ 'is-bad': !CRON_OK }" placeholder="0 3 * * *" />
          <div class="hint">时区 Asia/Shanghai；支持 * 、*/n、列表与区间</div></div>
        <div class="field"><label>说明</label><textarea v-model="dlg.description" class="ftextarea" rows="2" /></div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving || !CRON_OK" @click="create"><CIcon name="check" />创建</button>
      </template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
.link-danger { color: var(--red-text); }
:deep(.fselect) { width: 100%; }
.is-bad { border-color: var(--red); }
</style>
