<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { failIndexOf, DNS_STEP_INDEX } from '@/components/ui/taskSteps'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm, taskToast, esc } from '@/components/ui/feedback'
import { M, PROVIDER_LOGO } from '@/components/ui/status'
import { domainApi, providerApi, serverApi } from '@/api/resource'
import { waitForTask } from '@/composables/useTaskPolling'

const route = useRoute()
const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.dns_provider_id || query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  query.dns_provider_id = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, OK: 0, WARN: 0, COVERED: 0 })
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '', dns_provider_id: '' })
const servers = ref<any[]>([])
const providers = ref<any[]>([])

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'OK', label: '解析正常' },
  { key: 'WARN', label: '解析异常', cntClass: 'warn' }, { key: 'COVERED', label: '已覆盖证书' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

const logoOf = (t: string) => PROVIDER_LOGO[t] || { color: '#596683', short: (t || 'DNS').slice(0, 2).toUpperCase(), label: t, plugin: '' }

async function load() {
  loading.value = true
  try {
    const data: any = await domainApi.list({ ...query, tab: tab.value })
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
watch(() => query.dns_provider_id, () => ((query.page = 1), load()))

/* -------------------------------------------------- 表单 */
const dlg = reactive({ visible: false, id: 0, saving: false, domainName: '', serverId: null as number | null, dnsProviderId: null as number | null, remark: '' })
function openForm(row?: any) {
  Object.assign(dlg, row
    ? { visible: true, id: row.id, saving: false, domainName: row.domainName, serverId: row.serverId, dnsProviderId: row.dnsProviderId, remark: row.remark || '' }
    : { visible: true, id: 0, saving: false, domainName: '', serverId: servers.value.find((x: any) => x.status !== 'DISABLED')?.id ?? servers.value[0]?.id ?? null, dnsProviderId: null, remark: '' })
}
/** 可用于申请 / 续期的服务商（ERROR / EXPIRED / DISABLED 不可用于新申请，docs/modules.html） */
const usable = (p: any) => p.status === 'ENABLED' && p.credentialStatus !== 'EXPIRED'
/** 域名 → 可覆盖其 Zone 的服务商（按后缀匹配，Zone 更长者优先） */
function matchProviders(name: string) {
  const n = (name || '').trim().toLowerCase()
  if (!n) return []
  return providers.value
    .filter((p) => n === p.zoneName.toLowerCase() || n.endsWith('.' + p.zoneName.toLowerCase()))
    .sort((a, b) => b.zoneName.length - a.zoneName.length)
}
/** 根据域名后缀自动推荐服务商；找不到匹配时要求手动选择并给出警告（docs/modules.html 域名管理） */
watch(() => dlg.domainName, (v) => {
  if (dlg.id) return
  const hit = matchProviders(v).find(usable)
  if (hit) dlg.dnsProviderId = hit.id
  else if (matchProviders(v).length === 0) dlg.dnsProviderId = null
})
const providerHint = computed<{ tone: 'ok' | 'warn' | '', text: string }>(() => {
  if (dlg.id) return { tone: '', text: '' }
  const hits = matchProviders(dlg.domainName)
  if (!hits.length) return { tone: dlg.domainName ? 'warn' : '', text: dlg.domainName ? '未找到能覆盖该 Zone 的 DNS 服务商：请先在「DNS 服务商」中添加，或手动选择（否则无法自动完成 DNS-01 验证）' : '根据域名后缀自动推荐' }
  const p = hits.find(usable)
  if (!p) return { tone: 'warn', text: `匹配到 ${hits.map((h) => h.providerName).join('、')}，但其当前不可用于申请（异常 / 过期 / 已禁用），请手动选择或先修复服务商` }
  return { tone: 'ok', text: `已根据域名后缀推荐：${p.providerName}（Zone ${p.zoneName}）` }
})

const CHECK_STEPS = ['校验域名格式与唯一性', '查询 A / CNAME 记录', '比对所属服务器地址', '检查权威 NS 上的 _acme-challenge', '校验 DNS 服务商凭证']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '' })
/** 提交 DNS 检测任务并以真实任务状态驱动进度弹窗（终态后停止） */
async function runCheck(row: any) {
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, title: 'DNS 解析检测', sub: row.domainName, doneText: '', failText: '' })
  try {
    const res: any = await domainApi.check(row.id)
    // 统一轮询（docs/frontend.html）：弹窗关闭或 3 分钟超时则以最后状态结束
    const t: any = await waitForTask(res.taskId, { cancelled: () => !prog.visible, timeoutMs: 3 * 60 * 1000 })
    if (!prog.visible) return
    if (t.taskStatus === 'SUCCESS') { prog.status = 'done'; prog.doneText = t.resultSummary || '解析正常，可用于 DNS-01 验证' }
    else if (t.taskStatus === 'FAILED' || t.taskStatus === 'CANCELLED') {
      prog.status = 'fail'
      prog.failAt = failIndexOf(CHECK_STEPS, t.logs, DNS_STEP_INDEX)
      prog.failText = t.errorMessage || '解析检测失败'
    } else { prog.status = 'done'; prog.doneText = '检测任务已提交，结果稍后在任务管理中查看' }
  } catch (e: any) {
    prog.status = 'fail'
    prog.failText = e?.body?.msg || e?.message
  } finally {
    if (prog.visible) await load()
  }
}
async function save() {
  const name = dlg.domainName.trim().toLowerCase()
  if (!/^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/.test(name)) return toast.error('域名格式不正确', '请输入完整域名，例如 api.example.com')
  if (!dlg.serverId || !dlg.dnsProviderId) return toast.error('请选择所属服务器与 DNS 服务商')
  dlg.saving = true
  try {
    let saved: any
    if (dlg.id) saved = await domainApi.update(dlg.id, { serverId: dlg.serverId, dnsProviderId: dlg.dnsProviderId, remark: dlg.remark })
    else saved = await domainApi.create({ domainName: name, serverId: dlg.serverId, dnsProviderId: dlg.dnsProviderId, remark: dlg.remark })
    dlg.visible = false
    await load()
    await runCheck(saved.id ? saved : { id: saved.id, domainName: name })
  } finally { dlg.saving = false }
}

async function batchCheck() {
  const ok = await confirm({ title: '全量检测解析', text: `将对全部 ${counts.ALL ?? 0} 个域名发起 DNS 解析检测（A / CNAME 指向、_acme-challenge 残留、服务商凭证），结果在任务管理中查看。`, icon: 'globe', okText: '开始检测' })
  if (!ok) return
  let n = 0
  for (const row of list.value) {
    try { await domainApi.check(row.id); n++ } catch { /* 已有同类任务在跑则跳过 */ }
  }
  toast.info('DNS 解析检测', `已为当前页 ${n} 个域名创建检测任务 · 已进入后台队列，可在任务管理中查看进度`)
}
async function remove(row: any) {
  const ok = await confirm({
    title: '删除域名', danger: true, okText: '确认删除', icon: 'trash',
    html: `确定删除域名 <b class="mono">${esc(row.domainName)}</b> 吗？
      ${row.certId ? `<div class="mt notice danger"><b>存在关联证书</b><div>该域名已被证书「${esc(row.certName)}」覆盖，需先处理该证书后才能删除。</div></div>` : ''}`,
  })
  if (!ok) return
  try {
    await domainApi.remove(row.id)
    toast.success('域名已删除', row.domainName)
  } catch (e: any) {
    toast.error('删除被阻止', e?.body?.msg || '域名已被证书覆盖')
  }
  await load()
}

onMounted(async () => {
  await load()
  const [s, p]: any[] = await Promise.all([serverApi.list({ page_size: 200 }), providerApi.list({ page_size: 200 })])
  servers.value = s.list || []
  providers.value = p.list || []
  if (route.query.new === '1') {
    openForm()
    router.replace({ path: route.path })
  }
})
</script>

<template>
  <PageShell title="域名管理" desc="管理需要签发 HTTPS 证书的域名；统一采用 DNS-01 验证，_acme-challenge 记录由平台自动维护">
    <template #actions>
      <button class="btn" type="button" @click="batchCheck"><CIcon name="globe" />全量检测解析</button>
      <button v-if="$can('resource:domain:create')" class="btn btn-primary" type="button" @click="openForm()"><CIcon name="plus" />新增域名</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索域名、解析地址" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.dns_provider_id" class="fselect" style="width: auto; min-width: 150px">
          <option value="">全部 DNS 服务商</option>
          <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.providerName }}</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>域名</th><th>所属服务器</th><th>DNS 服务商</th><th class="col-lg">解析记录</th><th>关联证书</th><th>DNS-01 解析</th><th class="col-xl">创建时间</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in list" :key="row.id" class="clickable" :class="{ 'hl-amber': ['WARN', 'PENDING', 'FAIL'].includes(row.dnsCheckStatus) }"
                  @click="row.certId ? router.push(`/cert/certificates/${row.certId}`) : undefined">
                <td>
                  <div class="ncell">
                    <span class="ncell-ico bg-cyan"><CIcon name="globe" /></span>
                    <div style="min-width: 0"><b class="mono">{{ row.domainName }}</b><span v-if="row.remark" class="sub ellipsis">{{ row.remark }}</span></div>
                  </div>
                </td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico bg-blue"><CIcon name="server" /></span>
                    <div style="min-width: 0"><b>{{ row.serverName }}</b><span class="sub mono">{{ row.serverHost }}</span></div>
                  </div>
                </td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :style="{ background: logoOf(row.providerType).color, color: '#fff', fontWeight: 800, fontSize: '11px' }">{{ logoOf(row.providerType).short }}</span>
                    <div style="min-width: 0"><b style="font-size: 13px">{{ row.providerName }}</b></div>
                  </div>
                </td>
                <td class="col-lg"><span class="tag tag-mono">{{ row.recordType }}</span> <span class="mono" style="font-size: 12px">{{ row.recordValue }}</span><span v-if="row.recordType === 'CNAME' || row.dnsCheckStatus === 'CNAME'" class="tag tag-amber" style="margin-left: 6px" title="解析到 CDN 或负载均衡：记为「非直连」提示而非失败，DNS-01 验证不受影响">非直连</span></td>
                <td>
                  <div v-if="row.certId" class="nw" style="display: flex; align-items: center; gap: 8px"><span style="font-weight: 600">{{ row.certName }}</span><Pill :map="M.LEVEL" :k="row.certLevel || 'PENDING'" /></div>
                  <span v-else class="muted">未关联</span>
                </td>
                <td><Pill :map="M.DNS" :k="row.dnsCheckStatus" :text="({ UNKNOWN: '待检测', FAIL: '解析失败' } as Record<string, string>)[row.dnsCheckStatus] || undefined" /></td>
                <td class="col-xl"><span class="mono nw" style="font-size: 12px; color: var(--t2)">{{ row.createTime.slice(0, 10) }}</span></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button v-if="$can('resource:domain:check')" class="btn btn-soft btn-xs" type="button" @click="runCheck(row)"><CIcon name="target" />检测</button>
                    <button v-if="$can('resource:domain:update')" class="btn btn-ghost btn-xs" type="button" title="编辑" @click="openForm(row)"><CIcon name="edit" /></button>
                    <button v-if="$can('resource:domain:delete')" class="btn btn-ghost btn-xs link-danger" type="button" title="删除" @click="remove(row)"><CIcon name="trash" /></button>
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
          icon="globe"
          title="暂无域名"
          desc="添加需要签发 HTTPS 证书的域名"
      action-text="新增域名"
      @action="openForm"
      :can-action="$can('resource:domain:create')"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Modal v-model="dlg.visible" :title="dlg.id ? '编辑域名' : '新增域名'" width="w-lg" sub="域名与服务器为一对多归属关系；一个域名同一时间只能被一张证书覆盖">
      <div class="form-grid">
        <div class="field full"><label>域名<span class="req">*</span></label>
          <input v-model="dlg.domainName" class="finput mono" :disabled="!!dlg.id" placeholder="如 api.example.com" />
          <div class="hint">不支持通配符（V2.0 后续扩展）；保存时校验域名格式与唯一性</div></div>
        <div class="field"><label>所属服务器<span class="req">*</span></label>
          <select v-model="dlg.serverId" class="fselect"><option v-for="s in servers" :key="s.id" :value="s.id" :disabled="s.status === 'DISABLED' && s.id !== dlg.serverId">{{ s.serverName }} · {{ s.host }}{{ s.status === 'DISABLED' ? '（已禁用）' : '' }}</option></select>
          <div class="hint">证书将部署到该服务器</div></div>
        <div class="field"><label>DNS 服务商<span class="req">*</span></label>
          <select v-model="dlg.dnsProviderId" class="fselect">
            <option v-for="p in providers" :key="p.id" :value="p.id" :disabled="!usable(p) && p.id !== dlg.dnsProviderId">{{ p.providerName }} · Zone {{ p.zoneName }}{{ usable(p) ? '' : '（不可用）' }}</option>
          </select>
          <div class="hint" :style="providerHint.tone === 'warn' ? 'color: var(--amber-text)' : providerHint.tone === 'ok' ? 'color: var(--green-text)' : ''">{{ providerHint.text }}</div></div>
        <div class="field full"><label>验证方式</label>
          <div class="radio-cards">
            <div class="rc active"><b>DNS-01</b><span>自动添加 / 清理 TXT 记录</span></div>
            <div class="rc" style="opacity: .55; cursor: not-allowed"><b>HTTP-01</b><span>后续版本支持</span></div>
          </div></div>
        <div class="field full"><label>备注</label><textarea v-model="dlg.remark" class="ftextarea" placeholder="用途等" /></div>
      </div>
      <div class="notice info mt"><CIcon name="info" /><div><b>保存后将自动检测</b><div>解析记录是否指向所属服务器、DNS 服务商凭证是否有效、是否已被其他证书覆盖。</div></div></div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving" @click="save"><CIcon name="check" />{{ dlg.saving ? '保存中…' : '保存并检测解析' }}</button>
      </template>
    </Modal>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="CHECK_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
.link-danger { color: var(--red-text); }
</style>
