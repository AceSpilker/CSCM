<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm, taskToast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { credentialApi, serverApi } from '@/api/resource'

const route = useRoute()
const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, ONLINE: 0, OFFLINE: 0, DISABLED: 0 })
const lastFullCheck = ref<string | null>(null)
const tab = ref(String(route.query.tab || 'ALL'))
const creds = ref<any[]>([])
const query = reactive({ page: 1, page_size: 20, search: '' })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'ONLINE', label: '在线' },
  { key: 'OFFLINE', label: '离线', cntClass: 'danger' }, { key: 'DISABLED', label: '已禁用' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

/** 操作系统徽章配色（prototype P.OS）：[名称, 底色, 文字色, 图标色] */
const OS: Record<string, string[]> = {
  ubuntu: ['Ubuntu', '#fff0e9', '#c2410c', '#e95420'], debian: ['Debian', '#fdeff1', '#be123c', '#a81d33'],
  centos: ['CentOS', '#faedf6', '#86198f', '#932279'],
}
const osOf = (k: string) => OS[k] || [k === 'other' ? '其他 Linux' : 'Linux', '#f1f4fa', '#596683', '#596683']

async function load() {
  loading.value = true
  try {
    const data: any = await serverApi.list({ ...query, tab: tab.value })
    list.value = data.list
    total.value = data.total
    Object.assign(counts, data.counts || {})
    lastFullCheck.value = data.lastFullCheck
  } finally {
    loading.value = false
  }
}
let searchTimer: number | null = null
watch(() => query.search, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

/* -------------------------------------------------- 表单 */
const dlg = reactive({
  visible: false, id: 0, saving: false,
  serverName: '', host: '', sshPort: 22, sshUsername: '', osType: 'ubuntu',
  privateKey: '', passphrase: '', useExisting: false, credentialId: null as number | null,
  hostKeyFingerprint: '', hostKeyType: '', fetchingFp: false, httpsPort: 443,
  nginxPath: '/usr/sbin/nginx', sslBasePath: '/etc/nginx/ssl', remark: '',
})
async function loadCreds() {
  const data: any = await credentialApi.list({ page: 1, page_size: 100 })
  creds.value = data.list
}
function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, saving: false, serverName: '', host: '', sshPort: 22, sshUsername: '', osType: 'ubuntu',
    privateKey: '', passphrase: '', useExisting: false, credentialId: null, hostKeyFingerprint: '', hostKeyType: '', fetchingFp: false,
    nginxPath: '/usr/sbin/nginx', sslBasePath: '/etc/nginx/ssl', httpsPort: 443, remark: '' })
}
const origFingerprint = ref('')
function openEdit(row: any) {
  origFingerprint.value = row.hostKeyFingerprint || ''
  Object.assign(dlg, { visible: true, id: row.id, saving: false, serverName: row.serverName, host: row.host, sshPort: row.sshPort,
    sshUsername: row.sshUsername, osType: row.osType || 'ubuntu', privateKey: '', passphrase: '', useExisting: true,
    credentialId: row.credentialId, hostKeyFingerprint: row.hostKeyFingerprint, hostKeyType: row.hostKeyType, fetchingFp: false, httpsPort: row.httpsPort || 443,
    nginxPath: row.nginxPath, sslBasePath: row.sslBasePath, remark: row.remark })
}

async function fetchFp() {
  if (!dlg.host) return toast.warn('请先填写主机地址')
  dlg.fetchingFp = true
  try {
    const r: any = await serverApi.fetchHostKey(dlg.host, dlg.sshPort)
    dlg.hostKeyFingerprint = r.fingerprint
    dlg.hostKeyType = r.keyType
    toast.success('已获取 Host Key 指纹', `${r.fingerprint}（${r.keyType}），请与服务器管理员核对`)
  } finally {
    dlg.fetchingFp = false
  }
}

function payload() {
  return {
    serverName: dlg.serverName, host: dlg.host, sshPort: dlg.sshPort, sshUsername: dlg.sshUsername, osType: dlg.osType,
    credentialId: dlg.useExisting ? dlg.credentialId : null,
    privateKey: dlg.useExisting ? '' : dlg.privateKey, passphrase: dlg.useExisting ? '' : dlg.passphrase,
    hostKeyFingerprint: dlg.hostKeyFingerprint, hostKeyType: dlg.hostKeyType,
    nginxPath: dlg.nginxPath, sslBasePath: dlg.sslBasePath, httpsPort: dlg.httpsPort, remark: dlg.remark,
  }
}

/** 保存后自动测试连接（原型「保存并测试连接」）；失败时保留弹窗 */
/** 修改已登记指纹属高风险操作（docs/security.html）：二次确认 + 再次输入新指纹 + 后端审计 */
const fpDlg = reactive({ visible: false, value: '', busy: false })
function save() {
  if (!dlg.serverName) return toast.error('请填写服务器名称')
  if (!dlg.host) return toast.error('请填写主机地址')
  if (!dlg.sshUsername) return toast.error('请填写 SSH 用户')
  if (!dlg.hostKeyFingerprint) return toast.error('请填写或获取 Host Key 指纹')
  if (dlg.useExisting && !dlg.credentialId) return toast.error('请选择 SSH 凭证')
  if (!dlg.useExisting && !dlg.id && !dlg.privateKey.trim()) return toast.error('请粘贴 SSH 私钥')
  if (dlg.id && dlg.hostKeyFingerprint.trim() !== origFingerprint.value) {
    fpDlg.value = ''
    fpDlg.visible = true
    return
  }
  doSave({})
}
async function doSave(extra: Record<string, unknown>) {
  dlg.saving = true
  try {
    let saved: any
    if (dlg.id) saved = await serverApi.update(dlg.id, { ...payload(), ...extra })
    else saved = await serverApi.create(payload())
    dlg.visible = false
    await runTest(saved, !dlg.id)
  } finally {
    dlg.saving = false
  }
}

/* -------------------------------------------------- 测试连接（分步进度） */
const TEST_STEPS = ['解析主机并建立 TCP 连接', '校验 SSH Host Key 指纹', '公钥认证', '检测 Nginx', '检查证书目录权限', '检查磁盘空间']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '' })
async function runTest(row: any, toastOk = false) {
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, title: '测试 SSH 连接', sub: `${row.serverName} · ${row.host}:${row.sshPort ?? 22}` })
  try {
    const r: any = await serverApi.test(row.id)
    prog.doneText = `SSH 连接正常${r.latencyMs != null ? `（${r.latencyMs} ms）` : ''}，Nginx ${r.nginx === 'RUNNING' ? '运行中' : '未运行'}${r.nginxVersion ? ' · ' + r.nginxVersion : ''}`
    prog.status = 'done'
    if (toastOk) toast.success(row.serverName ? '服务器已添加' : '服务器已更新', `${row.serverName || ''} · SSH 与 Nginx 检测通过`)
  } catch (e: any) {
    prog.status = 'fail'
    prog.failAt = /host key|指纹/i.test(e?.message || '') ? 1 : 0
    prog.failText = e?.body?.msg || e?.message || 'SSH 无法连接：请检查服务器是否在线、端口与防火墙策略'
  } finally {
    await load()
  }
}

/* -------------------------------------------------- 更多操作 */
const more = reactive({ visible: false, row: null as any })

async function check(row: any) {
  const res: any = await serverApi.check(row.id)
  taskToast('服务器连接检测', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function nginxCheck(row: any) {
  const res: any = await serverApi.nginxCheck(row.id)
  taskToast('Nginx 检测', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function batchCheck() {
  const ok = await confirm({ title: '批量检测', text: `将对全部 ${counts.ALL ?? 0} 台启用状态的服务器发起连接检测（SSH / Nginx / 磁盘 / 目录权限），结果在任务管理中查看。`, okText: '开始检测' })
  if (!ok) return
  let n = 0
  for (const row of list.value.filter((x) => x.status === 'ENABLED')) {
    try { await serverApi.check(row.id); n++ } catch { /* 已有同类任务在跑则跳过（3001） */ }
  }
  toast.info('服务器连接检测', `已为 ${n} 台服务器创建检测任务 · 已进入后台队列，可在任务管理中查看进度`)
}
async function toggle(row: any) {
  const r: any = await serverApi.toggle(row.id)
  toast.success(r.status === 'DISABLED' ? '服务器已禁用' : '服务器已启用', r.status === 'DISABLED' ? '禁用后不会向该服务器下发部署任务' : '')
  await load()
}
async function remove(row: any) {
  const blocked = row.domainCount > 0 || row.certCount > 0
  const ok = await confirm({
    title: '删除服务器', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除前已执行关联检查：${blocked ? '' : '未发现关联数据，可安全删除。'}
      ${blocked ? `<div class="mt notice danger"><b>存在关联，无法删除</b><div>该服务器关联 <b>${row.domainCount}</b> 个域名、<b>${row.certCount}</b> 张证书。请先迁移或删除关联的证书与域名，再执行删除。</div></div>` : ''}
      <div class="mt kv"><div class="kv-item"><span>服务器</span><b>${row.serverName}</b></div><div class="kv-item"><span>地址</span><b class="mono">${row.host}:${row.sshPort}</b></div></div>`,
  })
  if (!ok) return
  try {
    await serverApi.remove(row.id)
    toast.success('服务器已删除', row.serverName)
  } catch (e: any) {
    toast.error('删除被阻止', e?.body?.msg || '服务器存在关联证书或域名')
  }
  await load()
}
function onMore(x: string) {
  const row = more.row
  more.visible = false
  if (x === 'nginx') nginxCheck(row)
  else if (x === 'disk') check(row)
  else if (x === 'perm') check(row)
  else if (x === 'toggle') toggle(row)
  else if (x === 'del') remove(row)
}

onMounted(async () => {
  await Promise.all([load(), loadCreds()])
  if (route.query.new === '1') {
    openCreate()
    router.replace({ path: route.path })
  }
})
</script>

<template>
  <PageShell title="服务器管理" desc="统一管理需要部署证书的业务服务器；SSH 凭证加密存储，Host Key 严格校验">
    <template #actions>
      <button v-if="$can('resource:server:check')" class="btn" type="button" @click="batchCheck"><CIcon name="activity" />批量检测</button>
      <button v-if="$can('resource:server:create')" class="btn btn-primary" type="button" @click="openCreate"><CIcon name="plus" />新增服务器</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索名称、IP、用户" @keyup.esc="((query.search = ''), load())" />
        </div>
        <span class="spacer" />
        <span class="muted" style="font-size: 12.5px"><CIcon name="clock" /> 最近全量检测 {{ lastFullCheck || '—' }}</span>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>服务器</th><th>地址</th><th class="col-md">SSH 用户</th><th>Nginx</th><th>SSH 状态</th><th>关联</th>
                <th class="col-xl">最近检测</th><th>状态</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in list" :key="row.id" class="clickable" :class="{ 'hl-red': row.sshStatus === 'OFFLINE' }" @click="router.push(`/resource/servers/${row.id}`)">
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :style="{ background: osOf(row.osType)[1], color: osOf(row.osType)[3] }"><CIcon name="server" /></span>
                    <div style="min-width: 0"><b>{{ row.serverName }}</b><span class="sub ellipsis">{{ osOf(row.osType)[0] }}<template v-if="row.remark"> · {{ row.remark }}</template></span></div>
                  </div>
                </td>
                <td><span class="mono num nw">{{ row.host }}:{{ row.sshPort }}</span></td>
                <td class="col-md"><span class="mono">{{ row.sshUsername }}</span></td>
                <td>
                  <Pill :map="M.NGINX" :k="row.nginxStatus" />
                  <div class="sub" style="margin-top: 4px">{{ row.sshStatus === 'ONLINE' && row.nginxVersion ? 'v' + row.nginxVersion : '—' }}</div>
                </td>
                <td>
                  <Pill :map="M.SSH" :k="row.sshStatus" />
                  <div v-if="row.sshLatencyMs != null" class="sub mono" style="margin-top: 4px">{{ row.sshLatencyMs }} ms</div>
                </td>
                <td>
                  <div class="chips" style="flex-wrap: nowrap">
                    <span class="tag tag-blue">{{ row.domainCount }} 域名</span>
                    <span class="tag tag-violet">{{ row.certCount }} 证书</span>
                  </div>
                </td>
                <td class="col-xl"><span class="mono nw" style="font-size: 12px; color: var(--t2)">{{ row.lastCheckTime ? row.lastCheckTime.slice(5, 16) : '—' }}</span></td>
                <td><Pill :map="M.SRV" :k="row.status" /></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button v-if="$can('resource:server:test')" class="btn btn-soft btn-xs" type="button" @click="runTest(row)"><CIcon name="activity" />测试</button>
                    <button v-if="$can('resource:server:update')" class="btn btn-ghost btn-xs" type="button" title="编辑" @click="openEdit(row)"><CIcon name="edit" /></button>
                    <button v-if="$can('resource:server:update') || $can('resource:server:delete') || $can('resource:server:check')" class="btn btn-ghost btn-xs" type="button" title="更多" @click="((more.row = row), (more.visible = true))"><CIcon name="more" /></button>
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
          icon="server"
          title="暂无服务器"
          desc="登记第一台业务服务器并测试连接"
      action-text="新增服务器"
      @action="openCreate"
      :can-action="$can('resource:server:create')"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <!-- 新增 / 编辑 -->
    <Modal v-model="fpDlg.visible" title="确认修改 Host Key 指纹" width="w-sm" :sub="dlg.serverName">
      <div class="notice warn"><CIcon name="alert-triangle" /><div><b>高风险操作</b><div>Host Key 指纹变化可能意味着服务器重装，也可能是中间人攻击。请通过带外渠道（服务器控制台执行 <span class="mono">ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub</span>）核实后，再次输入新指纹确认。此操作会记录审计日志。</div></div></div>
      <div class="field" style="margin-top: 14px"><label>再次输入新指纹<span class="req">*</span></label>
        <input v-model="fpDlg.value" class="finput mono" :placeholder="dlg.hostKeyFingerprint" :class="{ 'is-bad': fpDlg.value && fpDlg.value.trim() !== dlg.hostKeyFingerprint.trim() }" />
        <div v-if="fpDlg.value && fpDlg.value.trim() !== dlg.hostKeyFingerprint.trim()" class="hint" style="color: var(--red-text)">两次输入的指纹不一致</div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="fpDlg.visible = false">取消</button>
        <button class="btn btn-danger" type="button" :disabled="fpDlg.busy || !fpDlg.value || fpDlg.value.trim() !== dlg.hostKeyFingerprint.trim()" @click="((fpDlg.busy = true), doSave({ confirm: true, fingerprintConfirm: fpDlg.value.trim() }).finally(() => { fpDlg.busy = false; fpDlg.visible = false }))"><CIcon name="shield-check" />确认修改</button>
      </template>
    </Modal>

    <Modal v-model="dlg.visible" :title="dlg.id ? `编辑服务器：${dlg.serverName}` : '新增服务器'" width="w-lg"
           sub="业务服务器只负责接收证书和重载 Nginx，无需安装 Certbot，也不保存 DNS 凭证">
      <div class="form-grid">
        <div class="field full"><label>服务器名称<span class="req">*</span></label>
          <input v-model="dlg.serverName" class="finput" :disabled="!!dlg.id" placeholder="如 gateway-01" /></div>
        <div class="field"><label>主机地址<span class="req">*</span></label><input v-model="dlg.host" class="finput mono" placeholder="IP 或主机名" /></div>
        <div class="field"><label>SSH 端口</label><input v-model.number="dlg.sshPort" class="finput" type="number" min="1" max="65535" /></div>
        <div class="field"><label>SSH 用户<span class="req">*</span></label><input v-model="dlg.sshUsername" class="finput" placeholder="专用部署用户" />
          <div class="hint">每台服务器使用独立部署账号，仅允许执行证书部署相关操作</div></div>
        <div class="field"><label>操作系统</label>
          <select v-model="dlg.osType" class="fselect"><option value="ubuntu">Ubuntu</option><option value="debian">Debian</option><option value="centos">CentOS / RHEL</option><option value="other">其他 Linux</option></select></div>
        <div class="field full"><label>SSH 私钥<span v-if="!dlg.id && !dlg.useExisting" class="req">*</span></label>
          <div v-if="dlg.useExisting" class="dropzone has">
            <CIcon name="key" />
            <div style="flex: 1; min-width: 0"><b>{{ creds.find((c) => c.id === dlg.credentialId)?.credentialName || '选择已有凭证' }}</b>
              <div style="font-size: 11.5px; opacity: .85">{{ creds.find((c) => c.id === dlg.credentialId)?.keyType || '' }} · 指纹 {{ creds.find((c) => c.id === dlg.credentialId)?.publicKeyFingerprint || '—' }} · 已加密存储</div></div>
            <select v-model="dlg.credentialId" class="fselect" style="width: auto; max-width: 220px"><option v-for="c in creds" :key="c.id" :value="c.id">{{ c.credentialName }}</option></select>
            <span class="link" @click="dlg.useExisting = false">更换</span>
          </div>
          <template v-else>
            <textarea v-model="dlg.privateKey" class="ftextarea mono" rows="4" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----" />
            <input v-model="dlg.passphrase" class="finput sm mono" style="margin-top: 6px" type="password" placeholder="私钥口令（可选）" />
            <div class="hint">私钥经平台主密钥加密后入库，不会返回前端、不会写入日志 · <span class="link" v-if="creds.length" @click="dlg.useExisting = true">使用已有凭证</span></div>
          </template>
          <div v-if="dlg.useExisting" class="hint">私钥经平台主密钥加密后入库，不会返回前端、不会写入日志</div>
        </div>
        <div class="field full"><label>Host Key 指纹<span class="req">*</span></label>
          <div class="input-group">
            <input v-model="dlg.hostKeyFingerprint" class="finput mono" placeholder="首次连接时获取并要求确认" />
            <span class="suffix"><span class="link" @click="fetchFp">{{ dlg.fetchingFp ? '获取中…' : '获取' }}</span></span>
          </div>
          <div class="hint">必须核对并确认指纹，指纹变化时拒绝连接（不可关闭该校验）</div></div>
        <div class="field"><label>Nginx 可执行文件</label><input v-model="dlg.nginxPath" class="finput mono" placeholder="/usr/sbin/nginx" /></div>
        <div class="field"><label>HTTPS 端口</label><input v-model.number="dlg.httpsPort" class="finput" type="number" min="1" max="65535" />
          <div class="hint">健康检查从中央服务器探测该端口（业务 nginx 非 443 时必填，如 9443）</div></div>
        <div class="field"><label>证书部署目录</label><input v-model="dlg.sslBasePath" class="finput mono" placeholder="/etc/nginx/ssl" />
          <div class="hint">按 域名/releases/版本号/ 结构存放，current 软链指向当前版本</div></div>
        <div class="field full"><label>备注</label><textarea v-model="dlg.remark" class="ftextarea" placeholder="用途、负责人等" /></div>
      </div>
      <div class="notice warn" style="margin-top: 16px"><CIcon name="alert-triangle" /><div><b>安全约束</b><div>平台仅允许在服务器上执行 <b>nginx -t</b>、<b>nginx -s reload</b> 及证书目录内的文件操作；不提供任意 Shell 命令入口。</div></div></div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving" @click="save"><CIcon name="check" />{{ dlg.saving ? '保存中…' : '保存并测试连接' }}</button>
      </template>
    </Modal>

    <!-- 更多操作 -->
    <Modal v-model="more.visible" title="服务器操作" :sub="more.row?.serverName" width="w-sm">
      <div style="display: flex; flex-direction: column; gap: 8px">
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('nginx')"><CIcon name="layers" />检查 Nginx 状态</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('disk')"><CIcon name="hard-drive" />检查磁盘空间</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('perm')"><CIcon name="lock" />检查证书目录权限</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('toggle')"><CIcon :name="more.row?.status === 'DISABLED' ? 'play' : 'pause'" />{{ more.row?.status === 'DISABLED' ? '启用服务器' : '禁用服务器' }}</button>
        <button v-if="$can('resource:server:delete')" class="btn btn-danger" style="justify-content: flex-start" type="button" @click="onMore('del')"><CIcon name="trash" />删除服务器</button>
      </div>
      <template #foot><button class="btn" type="button" @click="more.visible = false">关闭</button></template>
    </Modal>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="TEST_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
.dropzone { flex-wrap: wrap; }
</style>
