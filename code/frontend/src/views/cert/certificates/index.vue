<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { failIndexOf, VERIFY_STEP_INDEX } from '@/components/ui/taskSteps'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm, taskToast, esc } from '@/components/ui/feedback'
import { waitForTask } from '@/composables/useTaskPolling'
import { M, TONE_VAR, tone } from '@/components/ui/status'
import { certApi } from '@/api/cert'
import { serverApi } from '@/api/resource'

const route = useRoute()
const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.server_id || query.environment || query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  query.server_id = ''
  query.environment = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, NORMAL: 0, EXPIRING: 0, EXPIRED: 0, ERROR: 0, PENDING: 0 })
/** 支持 ?tab=EXPIRING 等预置标签（监控页桶卡片跳转） */
const tab = ref(String(route.query.tab || 'ALL'))
const query = reactive({ page: 1, page_size: 20, search: '', server_id: '', environment: '' })
const servers = ref<any[]>([])

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'NORMAL', label: '正常' }, { key: 'EXPIRING', label: '即将到期', cntClass: 'warn' },
  { key: 'EXPIRED', label: '已过期', cntClass: 'danger' }, { key: 'ERROR', label: '异常', cntClass: 'danger' }, { key: 'PENDING', label: '申请中' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

/** 到期天数（按到期时间实时计算，与监控口径一致） */
function daysLeft(notAfter?: string | null): number | null {
  if (!notAfter) return null
  return Math.floor((new Date(notAfter + 'T23:59:59').getTime() - Date.now()) / 86400000)
}
/** 剩余有效期占比（90 天证书） */
function leftPct(d: number | null): number {
  if (d == null) return 0
  return Math.max(0, Math.min(100, Math.round((d / 90) * 100)))
}
/** 行底色（docs/modules.html 证书列表）：剩余不足 15 天浅橙、已过期 / 严重警告 / 异常浅红，与状态标签同色 */
const ROW_CLS: Record<string, string> = { CRITICAL: 'hl-red', EXPIRED: 'hl-red', WARN: 'hl-amber' }
const rowCls = (c: any) => (c.status === 'ERROR' ? 'hl-red' : ROW_CLS[c.expiryLevel] || '')

async function load() {
  loading.value = true
  try {
    const data: any = await certApi.list({ ...query, tab: tab.value })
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
watch(() => [query.server_id, query.environment], () => ((query.page = 1), load()))

/* -------------------------------------------------- 操作 */
const more = reactive({ visible: false, row: null as any })
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '', steps: [] as string[] })
const CHECK_STEPS = ['读取 Certbot lineage', '解析证书（x509）', '校验证书链与有效期', '证书与私钥公钥比对', '目标服务器文件指纹比对', 'HTTPS 在线检测']
const HTTPS_STEPS = ['TCP 443 连接', 'TLS 握手（SNI）', '读取线上证书指纹', '与中央库指纹比对', 'HTTP 响应']

async function deploy(c: any) {
  const s = servers.value.find((x) => x.id === c.serverId)
  const ok = await confirm({
    title: '部署证书', okText: '开始部署', icon: 'send',
    html: `将「<b>${esc(c.certificateName)}</b>」的当前版本部署到 <b>${esc(c.serverName)}</b>（${esc(s?.host || c.serverHost)}）。
      <div class="mt notice info"><b>部署流程</b><div>上传临时文件 → SHA-256 校验 → 证书与私钥匹配检查 → 创建新版本目录 → 切换 current → <b>nginx -t</b> → reload → HTTPS 健康检查；任一步失败自动回滚。</div></div>`,
  })
  if (!ok) return
  const res: any = await certApi.deploy(c.id)
  taskToast('部署', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function renew(c: any, force = false) {
  const res: any = await certApi.renew(c.id, force)
  taskToast('续期', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function check(c: any) {
  const res: any = await certApi.check(c.id)
  await trackTask(res.taskId, CHECK_STEPS, '证书有效性检测', c.certificateName, '检测完成，结果已记录')
}
async function httpsCheck(c: any) {
  const res: any = await certApi.httpsCheck(c.id)
  await trackTask(res.taskId, HTTPS_STEPS, 'HTTPS 连通性检测', c.primaryDomain, '检测完成，结果已记录')
}
/** 以真实任务状态驱动进度弹窗 */
async function trackTask(taskId: number, steps: string[], title: string, sub: string, doneText: string) {
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, title, sub, doneText, failText: '', steps })
  try {
    // 统一轮询（docs/frontend.html）：2s / 5s + 失败退避；弹窗关闭或 5 分钟超时则以最后状态结束
    const t: any = await waitForTask(taskId, { cancelled: () => !prog.visible, timeoutMs: 5 * 60 * 1000 })
    if (!prog.visible) return
    if (t.taskStatus === 'SUCCESS') { prog.status = 'done'; prog.doneText = t.resultSummary || doneText }
    else if (t.taskStatus === 'FAILED' || t.taskStatus === 'CANCELLED') { prog.status = 'fail'; prog.failAt = failIndexOf(steps, t.logs, steps === CHECK_STEPS ? VERIFY_STEP_INDEX : undefined); prog.failText = t.errorMessage || '任务失败' }
    else if (t.taskStatus === 'SKIPPED') { prog.status = 'done'; prog.doneText = t.resultSummary || '已跳过（未到续期窗口）' }
    else { prog.status = 'done'; prog.doneText = '任务已提交，结果稍后在任务管理中查看' }
  } finally {
    if (prog.visible) await load()
  }
}
async function toggleAuto(c: any, field: 'autoDeploy' | 'autoRenew') {
  await certApi.update(c.id, { [field]: !c[field] })
  toast.success('设置已保存', `${c.certificateName} · ${field === 'autoDeploy' ? (c[field] ? '已禁用自动部署' : '已启用自动部署') : (c[field] ? '已禁用自动续期' : '已启用自动续期')}`)
  await load()
}
async function archive(c: any) {
  const ok = await confirm({
    title: '删除证书', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除后证书元数据与 Certbot lineage 将被归档（保留 ${esc(c.notAfter || '—')} 前的有效版本用于回滚），域名将解除关联并可用于重新申请。
      <div class="mt notice warn"><b>不会立即失效</b><div>已部署到业务服务器的证书文件不会被主动删除；如需下线请先在 Nginx 中移除对应站点配置。</div></div>`,
  })
  if (!ok) return
  await certApi.archive(c.id)
  toast.success('证书已归档', c.certificateName)
  await load()
}
async function batchCheck() {
  const ok = await confirm({ title: '批量检测', text: `将对全部 ${counts.ALL ?? 0} 张证书执行有效性检测（证书链 / 私钥匹配 / 线上指纹 / HTTPS），结果在任务管理中查看。`, icon: 'shield-check', okText: '开始检测' })
  if (!ok) return
  let n = 0
  for (const c of list.value.filter((x) => x.status === 'ACTIVE')) {
    try { await certApi.check(c.id); n++ } catch { /* 已有同类任务在跑则跳过 */ }
  }
  toast.info('证书有效性检测', `已为当前页 ${n} 张证书创建检测任务 · 已进入后台队列，可在任务管理中查看进度`)
}
function onMore(x: string) {
  const c = more.row
  more.visible = false
  if (x === 'https') httpsCheck(c)
  else if (x === 'toggle') toggleAuto(c, 'autoDeploy')
  else if (x === 'del') archive(c)
}
function openMore(c: any) { more.row = c; more.visible = true }

onMounted(async () => {
  await load()
  const s: any = await serverApi.list({ page_size: 200 })
  servers.value = s.list || []
})
</script>

<template>
  <PageShell title="证书列表" desc="每张证书拥有独立私钥与独立 Certbot lineage；私钥仅保存在中央服务器，不提供查看与下载">
    <template #actions>
      <button class="btn" type="button" @click="batchCheck"><CIcon name="shield-check" />批量检测</button>
      <button v-if="$can('cert:certificate:issue')" class="btn btn-primary" type="button" @click="router.push('/cert/certificates/apply')"><CIcon name="plus" />申请证书</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索证书名、域名、序列号" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.server_id" class="fselect" style="width: auto; min-width: 140px">
          <option value="">全部服务器</option>
          <option v-for="s in servers" :key="s.id" :value="s.id">{{ s.serverName }}</option>
        </select>
        <select v-model="query.environment" class="fselect" style="width: auto; min-width: 120px">
          <option value="">全部环境</option>
          <option value="production">Production</option>
          <option value="staging">Staging</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>证书</th><th>目标服务器</th><th class="col-lg">颁发机构 / 环境</th><th>到期时间</th><th>状态 / 最近部署</th><th>自动化</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in list" :key="c.id" class="clickable" :class="rowCls(c)" @click="router.push(`/cert/certificates/${c.id}`)">
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :class="c.expiryLevel === 'NORMAL' ? 'bg-green' : 'bg-blue'"><CIcon name="shield-check" /></span>
                    <div style="min-width: 0"><b class="ellipsis" style="max-width: 172px">{{ c.certificateName }}</b><span class="sub mono ellipsis" style="max-width: 172px">{{ c.primaryDomain }}<template v-if="c.sanCount"> + {{ c.sanCount }}</template></span></div>
                  </div>
                </td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico bg-blue"><CIcon name="server" /></span>
                    <div style="min-width: 0"><b>{{ c.serverName }}</b><span class="sub mono">{{ c.serverHost }}</span></div>
                  </div>
                </td>
                <td class="col-lg">
                  <span v-if="c.status === 'PENDING'" class="muted">—</span>
                  <div v-else class="nw"><b style="font-size: 13px">{{ c.issuer || "Let's Encrypt" }}</b><div style="margin-top: 3px"><span class="tag" :class="c.acmeEnvironment === 'staging' ? 'tag-amber' : 'tag-green'">{{ c.acmeEnvironment === 'staging' ? 'Staging' : 'Production' }}</span></div></div>
                </td>
                <td>
                  <span v-if="!c.notAfter" class="muted">签发中</span>
                  <div v-else class="nw">
                    <div class="num" style="font-weight: 600">{{ c.notAfter }}</div>
                    <div class="days sub" style="white-space: nowrap">
                      <span class="bar"><i :style="{ width: leftPct(daysLeft(c.notAfter)) + '%', background: TONE_VAR[tone('LEVEL', c.expiryLevel)] }" /></span>
                      <span :style="{ color: TONE_VAR[tone('LEVEL', c.expiryLevel)], fontWeight: 600 }">{{ (d => d != null && d >= 0 ? `剩 ${d} 天` : `已过期 ${d == null ? '' : -d} 天`)(daysLeft(c.notAfter)) }}</span>
                    </div>
                  </div>
                </td>
                <td>
                  <Pill :map="M.LEVEL" :k="c.expiryLevel" />
                  <div v-if="c.lastDeployTime" class="sub mono" style="margin-top: 4px" title="最近部署时间">部署 {{ c.lastDeployTime }}</div>
                </td>
                <td @click.stop>
                  <div class="nw" style="display: flex; gap: 10px; align-items: center">
                    <span style="display: inline-flex; gap: 6px; align-items: center; font-size: 12px; color: var(--t2)"><button class="switch sm" :class="{ on: c.autoRenew }" type="button" @click="toggleAuto(c, 'autoRenew')" />续期</span>
                    <span style="display: inline-flex; gap: 6px; align-items: center; font-size: 12px; color: var(--t2)"><button class="switch sm" :class="{ on: c.autoDeploy }" type="button" @click="toggleAuto(c, 'autoDeploy')" />部署</span>
                  </div>
                </td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button v-if="$can('cert:certificate:deploy')" class="btn btn-soft btn-xs" type="button" title="手动部署" @click="deploy(c)"><CIcon name="send" />部署</button>
                    <button v-if="$can('cert:certificate:renew')" class="btn btn-ghost btn-xs" type="button" title="手动续期" @click="renew(c)"><CIcon name="refresh" /></button>
                    <button v-if="$can('cert:certificate:check')" class="btn btn-ghost btn-xs" type="button" title="有效性检测" @click="check(c)"><CIcon name="shield-check" /></button>
                    <button v-if="$can('cert:certificate:update') || $can('cert:certificate:archive') || $can('cert:certificate:delete')" class="btn btn-ghost btn-xs" type="button" title="更多" @click="openMore(c)"><CIcon name="more" /></button>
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
          icon="shield-check"
          title="暂无证书"
          desc="通过三步向导申请第一张 Let's Encrypt 证书"
      action-text="申请证书"
      @action="router.push('/cert/certificates/apply')"
      :can-action="$can('cert:certificate:issue')"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Modal v-model="more.visible" title="证书操作" :sub="more.row?.certificateName" width="w-sm">
      <div style="display: flex; flex-direction: column; gap: 8px">
        <a class="btn" style="justify-content: flex-start" @click="(more.visible = false), router.push(`/cert/certificates/${more.row?.id}`)"><CIcon name="eye" />查看详情</a>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('https')"><CIcon name="gauge" />HTTPS 连通性检测</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('toggle')"><CIcon name="zap" />{{ more.row?.autoDeploy ? '禁用自动部署' : '启用自动部署' }}</button>
        <a class="btn" style="justify-content: flex-start" @click="(more.visible = false), router.push('/log/operations')"><CIcon name="file-text" />查看操作日志</a>
        <button v-if="$can('cert:certificate:delete')" class="btn btn-danger" style="justify-content: flex-start" type="button" @click="onMore('del')"><CIcon name="trash" />删除证书</button>
      </div>
      <template #foot><button class="btn" type="button" @click="more.visible = false">关闭</button></template>
    </Modal>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="prog.steps" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
