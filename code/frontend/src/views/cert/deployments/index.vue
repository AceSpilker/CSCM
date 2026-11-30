<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { download, fmtTime } from '@/api/request'
import PageShell from '@/components/PageShell.vue'
import StepList from '@/components/StepList.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm, taskToast, esc } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { depStepsOf, type StepRow } from '@/components/ui/taskSteps'
import { deploymentApi } from '@/api/task'
import { serverApi } from '@/api/resource'

const list = ref<any[]>([])
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, SUCCESS: 0, ROLLED_BACK: 0, FAILED: 0 })
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 10, search: '', server_id: '' })
const servers = ref<any[]>([])

/** 标签页计数（原型 P.listPage liveRows）；已回滚 / 失败带警示色徽标 */
const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' },
  { key: 'SUCCESS', label: '成功' },
  { key: 'ROLLED_BACK', label: '已回滚', cntClass: 'warn' },
  { key: 'FAILED', label: '失败', cntClass: 'danger' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

async function load() {
  const data: any = await deploymentApi.list({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
  Object.assign(counts, data.counts || {})
}

let searchTimer: number | null = null
watch(() => query.search, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => ((query.page = 1), load()), 180)
})
watch(() => query.server_id, () => ((query.page = 1), load()))

const drawer = reactive({ visible: false, d: null as any, steps: [] as StepRow[] })

async function openDetail(row: any) {
  drawer.d = await deploymentApi.detail(row.id)
  drawer.steps = depStepsOf(drawer.d.steps)
  drawer.visible = true
}

async function rollback(row: any) {
  drawer.visible = false
  const ok = await confirm({
    title: '回滚证书版本', danger: true, okText: '确认回滚', icon: 'rollback',
    html: `将 <b>${esc(row.serverName)}</b> 上的 current 软链指回 <b class="mono">releases/${esc(row.prevVersion)}</b>，随后执行 nginx -t 与 reload。`,
  })
  if (!ok) return
  const res: any = await deploymentApi.rollback(row.id)
  taskToast('回滚', res.taskNo)
  await load()
}

async function redeploy(row: any) {
  drawer.visible = false
  const res: any = await deploymentApi.deploy(row.certId)
  taskToast('重新部署', res.taskNo)
  await load()
}

const exporting = ref(false)
async function exportCsv() {
  exporting.value = true
  try {
    await download('/api/v1/deployments/export/', { tab: tab.value, search: query.search, server_id: query.server_id })
    toast.success('导出完成', '记录已按当前筛选导出为 CSV')
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  await load()
  const s: any = await serverApi.list({ page_size: 200 })
  servers.value = s.list || []
})
</script>

<template>
  <PageShell title="证书部署记录" desc="每次部署生成独立的版本目录并原子切换 current；检查失败自动回滚，历史版本可用于回滚">
    <template #actions>
      <button class="btn" type="button" :disabled="exporting" @click="exportCsv"><CIcon name="file-text" />{{ exporting ? '导出中…' : '导出记录' }}</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索证书、服务器、版本号" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.server_id" class="fselect" style="width: auto; min-width: 150px">
          <option value="">全部服务器</option>
          <option v-for="s in servers" :key="s.id" :value="s.id">{{ s.serverName }}</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>部署编号</th><th>证书</th><th>目标服务器</th><th class="col-lg">版本</th><th class="col-xl">校验值</th>
                <th>状态</th><th class="col-md">Nginx / 健康</th><th>部署时间</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in list" :key="row.id" class="clickable"
                  :class="{ 'hl-red': row.deployStatus === 'FAILED', 'hl-amber': row.deployStatus === 'ROLLED_BACK' }"
                  @click="openDetail(row)">
                <td><span class="mono nw" style="font-weight: 600; font-size: 12.5px">{{ row.deployNo }}</span></td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :class="row.deployStatus === 'FAILED' ? 'bg-blue' : 'bg-green'"><CIcon name="shield-check" /></span>
                    <div style="min-width: 0">
                      <b class="ellipsis" style="max-width: 172px">{{ row.certName }}</b>
                      <span class="sub mono ellipsis" style="max-width: 172px">{{ row.primaryDomain }}<template v-if="row.sanCount"> + {{ row.sanCount }}</template></span>
                    </div>
                  </div>
                </td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico bg-blue"><CIcon name="server" /></span>
                    <div style="min-width: 0"><b>{{ row.serverName }}</b><span class="sub mono">{{ row.serverHost }}</span></div>
                  </div>
                </td>
                <td class="col-lg"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ row.version }}</span></td>
                <td class="col-xl"><span class="mono" style="font-size: 12px; color: var(--t2)" :title="row.checksum">{{ row.checksum.slice(0, 12) }}…</span></td>
                <td><Pill :map="M.DEPLOY" :k="row.deployStatus" /></td>
                <td class="col-md">
                  <div class="nw">
                    <Pill :map="M.CHK" :k="row.nginxCheck === '—' ? '-' : row.nginxCheck" />
                    <Pill :map="M.CHK" :k="row.healthCheck === '—' ? '-' : row.healthCheck" style="margin-left: 4px" />
                  </div>
                </td>
                <td>
                  <div style="max-width: 150px; min-width: 0">
                    <span class="mono nw" style="font-size: 12px">{{ row.deployTime || fmtTime(row.createTime) }}</span>
                    <div class="sub ellipsis">{{ row.triggeredBy || '系统' }}<template v-if="row.rollbackTime"> · 回滚于 {{ row.rollbackTime.slice(5, 16) }}</template></div>
                  </div>
                </td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button class="btn btn-soft btn-xs" type="button" @click="openDetail(row)"><CIcon name="terminal" />日志</button>
                    <button v-if="row.deployStatus === 'SUCCESS' && row.prevVersion && $can('cert:deployment:rollback')" class="btn btn-ghost btn-xs" type="button" title="回滚到此版本" @click="rollback(row)"><CIcon name="rollback" /></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="tbl-empty"><CIcon name="inbox" /><div>暂无部署记录（在证书列表点「部署」创建）</div></div>
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Drawer v-model="drawer.visible" width="w-lg">
      <template #title><span v-if="drawer.d" class="mono">{{ drawer.d.deployNo }}</span> <Pill v-if="drawer.d" :map="M.DEPLOY" :k="drawer.d.deployStatus" /></template>
      <template #sub>{{ drawer.d?.certName }} → {{ drawer.d?.serverName }} · {{ drawer.d?.deployTime || fmtTime(drawer.d?.createTime) }}</template>
      <template v-if="drawer.d">
        <div class="kv">
          <div class="kv-item"><span>证书</span><b>{{ drawer.d.certName }}</b></div>
          <div class="kv-item"><span>目标服务器</span><b class="mono">{{ drawer.d.serverName }} · {{ drawer.d.serverHost }}</b></div>
          <div class="kv-item"><span>版本</span><b class="mono">releases/{{ drawer.d.version }}</b></div>
          <div class="kv-item"><span>上一版本</span><b class="mono">{{ drawer.d.prevVersion ? 'releases/' + drawer.d.prevVersion : '—（首次部署）' }}</b></div>
          <div class="kv-item"><span>SHA-256 校验值</span><b class="mono">{{ drawer.d.checksum }}</b></div>
          <div class="kv-item"><span>触发方式</span><b>{{ drawer.d.triggeredBy || '系统' }}<template v-if="drawer.d.taskNo"> · 任务 {{ drawer.d.taskNo }}</template></b></div>
        </div>
        <div v-if="drawer.d.error" class="mt notice danger"><CIcon name="alert-circle" /><div><b>失败原因</b><div>{{ drawer.d.error }}</div></div></div>
        <div class="mt">
          <div class="setting-title" style="font-size: 13px; margin-bottom: 10px"><CIcon name="layers" />执行步骤</div>
          <StepList :steps="drawer.steps" />
        </div>
        <div class="mt">
          <div class="setting-title" style="font-size: 13px; margin-bottom: 10px"><CIcon name="terminal" />执行日志</div>
          <div class="console" style="max-height: 320px">
            <div v-for="l in drawer.d.logs" :key="l.seq" class="ln"><span class="no">{{ l.seq }}</span><span class="lv" :class="'lv-' + (l.level || 'INFO').toLowerCase()">{{ l.level }}</span><span>{{ l.message }}</span></div>
            <div v-if="!drawer.d.logs?.length" class="dim">暂无日志输出</div>
          </div>
        </div>
      </template>
      <template #foot>
        <button v-if="drawer.d?.deployStatus === 'SUCCESS' && drawer.d?.prevVersion && $can('cert:deployment:rollback')" class="btn btn-danger" type="button" @click="rollback(drawer.d)"><CIcon name="rollback" />回滚到此版本</button>
        <button v-if="drawer.d && drawer.d.deployStatus !== 'SUCCESS' && $can('cert:certificate:deploy')" class="btn btn-primary" type="button" @click="redeploy(drawer.d)"><CIcon name="send" />重新部署</button>
        <button class="btn" type="button" @click="drawer.visible = false">关闭</button>
      </template>
    </Drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
:deep(.kv-item .mono) { font-size: 12.5px; color: var(--t2); }
</style>
