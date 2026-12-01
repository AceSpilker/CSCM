<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CopyText from '@/components/CopyText.vue'
import Tabs from '@/components/Tabs.vue'
import CardShell from '@/components/CardShell.vue'
import { toast, confirm, taskToast } from '@/components/ui/feedback'
import { M, TTYPE } from '@/components/ui/status'
import { credentialApi, serverApi } from '@/api/resource'

const route = useRoute()
const router = useRouter()
const server = ref<any>(null)
const rel = reactive({ domains: [] as any[], certs: [] as any[], deployments: [] as any[], tasks: [] as any[] })
const tab = ref('overview')
const osOf = (k: string) => ({ ubuntu: 'Ubuntu', debian: 'Debian', centos: 'CentOS' } as Record<string, string>)[k] || 'Linux'
const osColor = (k: string) => ({ ubuntu: ['#fff0e9', '#e95420'], debian: ['#fdeff1', '#a81d33'], centos: ['#faedf6', '#932279'] } as Record<string, string[]>)[k] || ['#f1f4fa', '#596683']

async function load() {
  const [s, r, c]: any[] = await Promise.all([
    serverApi.detail(Number(route.params.id)), serverApi.related(Number(route.params.id)), credentialApi.list({ page_size: 100 }),
  ])
  server.value = s
  Object.assign(rel, r)
  cred.value = (c.list || []).find((x: any) => x.id === s.credentialId) || null
}
const cred = ref<any>(null)

const tabs = computed(() => [
  { key: 'overview', label: '概览' }, { key: 'domains', label: '关联域名', count: rel.domains.length },
  { key: 'certs', label: '关联证书', count: rel.certs.length }, { key: 'deploys', label: '部署历史', count: rel.deployments.length },
  { key: 'checks', label: '检测记录' },
])

/* 健康检查（原型 /servers/:id 右栏） */
const checks = computed(() => {
  const s = server.value || {}
  const disk = s.diskTotalGb ? { used: s.diskUsedGb || 0, total: s.diskTotalGb } : null
  return [
    ['SSH 连接', s.sshStatus === 'ONLINE' ? 'ok' : s.sshStatus === 'OFFLINE' ? 'fail' : 'na', s.sshStatus === 'ONLINE' ? (s.sshLatencyMs != null ? `${s.sshLatencyMs} ms` : '在线') : s.sshStatus === 'OFFLINE' ? '超时' : '—'],
    ['Host Key 校验', s.sshStatus === 'ONLINE' ? 'ok' : 'na', s.sshStatus === 'ONLINE' ? '匹配' : '—'],
    ['Nginx 运行', s.nginxStatus === 'RUNNING' ? 'ok' : 'na', s.nginxStatus === 'RUNNING' ? 'active' : '—'],
    ['磁盘空间', disk ? (disk.used / disk.total > 0.8 ? 'warn' : 'ok') : 'na', disk ? `${disk.used}G / ${disk.total}G` : '—'],
    ['证书目录权限', s.dirPermStatus === 'OK' ? 'ok' : s.dirPermStatus === 'WARN' ? 'warn' : 'na', s.dirPermStatus === 'OK' ? '可写' : s.dirPermStatus === 'WARN' ? '属主异常' : '—'],
  ] as [string, string, string][]
})
const CHK_ICON: Record<string, string> = { ok: 'check-circle', fail: 'x-circle', warn: 'alert-triangle', na: 'info' }

const kv = (s: any) => [
  ['SSH 地址', `${s.host}:${s.sshPort}`, 'mono'], ['SSH 用户', s.sshUsername, 'mono'],
  ['认证方式', `私钥 · ${cred.value?.credentialName || 'deploy_' + s.serverName}`], ['私钥指纹', cred.value?.publicKeyFingerprint || '—', 'mono', 'copy'],
  ['Host Key 指纹', s.hostKeyFingerprint, 'mono', 'copy'], ['操作系统', osOf(s.osType)],
  ['Nginx 路径', s.nginxPath, 'mono'], ['Nginx 版本', s.sshStatus === 'ONLINE' && s.nginxVersion ? s.nginxVersion : '—'],
  ['证书部署目录', s.sslBasePath, 'mono'], ['HTTPS 端口', s.httpsPort || 443, ''], ['目录权限', s.dirPermStatus === 'OK' ? '正常' : s.dirPermStatus === 'WARN' ? '属主异常' : '未知'],
  ['磁盘使用', s.diskTotalGb ? `${s.diskUsedGb || 0}G / ${s.diskTotalGb}G（${Math.round(((s.diskUsedGb || 0) / s.diskTotalGb) * 100)}%）` : '—'], ['最近检测', s.lastCheckTime ? s.lastCheckTime.slice(0, 16) : '—'],
]

/* 操作 */
const TEST_STEPS = ['解析主机并建立 TCP 连接', '校验 SSH Host Key 指纹', '公钥认证', '检测 Nginx', '检查证书目录权限', '检查磁盘空间']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, doneText: '', failText: '' })
async function runTest() {
  const s = server.value
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, doneText: '', failText: '' })
  try {
    const r: any = await serverApi.test(s.id)
    prog.doneText = `SSH 连接正常${r.latencyMs != null ? `（${r.latencyMs} ms）` : ''}，Nginx ${r.nginx === 'RUNNING' ? '运行中' : '未运行'}${r.nginxVersion ? ' · ' + r.nginxVersion : ''}`
    prog.status = 'done'
  } catch (e: any) {
    prog.status = 'fail'
    prog.failAt = /host key|指纹/i.test(e?.message || '') ? 1 : 0
    prog.failText = e?.body?.msg || e?.message || 'SSH 无法连接：请检查服务器是否在线、端口与防火墙策略'
  } finally { await load() }
}
async function nginxCheck() {
  const res: any = await serverApi.nginxCheck(server.value.id)
  taskToast('Nginx 检测', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function fullCheck() {
  const res: any = await serverApi.check(server.value.id)
  taskToast('服务器检测', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function toggle() {
  const r: any = await serverApi.toggle(server.value.id)
  toast.success(r.status === 'DISABLED' ? '服务器已禁用' : '服务器已启用')
  await load()
}
async function remove() {
  const s = server.value
  const blocked = s.domainCount > 0 || s.certCount > 0
  const ok = await confirm({
    title: '删除服务器', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除前已执行关联检查：${blocked ? '' : '未发现关联数据，可安全删除。'}
      ${blocked ? `<div class="mt notice danger"><b>存在关联，无法删除</b><div>该服务器关联 <b>${s.domainCount}</b> 个域名、<b>${s.certCount}</b> 张证书。</div></div>` : ''}
      <div class="mt kv"><div class="kv-item"><span>服务器</span><b>${s.serverName}</b></div><div class="kv-item"><span>地址</span><b class="mono">${s.host}:${s.sshPort}</b></div></div>`,
  })
  if (!ok) return
  try {
    await serverApi.remove(s.id)
    toast.success('服务器已删除', s.serverName)
    router.push('/resource/servers')
  } catch (e: any) {
    toast.error('删除被阻止', e?.body?.msg || '服务器存在关联证书或域名')
  }
}
const more = reactive({ visible: false, edit: false })
function onMore(x: string) {
  more.visible = false
  if (x === 'nginx') nginxCheck()
  else if (x === 'disk' || x === 'perm') fullCheck()
  else if (x === 'toggle') toggle()
  else if (x === 'del') remove()
}
const edit = reactive({ nginxPath: '', sslBasePath: '', httpsPort: 443, remark: '', saving: false })
function openEdit() {
  Object.assign(edit, { nginxPath: server.value.nginxPath, sslBasePath: server.value.sslBasePath, httpsPort: server.value.httpsPort || 443, remark: server.value.remark, saving: false })
  more.edit = true
}
async function saveEdit() {
  edit.saving = true
  try {
    await serverApi.update(server.value.id, { nginxPath: edit.nginxPath, sslBasePath: edit.sslBasePath, httpsPort: edit.httpsPort, remark: edit.remark })
    more.edit = false
    toast.success('服务器已更新', server.value.serverName)
    await load()
  } finally { edit.saving = false }
}

/** 证书目录结构（docs/modules.html：域名/releases/版本号 + current 软链） */
const dirTree = computed(() => {
  const s = server.value || {}
  return `${s.sslBasePath || '/etc/nginx/ssl'}/
└── <域名>/
    ├── .incoming/                 # 部署账号可写的暂存目录
    ├── releases/
    │   ├── ${s.deployedVersion || '20261110031822'}/   fullchain.pem (644) · privkey.pem (600)
    │   └── …
    └── current -> releases/${s.deployedVersion || '…'}`
})
const LEVEL_TONE: Record<string, string> = { NORMAL: 'green', REMIND: 'amber', WARN: 'orange', CRITICAL: 'red', EXPIRED: 'rose', ERROR: 'violet', PENDING: 'blue' }
onMounted(load)
</script>

<template>
  <PageShell v-if="server" :title="server.serverName" back back-text="服务器列表" @back="router.push('/resource/servers')">
    <template #title>
      <span class="detail-ico sm" :style="{ background: osColor(server.osType)[0], color: osColor(server.osType)[1] }"><CIcon name="server" /></span>
      {{ server.serverName }}
      <Pill :map="M.SRV" :k="server.status" />
    </template>
    <template #desc>
      <span class="mono">{{ server.host }}:{{ server.sshPort }}</span> · SSH 用户 <b>{{ server.sshUsername }}</b> · {{ osOf(server.osType) }} · Nginx {{ server.nginxVersion || '—' }} · 最近检测 {{ server.lastCheckTime ? server.lastCheckTime.slice(5, 16) : '—' }}
    </template>
    <template #actions>
      <button class="btn" type="button" @click="nginxCheck"><CIcon name="layers" />Nginx 检测</button>
      <button class="btn btn-primary" type="button" @click="runTest"><CIcon name="activity" />测试连接</button>
      <button class="btn btn-icon" type="button" title="编辑" @click="openEdit"><CIcon name="edit" /></button>
      <button class="btn btn-icon" type="button" title="更多" @click="more.visible = true"><CIcon name="more" /></button>
    </template>

    <div class="detail-grid wide">
      <section class="card tab-card">
        <Tabs :items="tabs" :active="tab" @change="tab = $event" />
        <div class="tab-scroll" :class="{ flush: tab !== 'overview' }">
          <!-- 概览 -->
          <template v-if="tab === 'overview'">
            <div class="kv">
              <div v-for="[k, v, cls, mode] in kv(server)" :key="k" class="kv-item"><span>{{ k }}</span><b :class="cls"><CopyText v-if="mode === 'copy'" :value="v" :label="k" /><template v-else>{{ v || '—' }}</template></b></div>
            </div>
            <div style="margin-top: 18px">
              <div class="setting-title" style="margin-bottom: 8px"><CIcon name="file-text" />证书目录结构</div>
              <pre class="code" style="margin: 0">{{ dirTree }}</pre>
            </div>
            <div v-if="server.remark" class="mt notice info"><CIcon name="info" /><div><b>备注</b><div>{{ server.remark }}</div></div></div>
          </template>
          <!-- 关联域名 -->
          <table v-else-if="tab === 'domains'" class="tbl">
            <thead><tr><th>域名</th><th>DNS 服务商</th><th>解析</th><th>解析状态</th></tr></thead>
            <tbody>
              <tr v-for="d in rel.domains" :key="d.id" class="clickable" @click="router.push('/resource/domains')">
                <td><span class="mono" style="font-weight: 600">{{ d.domainName }}</span></td><td>{{ d.providerName }}</td>
                <td><span class="tag tag-mono">{{ d.recordType }}</span> <span class="mono" style="font-size: 12px">{{ d.recordValue }}</span></td>
                <td><Pill :map="M.DNS" :k="d.dnsStatus" /></td>
              </tr>
            </tbody>
          </table>
          <!-- 关联证书 -->
          <table v-else-if="tab === 'certs'" class="tbl">
            <thead><tr><th>证书</th><th>到期时间</th><th>状态</th><th>自动部署</th></tr></thead>
            <tbody>
              <tr v-for="c in rel.certs" :key="c.id" class="clickable" @click="router.push(`/cert/certificates/${c.id}`)">
                <td><div class="ncell"><span class="ncell-ico" :class="c.expiryLevel === 'NORMAL' ? 'bg-green' : 'bg-blue'"><CIcon name="shield-check" /></span><div style="min-width: 0"><b class="ellipsis" style="max-width: 200px">{{ c.certificateName }}</b><span class="sub mono ellipsis" style="max-width: 200px">{{ c.primaryDomain }}<template v-if="c.sanCount"> + {{ c.sanCount }}</template></span></div></div></td>
                <td><div class="nw"><div class="num" style="font-weight: 600">{{ c.notAfter || '—' }}</div><div class="sub" :style="{ color: `var(--${LEVEL_TONE[c.expiryLevel] || 't4'})`, fontWeight: 600 }"><template v-if="c.notAfter">剩 {{ Math.ceil((new Date(c.notAfter).getTime() - Date.now()) / 86400000) }} 天</template><template v-else>签发中</template></div></div></td>
                <td><Pill :map="M.LEVEL" :k="c.expiryLevel" /></td>
                <td><span class="tag" :class="c.autoDeploy ? 'tag-green' : ''">{{ c.autoDeploy ? '开启' : '关闭' }}</span></td>
              </tr>
            </tbody>
          </table>
          <!-- 部署历史 -->
          <table v-else-if="tab === 'deploys'" class="tbl">
            <thead><tr><th>部署编号</th><th>证书</th><th>版本</th><th>状态</th><th>Nginx / 健康检查</th><th>部署时间</th></tr></thead>
            <tbody>
              <tr v-for="d in rel.deployments" :key="d.id" class="clickable" @click="router.push('/cert/deployments')">
                <td><span class="mono">{{ d.deployNo }}</span></td><td>{{ d.certName }}</td>
                <td><span class="mono" style="font-size: 12px">{{ d.version }}</span></td><td><Pill :map="M.DEPLOY" :k="d.deployStatus" /></td>
                <td><Pill :map="M.CHK" :k="d.nginxCheck === '—' ? '-' : d.nginxCheck" /> <Pill :map="M.CHK" :k="d.healthCheck === '—' ? '-' : d.healthCheck" style="margin-left: 4px" /></td>
                <td><span class="mono" style="font-size: 12px">{{ d.deployTime || '—' }}</span></td>
              </tr>
            </tbody>
          </table>
          <!-- 检测记录 -->
          <table v-else class="tbl">
            <thead><tr><th>时间</th><th>检测类型</th><th>任务编号</th><th>结果</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="t in rel.tasks" :key="t.id" class="clickable" @click="router.push(`/ops/tasks/${t.id}`)">
                <td><span class="mono" style="font-size: 12px">{{ t.createTime }}</span></td><td>{{ TTYPE[t.taskType]?.[1] || t.taskType }}</td>
                <td><span class="mono">{{ t.taskNo }}</span></td><td><Pill :map="M.TASK" :k="t.taskStatus" /></td>
                <td><span class="muted" style="font-size: 12.5px">{{ t.errorMessage || (t.taskStatus === 'SUCCESS' ? '检测完成' : '—') }}</span></td>
              </tr>
            </tbody>
          </table>
          <div v-if="(tab === 'domains' && !rel.domains.length) || (tab === 'certs' && !rel.certs.length) || (tab === 'deploys' && !rel.deployments.length) || (tab === 'checks' && !rel.tasks.length)" class="tbl-empty"><CIcon name="inbox" /><div>暂无数据</div></div>
        </div>
      </section>

      <div class="col hold head-auto">
        <CardShell title="健康检查" icon="activity" :sub="`最近检测 ${server.lastCheckTime ? server.lastCheckTime.slice(5, 16) : '—'}`">
          <div class="chk">
            <div v-for="[k, st, meta] in checks" :key="k" class="chk-row" :class="st"><CIcon :name="CHK_ICON[st]" /><b>{{ k }}</b><span class="meta">{{ meta }}</span></div>
          </div>
          <button class="btn btn-block mt" type="button" @click="fullCheck"><CIcon name="activity" />立即检测</button>
        </CardShell>
        <CardShell title="最近部署" icon="layers" link="部署记录" @go="router.push('/cert/deployments')" flush>
          <div v-if="rel.deployments.length" class="tl" style="padding: 16px 18px; --tl-indent: 18px">
            <div v-for="d in rel.deployments.slice(0, 8)" :key="d.id" class="tl-item" :class="d.deployStatus === 'SUCCESS' ? 'ok' : d.deployStatus === 'ROLLED_BACK' ? 'warn' : 'fail'">
              <div class="tl-time">{{ d.deployTime }}</div>
              <div class="tl-title">{{ d.certName }}</div>
              <div class="tl-desc"><Pill :map="M.DEPLOY" :k="d.deployStatus" /></div>
            </div>
          </div>
          <div v-else class="muted" style="padding: 10px 0; font-size: 13px">暂无部署记录</div>
        </CardShell>
      </div>
    </div>

    <!-- 更多 -->
    <Modal v-model="more.visible" title="服务器操作" :sub="server.serverName" width="w-sm">
      <div style="display: flex; flex-direction: column; gap: 8px">
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('nginx')"><CIcon name="layers" />检查 Nginx 状态</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('disk')"><CIcon name="hard-drive" />检查磁盘空间</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('perm')"><CIcon name="lock" />检查证书目录权限</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('toggle')"><CIcon :name="server.status === 'DISABLED' ? 'play' : 'pause'" />{{ server.status === 'DISABLED' ? '启用服务器' : '禁用服务器' }}</button>
        <button class="btn btn-danger" style="justify-content: flex-start" type="button" @click="onMore('del')"><CIcon name="trash" />删除服务器</button>
      </div>
      <template #foot><button class="btn" type="button" @click="more.visible = false">关闭</button></template>
    </Modal>

    <!-- 编辑（基础项） -->
    <Modal v-model="more.edit" :title="`编辑服务器：${server.serverName}`" width="w-sm" sub="名称 / 地址 / 凭证 / Host Key 请在服务器列表中修改">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div class="field"><label>Nginx 可执行文件</label><input v-model="edit.nginxPath" class="finput mono" /></div>
        <div class="field"><label>HTTPS 端口</label><input v-model.number="edit.httpsPort" class="finput" type="number" min="1" max="65535" />
          <div class="hint">健康检查探测端口（业务 nginx 非 443 时必填，如 9443）</div></div>
        <div class="field"><label>证书部署目录</label><input v-model="edit.sslBasePath" class="finput mono" /></div>
        <div class="field"><label>备注</label><textarea v-model="edit.remark" class="ftextarea" /></div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="more.edit = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="edit.saving" @click="saveEdit"><CIcon name="check" />保存</button>
      </template>
    </Modal>

    <StepProgress v-model="prog.visible" title="测试 SSH 连接" :sub="`${server.serverName} · ${server.host}:${server.sshPort}`" :steps="TEST_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
  <PageShell v-else title="服务器详情" />
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
:deep(.page-title) { gap: 10px; }
</style>
