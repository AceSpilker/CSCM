<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { failIndexOf, VERIFY_STEP_INDEX } from '@/components/ui/taskSteps'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import Tabs from '@/components/Tabs.vue'
import Ring from '@/components/Ring.vue'
import CopyText from '@/components/CopyText.vue'
import Drawer from '@/components/ui/Drawer.vue'
import { toast, confirm, taskToast, esc } from '@/components/ui/feedback'
import { M, TTYPE, TONE_VAR, tone } from '@/components/ui/status'
import { certApi } from '@/api/cert'
import { download } from '@/api/request'
import { deploymentApi } from '@/api/task'
import { waitForTask } from '@/composables/useTaskPolling'

const route = useRoute()
const router = useRouter()
const cert = ref<any>(null)
const rel = reactive({ history: [] as any[], deployments: [] as any[], checks: [] as any[], logs: [] as any[] })
const tab = ref('history')

async function load() {
  const [c, r]: any[] = await Promise.all([certApi.detail(Number(route.params.id)), certApi.related(Number(route.params.id))])
  cert.value = c
  Object.assign(rel, r)
}
const TRIGGER: Record<string, string> = { manual: '手动', scheduled: '定时', hook: 'Hook', system: '系统', retry: '重试', compensate: '补偿' }
const pend = computed(() => cert.value?.status === 'PENDING')
const lv = computed(() => cert.value?.expiryLevel || 'PENDING')
const lvColor = computed(() => TONE_VAR[tone('LEVEL', lv.value)] || 'var(--p)')
const days = computed(() => cert.value?.remainingDays ?? null)
const tabs = computed(() => [
  { key: 'history', label: '申请与续期历史' }, { key: 'deploys', label: '部署历史', count: rel.deployments.length },
  { key: 'checks', label: '检测结果' }, { key: 'logs', label: '操作日志' },
])
const leftPct = computed(() => (days.value == null ? 0 : Math.max(0, Math.min(100, Math.round((days.value / 90) * 100)))))
const sanList = computed(() => (cert.value?.domains || []).filter((d: string) => d !== cert.value?.primaryDomain))

/** 最近检测（右栏）：取最新一条 cert_verify / https 记录 */
const lastCheck = computed(() => rel.checks[0] || null)
const checks = computed(() => {
  const c = cert.value || {}
  return [
    ['证书链有效', pend.value ? 'wait' : lv.value === 'EXPIRED' ? 'fail' : 'ok', pend.value ? '—' : lv.value === 'EXPIRED' ? '已过期' : '完整'],
    ['私钥匹配', pend.value ? 'wait' : 'ok', pend.value ? '—' : '一致'],
    ['线上指纹一致', !lastCheck.value || lastCheck.value.fingerprint_match == null ? 'wait' : lastCheck.value.fingerprint_match ? 'ok' : 'warn',
     !lastCheck.value || lastCheck.value.fingerprint_match == null ? '—' : lastCheck.value.fingerprint_match ? '是' : '不一致'],
    // 第 4 项为说明：错误原因等长文本单独占一行（docs/frontend.html 状态与错误呈现：原因可见、不撑破布局）
    ['HTTPS 访问', !lastCheck.value ? 'wait' : lastCheck.value.result === 'PASS' ? 'ok' : 'warn', lastCheck.value ? (lastCheck.value.result === 'PASS' ? `HTTP ${lastCheck.value.httpStatus}` : lastCheck.value.result === 'WARN' ? '指纹不一致' : '失败') : '—',
     lastCheck.value && lastCheck.value.result !== 'PASS' ? (lastCheck.value.error || (lastCheck.value.result === 'WARN' ? '线上证书指纹与中央库不一致（可能经过 CDN / 代理）' : '')) : ''],
  ] as [string, string, string, string?][]
})
const CHK_ICON: Record<string, string> = { ok: 'check-circle', fail: 'x-circle', warn: 'alert-triangle', wait: 'clock' }

/* 操作 */
const CHECK_STEPS = ['读取 Certbot lineage', '解析证书（x509）', '校验证书链与有效期', '证书与私钥公钥比对', '目标服务器文件指纹比对', 'HTTPS 在线检测']
const HTTPS_STEPS = ['TLS 握手（SNI）', '线上证书指纹', '与中央库比对']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '', steps: [] as string[] })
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
async function deploy() {
  const c = cert.value
  const ok = await confirm({
    title: '部署证书', okText: '开始部署', icon: 'send',
    html: `将「<b>${esc(c.certificateName)}</b>」的当前版本部署到 <b>${esc(c.serverName)}</b>（${esc(c.serverHost)}）。
      <div class="mt notice info"><b>部署流程</b><div>上传临时文件 → SHA-256 校验 → 证书与私钥匹配检查 → 创建新版本目录 → 切换 current → <b>nginx -t</b> → reload → HTTPS 健康检查；任一步失败自动回滚。</div></div>`,
  })
  if (!ok) return
  const res: any = await certApi.deploy(c.id)
  taskToast('部署', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
/** 手动续期：确认弹窗内含「强制续期」开关（弹窗为命令式 DOM，出现后绑定切换） */
async function renewFlow() {
  setTimeout(bindForceSwitch, 0)
  const ok = await confirm({
    title: '手动续期', okText: '提交续期', icon: 'refresh',
    html: `对「<b>${esc(cert.value.certificateName)}</b>」执行 <b>certbot renew</b>。若证书未到续期窗口，任务将以「已跳过」结束，不会重复签发。
      <div class="mt switch-row"><div><b>强制续期</b><span>--force-renewal：忽略续期窗口。受 Let's Encrypt 速率限制（同一域名组合每周 5 张），请谨慎使用</span></div><button class="switch" type="button" data-force /></div>`,
  })
  if (!ok) return
  const sw = document.querySelector('.modal-wrap [data-force]') as HTMLElement | null
  const res: any = await certApi.renew(cert.value.id, !!sw?.classList.contains('on'))
  taskToast('续期', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
function bindForceSwitch() {
  document.querySelectorAll('.modal-wrap .switch[data-force]').forEach((sw) => sw.addEventListener('click', () => sw.classList.toggle('on')))
}
async function check() {
  const res: any = await certApi.check(cert.value.id)
  await trackTask(res.taskId, CHECK_STEPS, '证书有效性检测', cert.value.certificateName, '检测完成，结果已记录')
}
async function httpsCheck() {
  const res: any = await certApi.httpsCheck(cert.value.id)
  await trackTask(res.taskId, HTTPS_STEPS, 'HTTPS 连通性检测', cert.value.primaryDomain, '检测完成，结果已记录')
}
async function toggleAuto(field: 'autoRenew' | 'autoDeploy') {
  await certApi.update(cert.value.id, { [field]: !cert.value[field] })
  toast.success('设置已保存', cert.value.certificateName)
  await load()
}
async function archive() {
  const c = cert.value
  const ok = await confirm({
    title: '删除证书', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除后证书元数据与 Certbot lineage 将被归档（保留 ${esc(c.notAfter || '—')} 前的有效版本用于回滚），域名将解除关联并可用于重新申请。
      <div class="mt notice warn"><b>不会立即失效</b><div>已部署到业务服务器的证书文件不会被主动删除；如需下线请先在 Nginx 中移除对应站点配置。</div></div>`,
  })
  if (!ok) return
  await certApi.archive(c.id)
  toast.success('证书已归档', c.certificateName)
  router.push('/cert/certificates')
}
const more = reactive({ visible: false })
const downloading = ref(false)
/** 下载 fullchain.pem（docs/api.html certificates/{id}/download/：仅证书链，不含私钥） */
async function downloadPem() {
  downloading.value = true
  try {
    await download(certApi.downloadUrl(cert.value.id))
    toast.success('证书已下载', `${cert.value.primaryDomain} · fullchain.pem（不含私钥）`)
  } catch { /* 请求层已提示 */ } finally {
    downloading.value = false
  }
}
function onMore(x: string) {
  more.visible = false
  if (x === 'https') httpsCheck()
  else if (x === 'download') downloadPem()
  else if (x === 'del') archive()
}

/* 部署详情抽屉 */
const drawer = reactive({ visible: false, d: null as any })
async function openDeployment(id: number) {
  drawer.d = await deploymentApi.detail(id)
  drawer.visible = true
}

onMounted(load)
</script>

<template>
  <PageShell v-if="cert" :title="cert.certificateName" back back-text="证书列表" @back="router.push('/cert/certificates')">
    <template #title>
      <span class="detail-ico sm" :style="{ background: lvColor }"><CIcon :name="pend ? 'clock' : 'shield-check'" /></span>
      {{ cert.certificateName }}
      <Pill :map="M.LEVEL" :k="lv" />
      <span v-if="!pend" class="tag" :class="cert.acmeEnvironment === 'staging' ? 'tag-amber' : 'tag-green'">{{ cert.acmeEnvironment === 'staging' ? 'Staging' : 'Production' }}</span>
    </template>
    <template #desc>
      <span class="mono">{{ cert.primaryDomain }}</span> · 目标 <b>{{ cert.serverName }}</b> · {{ pend ? '签发中' : `到期 ${cert.notAfter}` }}
    </template>
    <template #actions>
      <a v-if="pend" class="btn btn-primary" @click="router.push(rel.history[0] ? `/ops/tasks/${rel.history[0].id}` : '/ops/tasks')"><CIcon name="activity" />查看申请任务</a>
      <template v-else>
        <button v-if="$can('cert:certificate:renew')" class="btn" type="button" @click="bindForceSwitch(); renewFlow()"><CIcon name="refresh" />续期</button>
        <button v-if="$can('cert:certificate:check')" class="btn" type="button" @click="check"><CIcon name="shield-check" />检测</button>
        <button v-if="$can('cert:certificate:deploy')" class="btn btn-primary" type="button" @click="deploy"><CIcon name="send" />部署</button>
      </template>
      <button v-if="$can('cert:certificate:update') || $can('cert:certificate:archive') || $can('cert:certificate:delete')" class="btn btn-icon" type="button" title="更多" @click="more.visible = true"><CIcon name="more" /></button>
    </template>

    <div class="detail-grid">
      <div class="col hold info-top">
        <CardShell title="证书基本信息" icon="award" body-class="scroll-area">
          <div v-if="pend" class="notice info"><CIcon name="info" /><div><b>证书申请中</b><div>{{ rel.history[0] ? `任务 ${rel.history[0].taskNo} 正在执行 DNS-01 验证，签发完成后自动解析并入库。` : '申请任务正在执行，签发完成后自动解析并入库。' }}</div></div></div>
          <div class="kv" :class="{ mt: pend }">
            <div class="kv-item"><span>主域名</span><b class="mono">{{ cert.primaryDomain }}</b></div>
            <div class="kv-item"><span>SAN 域名</span><b><span class="muted">{{ sanList.length ? `${sanList.length} 个（见下方）` : '无（单域名证书）' }}</span></b></div>
            <div class="kv-item"><span>颁发机构</span><b>{{ pend ? '—' : (cert.issuer || "Let's Encrypt（ISRG Root X1）") }}</b></div>
            <div class="kv-item"><span>ACME 环境</span><b>{{ pend ? 'Staging（首次建议）' : cert.acmeEnvironment === 'staging' ? 'Staging' : 'Production' }}</b></div>
            <div class="kv-item"><span>证书序列号</span><b><CopyText v-if="!pend" :value="cert.serialNumber" :head="10" :tail="6" label="序列号" /><span v-else>—</span></b></div>
            <div class="kv-item"><span>SHA-256 指纹</span><b><CopyText v-if="!pend" :value="cert.fingerprint" label="SHA-256 指纹" /><span v-else>—</span></b></div>
            <div class="kv-item"><span>密钥类型</span><b>{{ cert.keyType || '—' }}</b></div>
            <div class="kv-item"><span>签名算法</span><b>{{ pend ? '—' : cert.signatureAlgorithm }}</b></div>
            <div class="kv-item"><span>生效时间</span><b class="mono">{{ cert.notBeforeTime || cert.notBefore || '—' }}</b></div>
            <div class="kv-item"><span>到期时间</span><b class="mono">{{ cert.notAfterTime || cert.notAfter || '—' }}</b></div>
            <div class="kv-item"><span>剩余有效期</span><b>{{ days == null ? '—' : days >= 0 ? `${days} 天` : `已过期 ${-days} 天` }}</b></div>
            <div class="kv-item"><span>Certbot lineage</span><b class="mono">/etc/letsencrypt/live/{{ cert.lineageName }}</b></div>
            <div class="kv-item"><span>ACME 账户邮箱</span><b>{{ cert.acmeEmail || '—' }}</b></div>
            <div class="kv-item"><span>部署路径</span><b class="mono">{{ cert.deployPath || '—' }}</b></div>
          </div>
          <div v-if="sanList.length" style="margin-top: 14px">
            <div class="setting-title" style="margin-bottom: 8px; font-size: 13px">SAN 域名</div>
            <div class="san-chips"><span v-for="x in sanList" :key="x" class="san-chip"><CIcon name="globe" />{{ x }}</span><span class="san-chip pri"><CIcon name="globe" />{{ cert.primaryDomain }}</span></div>
          </div>
          <div style="margin-top: 16px; display: grid; grid-template-columns: 1fr 1fr; gap: 10px">
            <div class="switch-row"><div><b>自动续期</b><span>每日由 certbot renew 判断</span></div><button class="switch" :class="{ on: cert.autoRenew }" type="button" @click="toggleAuto('autoRenew')" /></div>
            <div class="switch-row"><div><b>自动部署</b><span>续期成功后自动下发</span></div><button class="switch" :class="{ on: cert.autoDeploy }" type="button" @click="toggleAuto('autoDeploy')" /></div>
          </div>
          <div class="notice violet mt"><CIcon name="lock" /><div><b>私钥受保护</b><div>私钥 privkey.pem 仅保存在中央服务器 Certbot 目录（权限 0600），平台不提供私钥查看、下载，私钥内容不会出现在 API 响应与日志中。</div></div></div>
        </CardShell>

        <section class="card tab-card">
          <Tabs :items="tabs" :active="tab" @change="tab = $event" />
          <div class="tab-scroll flush">
            <table v-if="tab === 'history'" class="tbl">
              <thead><tr><th>时间</th><th>操作</th><th>触发</th><th>任务编号</th><th>结果</th><th>说明</th></tr></thead>
              <tbody>
                <tr v-for="t in rel.history" :key="t.id" class="clickable" @click="router.push(`/ops/tasks/${t.id}`)">
                  <td><span class="mono" style="font-size: 12px">{{ t.createTime }}</span></td><td>{{ TTYPE[t.taskType]?.[1] || t.taskType }}</td>
                  <td>{{ TRIGGER[t.triggerType as string] || '系统' }} · {{ t.triggeredByName || '系统' }}</td><td><span class="mono">{{ t.taskNo }}</span></td>
                  <td><Pill :map="M.TASK" :k="t.taskStatus" /></td><td><span class="muted" style="font-size: 12.5px">{{ t.errorMessage || (t.taskType === 'CERT_ISSUE' && t.taskStatus === 'SUCCESS' ? '签发成功，证书已入库' : t.resultSummary || '执行完成') }}</span></td>
                </tr>
              </tbody>
            </table>
            <table v-else-if="tab === 'deploys'" class="tbl">
              <thead><tr><th>部署时间</th><th>版本</th><th>状态</th><th>Nginx / 健康</th><th>回滚时间</th></tr></thead>
              <tbody>
                <tr v-for="d in rel.deployments" :key="d.id" class="clickable" @click="openDeployment(d.id)">
                  <td><span class="mono" style="font-size: 12px">{{ d.deployTime || d.createTime }}</span></td><td><span class="mono" style="font-size: 12px">{{ d.version }}</span></td>
                  <td><Pill :map="M.DEPLOY" :k="d.deployStatus" /></td>
                  <td><Pill :map="M.CHK" :k="d.nginxCheck === '—' ? '-' : d.nginxCheck" /> <Pill :map="M.CHK" :k="d.healthCheck === '—' ? '-' : d.healthCheck" style="margin-left: 4px" /></td>
                  <td><span v-if="d.rollbackTime" class="mono" style="font-size: 12px; color: var(--amber-text)">{{ d.rollbackTime }}</span><span v-else class="muted">—</span></td>
                </tr>
              </tbody>
            </table>
            <table v-else-if="tab === 'checks'" class="tbl">
              <thead><tr><th>检测时间</th><th>检测项</th><th>HTTP</th><th>指纹比对</th><th>握手</th><th>结果</th><th>说明</th></tr></thead>
              <tbody>
                <tr v-for="h in rel.checks" :key="h.id">
                  <td><span class="mono" style="font-size: 12px">{{ h.checkTime }}</span></td><td>{{ h.checkType === 'https' ? 'HTTPS 健康检查' : '证书有效性检测' }}</td>
                  <td><span class="mono">{{ h.httpStatus || '超时' }}</span></td>
                  <td><span class="tag" :class="h.fingerprintMatch ? 'tag-green' : h.fingerprintMatch == null ? '' : 'tag-amber'">{{ h.fingerprintMatch == null ? '—' : h.fingerprintMatch ? '一致' : '不一致' }}</span></td>
                  <td><span class="mono">{{ h.handshakeMs != null ? h.handshakeMs + ' ms' : '—' }}</span></td>
                  <td><Pill :map="M.HTTP" :k="h.result" /></td><td><span class="muted" style="font-size: 12.5px">{{ h.error || '—' }}</span></td>
                </tr>
              </tbody>
            </table>
            <table v-else class="tbl">
              <thead><tr><th>时间</th><th>操作人</th><th>操作</th><th>结果</th><th>详情</th></tr></thead>
              <tbody>
                <tr v-for="l in rel.logs" :key="l.id">
                  <td><span class="mono" style="font-size: 12px">{{ l.opTime }}</span></td>
                  <td><div class="ncell"><span class="avatar sm">{{ (l.userName || '?').slice(0, 1) }}</span><b>{{ l.userName }}</b></div></td>
                  <td>{{ l.action }}</td><td><Pill :map="M.RESULT" :k="l.result" /></td><td><span class="muted" style="font-size: 12.5px">{{ l.detail || '—' }}</span></td>
                </tr>
              </tbody>
            </table>
            <div v-if="(tab === 'history' && !rel.history.length) || (tab === 'deploys' && !rel.deployments.length) || (tab === 'checks' && !rel.checks.length) || (tab === 'logs' && !rel.logs.length)" class="tbl-empty">
              <CIcon name="inbox" /><div>{{ ({ history: '暂无申请与续期记录', deploys: '暂无部署记录', checks: '暂无检测记录', logs: '暂无操作日志' } as Record<string, string>)[tab] }}</div>
            </div>
          </div>
        </section>
      </div>

      <div class="col">
        <CardShell title="有效期" icon="clock">
          <div style="text-align: center; padding: 6px 0 2px">
            <Ring v-if="pend" :value="62" :size="132" label="62%" sub="DNS-01 验证中" color="var(--p)" track="var(--p-soft)" />
            <Ring v-else :value="leftPct" :size="132" :label="`${days ?? '—'} 天`" sub="剩余（90 天证书）" :color="lvColor" />
          </div>
          <div class="mt" style="display: flex; justify-content: space-between; font-size: 12px; color: var(--t3)"><span class="mono">{{ cert.notBefore || '—' }}</span><span class="mono">{{ cert.notAfter || '—' }}</span></div>
        </CardShell>
        <CardShell title="目标服务器" icon="server">
          <div class="ncell" style="margin-bottom: 12px">
            <span class="ncell-ico bg-blue"><CIcon name="server" /></span>
            <div style="min-width: 0"><b>{{ cert.serverName }}</b><span class="sub mono">{{ cert.serverHost }}</span></div>
          </div>
          <div class="chips"><Pill :map="M.SSH" :k="cert.serverSsh" /><Pill :map="M.NGINX" :k="cert.serverNginx" /></div>
          <div style="margin-top: 12px"><a class="link" @click="router.push(`/resource/servers/${cert.serverId}`)">查看服务器 <CIcon name="arrow-right" /></a></div>
        </CardShell>
        <CardShell title="Nginx 配置引用" icon="file-text">
          <pre class="code" style="font-size: 12px; margin: 0"><span class="c-c"># 业务服务器上只需引用 current 路径，续期无需修改配置</span>
server {
    listen 443 ssl;
    server_name <span class="c-s">{{ cert.primaryDomain }}</span>;

    ssl_certificate      <span class="c-s">{{ cert.deployPath || `&lt;部署目录&gt;/${cert.primaryDomain}` }}/current/fullchain.pem</span>;
    ssl_certificate_key  <span class="c-s">{{ cert.deployPath || `&lt;部署目录&gt;/${cert.primaryDomain}` }}/current/privkey.pem</span>;

    location / {
        proxy_pass <span class="c-s">http://127.0.0.1:8000</span>;
    }
}</pre>
        </CardShell>
        <CardShell title="最近检测" icon="activity" :sub="cert.lastVerifyTime ? `上次检测 ${cert.lastVerifyTime}` : '尚未检测'">
          <div class="chk">
            <div v-for="[k, st, meta, detail] in checks" :key="k" class="chk-row" :class="st"><CIcon :name="CHK_ICON[st]" /><b>{{ k }}</b><span class="meta">{{ meta }}</span><div v-if="detail" class="chk-detail">{{ detail }}</div></div>
          </div>
          <button class="btn btn-block" style="margin-top: 12px" type="button" @click="check"><CIcon name="shield-check" />立即检测</button>
        </CardShell>
      </div>
    </div>

    <Modal v-model="more.visible" title="证书操作" :sub="cert.certificateName" width="w-sm">
      <div style="display: flex; flex-direction: column; gap: 8px">
        <button v-if="!pend && $can('cert:certificate:view')" class="btn" style="justify-content: flex-start" type="button" :disabled="downloading" @click="onMore('download')"><CIcon name="download" />{{ downloading ? '正在下载…' : '下载证书（fullchain.pem）' }}</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="onMore('https')"><CIcon name="gauge" />HTTPS 连通性检测</button>
        <button class="btn" style="justify-content: flex-start" type="button" @click="toggleAuto('autoDeploy')"><CIcon name="edit" />{{ cert.autoDeploy ? '禁用自动部署' : '启用自动部署' }}</button>
        <a class="btn" style="justify-content: flex-start" @click="(more.visible = false), router.push('/log/operations')"><CIcon name="file-text" />查看操作日志</a>
        <button v-if="$can('cert:certificate:delete')" class="btn btn-danger" style="justify-content: flex-start" type="button" @click="onMore('del')"><CIcon name="trash" />删除证书</button>
      </div>
      <template #foot><button class="btn" type="button" @click="more.visible = false">关闭</button></template>
    </Modal>

    <Drawer v-model="drawer.visible" width="w-lg">
      <template #title><span class="mono">{{ drawer.d?.deployNo }}</span> <Pill v-if="drawer.d" :map="M.DEPLOY" :k="drawer.d.deployStatus" /></template>
      <template #sub>{{ drawer.d?.certName }} → {{ drawer.d?.serverName }} · {{ drawer.d?.deployTime }}</template>
      <div v-if="drawer.d" class="kv">
        <div class="kv-item"><span>版本</span><b class="mono">releases/{{ drawer.d.version }}</b></div>
        <div class="kv-item"><span>上一版本</span><b class="mono">{{ drawer.d.prevVersion ? 'releases/' + drawer.d.prevVersion : '—（首次部署）' }}</b></div>
        <div class="kv-item"><span>SHA-256 校验值</span><b><CopyText :value="drawer.d.checksum" label="校验值" /></b></div>
        <div class="kv-item"><span>触发方式</span><b>{{ drawer.d.triggeredBy || '系统' }}</b></div>
      </div>
      <template #foot><button class="btn" type="button" @click="drawer.visible = false">关闭</button></template>
    </Drawer>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="prog.steps" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
  <PageShell v-else title="证书详情" />
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
:deep(.page-title) { gap: 10px; }
:deep(.code) { white-space: pre; }
</style>
