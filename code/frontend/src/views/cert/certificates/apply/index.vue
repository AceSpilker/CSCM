<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { toast, taskToast, esc } from '@/components/ui/feedback'
import { certApi } from '@/api/cert'
import { domainApi, providerApi, serverApi } from '@/api/resource'

const router = useRouter()
const step = ref(1)
const servers = ref<any[]>([])
const providers = ref<any[]>([])
const domains = ref<any[]>([])
const checks = ref<any[]>([])
const prechecking = ref(false)
const submitting = ref(false)

const wiz = reactive({
  primary: '', sanInput: '', sans: [] as string[], certificateName: '', environment: 'staging', acmeEmail: '',
  serverId: null as number | null, dnsProviderId: null as number | null, autoRenew: true, autoDeploy: true,
})
const STEPS = ['基本信息', '验证与部署', '确认并提交']

const server = computed(() => servers.value.find((s) => s.id === wiz.serverId) || null)
const provider = computed(() => providers.value.find((p) => p.id === wiz.dnsProviderId) || null)
/** 根据主域名后缀自动匹配 DNS 服务商（原型 hint） */
const provHint = computed(() => {
  const p = providers.value.find((x) => wiz.primary && (wiz.primary.endsWith('.' + x.zoneName) || wiz.primary === x.zoneName))
  if (p && wiz.dnsProviderId == null) wiz.dnsProviderId = p.id
  return p
})

function onSanKey(e: KeyboardEvent) {
  const v = wiz.sanInput.trim().replace(/,$/, '').toLowerCase()
  if (e.key === 'Enter' || e.key === ',') {
    e.preventDefault()
    if (v && !wiz.sans.includes(v)) {
      if (!/^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/.test(v)) return toast.warn(`域名格式不正确：${v}`)
      wiz.sans.push(v)
    }
    wiz.sanInput = ''
  } else if (e.key === 'Backspace' && !wiz.sanInput && wiz.sans.length) wiz.sans.pop()
}

function next() {
  if (step.value === 1) {
    if (!/^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/.test(wiz.primary.trim())) return toast.error('主域名格式不正确', '请输入完整域名，例如 api.example.com')
    step.value = 2
  } else if (step.value === 2) {
    if (!server.value || !provider.value) return toast.error('请选择目标服务器与 DNS 服务商')
    step.value = 3
    runPrecheck()
  }
}

async function runPrecheck() {
  prechecking.value = true
  try {
    const data: any = await certApi.precheck({
      domains: [wiz.primary, ...wiz.sans], serverId: wiz.serverId!, dnsProviderId: wiz.dnsProviderId!, environment: wiz.environment,
    })
    checks.value = data.checks
  } finally {
    prechecking.value = false
  }
}
const preOk = computed(() => checks.value.length > 0 && checks.value.every((c: any) => c.ok))

const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, doneText: '', failText: '', taskId: 0 })
/** 提交成功后关闭弹窗 → 跳转任务详情（原型 onDone） */
function onProgClose(v: boolean) {
  prog.visible = v
  if (!v && prog.status === 'done' && prog.taskId) router.push(`/ops/tasks/${prog.taskId}`)
}
const SUBMIT_STEPS = ['校验域名与关联配置', '检查 DNS 服务商凭证', '检查 ACME 账户', '创建证书申请任务']
async function submit() {
  if (!preOk.value) return toast.warn('预检未通过，请先处理')
  if (wiz.environment === 'production') {
    const { confirm } = await import('@/components/ui/feedback')
    const ok = await confirm({ title: 'Production 签发确认', tone: 'amber', icon: 'alert-triangle', okText: '已获授权，确认签发',
      text: 'Production 环境受 Let\'s Encrypt 正式速率限制约束，且需要授权。确定以 Production 环境签发吗？' })
    if (!ok) return
  }
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, doneText: '', failText: '', taskId: 0 })
  submitting.value = true
  try {
    await new Promise((r) => setTimeout(r, 900))
    const res: any = await certApi.apply({
      domains: [wiz.primary.trim(), ...wiz.sans], serverId: wiz.serverId, dnsProviderId: wiz.dnsProviderId,
      environment: wiz.environment, confirmProduction: wiz.environment === 'production',
      certificateName: wiz.certificateName.trim(), acmeEmail: wiz.acmeEmail.trim(),
      autoRenew: wiz.autoRenew, autoDeploy: wiz.autoDeploy,
    })
    prog.taskId = res.taskId
    prog.status = 'done'
    prog.doneText = `任务 ${res.taskNo} 已进入队列，签发后将自动部署`
  } catch (e: any) {
    prog.status = 'fail'
    prog.failAt = 1
    prog.failText = e?.body?.msg || e?.message || '预检未通过，请返回上一步修正配置'
  } finally {
    submitting.value = false
  }
}

const FLOW: [string, string][] = [
  ['解析域名', '格式、唯一性、归属'], ['DNS-01 验证', '自动添加 TXT 记录'], ['签发证书', "Let's Encrypt"], ['解析入库', '序列号 / 指纹 / 有效期'],
  ['创建部署任务', 'SSH 安全分发'], ['Nginx 检查与 Reload', '失败自动回滚'], ['HTTPS 健康检查', '更新部署状态'],
]

onMounted(async () => {
  const [s, p, d]: any[] = await Promise.all([
    serverApi.list({ page_size: 100 }), providerApi.list({ page_size: 100 }), domainApi.list({ page_size: 200 }),
  ])
  servers.value = (s.list || []).filter((x: any) => x.status !== 'ERROR')
  providers.value = (p.list || []).filter((x: any) => x.status === 'ENABLED')
  domains.value = d.list || []
  wiz.serverId = servers.value[0]?.id ?? null
})
</script>

<template>
  <PageShell title="申请证书" desc="通过 Certbot 以 DNS-01 方式申请 Let's Encrypt 证书，签发后自动创建部署任务">
    <div class="detail-grid">
      <!-- 左：向导卡（步骤头 / 表单体滚动 / 底部按钮固定） -->
      <section class="card wizard-card">
        <div class="card-head">
          <div class="steps">
            <template v-for="(s, i) in STEPS" :key="s">
              <div v-if="i" class="step-line" :class="{ done: step > i }" />
              <div class="step" :class="{ active: step === i + 1, done: step > i + 1 }"><i><CIcon v-if="step > i + 1" name="check" />{{ step > i + 1 ? '' : i + 1 }}</i>{{ s }}</div>
            </template>
          </div>
        </div>
        <div class="card-body">
          <!-- 第 1 步：基本信息 -->
          <div v-if="step === 1" class="form-grid">
            <div class="field full"><label>主域名<span class="req">*</span></label>
              <div class="input-group">
                <input v-model="wiz.primary" class="finput mono" placeholder="如 api.example.com" />
                <span class="suffix"><select class="fselect" style="border: 0; height: 26px; font-size: 12px; padding: 0 22px 0 6px; background-position: right 2px center; width: 150px" @change="wiz.primary = ($event.target as HTMLSelectElement).value">
                  <option value="">从域名库选择</option>
                  <option v-for="d in domains.filter((x: any) => !x.certId)" :key="d.id" :value="d.domainName">{{ d.domainName }}</option>
                </select></span>
              </div>
              <div class="hint">证书的主域名（CN）；需已在「域名管理」中登记且未被其他证书覆盖</div></div>
            <div class="field full"><label>SAN 域名</label>
              <div class="tag-input">
                <span v-for="(x, i) in wiz.sans" :key="x" class="tag">{{ x }}<span class="link" style="margin-left: 4px; color: inherit; opacity: .7" @click="wiz.sans.splice(i, 1)">×</span></span>
                <input v-model="wiz.sanInput" placeholder="输入域名后回车添加，可添加多个" @keydown="onSanKey" />
              </div>
              <div class="hint">可留空。同一证书内的所有域名必须属于同一台服务器，保证每台服务器私钥独立</div></div>
            <div class="field full"><label>证书名称</label><input v-model="wiz.certificateName" class="finput" placeholder="留空则自动使用主域名" /></div>
            <div class="field full"><label>ACME 环境</label>
              <div class="radio-cards">
                <div class="rc" :class="{ active: wiz.environment === 'production' }" @click="wiz.environment = 'production'"><b>Production</b><span>正式证书，受速率限制保护</span></div>
                <div class="rc" :class="{ active: wiz.environment === 'staging' }" @click="wiz.environment = 'staging'"><b>Staging</b><span>测试证书，不受信任但不受限额影响，首次建议使用</span></div>
              </div></div>
            <div class="field full"><label>ACME 账户邮箱</label><input v-model="wiz.acmeEmail" class="finput mono" placeholder="ops@example.com" />
              <div class="hint">用于接收 Let's Encrypt 到期提醒与账户通知（留空使用系统配置）</div></div>
          </div>

          <!-- 第 2 步：验证与部署 -->
          <div v-else-if="step === 2" class="form-grid">
            <div class="field"><label>目标服务器<span class="req">*</span></label>
              <select v-model.number="wiz.serverId" class="fselect"><option v-for="s in servers" :key="s.id" :value="s.id">{{ s.serverName }} · {{ s.host }} · {{ s.sshStatus === 'ONLINE' ? '在线' : '离线' }}</option></select>
              <div class="hint">证书私钥仅分发到该服务器</div></div>
            <div class="field"><label>DNS 服务商<span class="req">*</span></label>
              <select v-model.number="wiz.dnsProviderId" class="fselect"><option v-for="p in providers" :key="p.id" :value="p.id">{{ p.providerName }} · Zone {{ p.zoneName }}</option></select>
              <div class="hint" id="provHint"><template v-if="provHint">已根据 <b class="mono">{{ provHint.zoneName }}</b> 自动匹配「{{ provHint.providerName }}」</template><span v-else style="color: var(--amber-text)">未找到匹配的 DNS Zone，请手动选择</span></div></div>
            <div class="full" style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px">
              <div class="switch-row"><div><b>自动续期</b><span>每日由 certbot renew 自动判断</span></div><button class="switch" :class="{ on: wiz.autoRenew }" type="button" @click="wiz.autoRenew = !wiz.autoRenew" /></div>
              <div class="switch-row"><div><b>自动部署</b><span>签发 / 续期成功后自动下发并 reload</span></div><button class="switch" :class="{ on: wiz.autoDeploy }" type="button" @click="wiz.autoDeploy = !wiz.autoDeploy" /></div>
            </div>
            <div class="full notice info"><CIcon name="info" /><div><b>续期与到期预警是两个独立机制</b><div>进入预警区间不代表续期失败；平台每天执行续期检查，证书在剩余有效期不足 1/3 时由 Certbot 自动续期。</div></div></div>
          </div>

          <!-- 第 3 步：确认并提交 -->
          <template v-else>
            <div class="kv">
              <div class="kv-item"><span>主域名</span><b class="mono">{{ wiz.primary }}</b></div>
              <div class="kv-item"><span>SAN 域名</span><b class="mono">{{ wiz.sans.length ? wiz.sans.join(', ') : '无' }}</b></div>
              <div class="kv-item"><span>ACME 环境</span><b>{{ wiz.environment === 'production' ? 'Production' : 'Staging' }}</b></div>
              <div class="kv-item"><span>目标服务器</span><b>{{ server?.serverName || '—' }}</b></div>
              <div class="kv-item"><span>DNS 服务商</span><b>{{ provider?.providerName || '—' }}</b></div>
              <div class="kv-item"><span>自动化</span><b>{{ [wiz.autoRenew ? '自动续期' : '', wiz.autoDeploy ? '自动部署' : ''].filter(Boolean).join(' · ') || '手动' }}</b></div>
              <div class="kv-item"><span>私钥类型</span><b>ECDSA P-256（Certbot 默认）</b></div>
              <div class="kv-item"><span>部署目录</span><b class="mono">{{ server?.sslBasePath || '/etc/nginx/ssl' }}/{{ wiz.primary || '<域名>' }}</b></div>
            </div>
            <div class="mt">
              <div class="setting-title" style="font-size: 13px; margin-bottom: 8px"><CIcon name="target" />提交前预检</div>
              <div class="chk">
                <div v-for="c in checks" :key="c.item" class="chk-row" :class="c.ok ? 'ok' : 'fail'"><CIcon :name="c.ok ? 'check-circle' : 'x-circle'" /><b>{{ c.item }}</b><span class="meta" :style="c.ok ? '' : 'color: var(--red-text)'">{{ c.detail }}</span></div>
                <div v-if="prechecking" class="chk-row run"><CIcon name="refresh" class="spin" /><b>正在检测…</b><span class="meta">执行中…</span></div>
              </div>
            </div>
          </template>
        </div>
        <div class="card-foot">
          <button class="btn" type="button" @click="router.push('/cert/certificates')">取消</button>
          <span class="spacer" />
          <button v-if="step > 1" class="btn" type="button" @click="step--"><CIcon name="arrow-left" />上一步</button>
          <button v-if="step < 3" class="btn btn-primary" type="button" @click="next">下一步<CIcon name="arrow-right" /></button>
          <button v-else class="btn btn-lg btn-primary" type="button" :disabled="!preOk || submitting" @click="submit"><CIcon name="send" />提交申请</button>
        </div>
      </section>

      <!-- 右：流程说明列 -->
      <div class="col">
        <CardShell title="申请流程" icon="list-checks">
          <div class="tl">
            <div v-for="(f, i) in FLOW" :key="f[0]" class="tl-item" :class="{ info: i < 3 }"><div class="tl-title" style="font-size: 13px">{{ f[0] }}</div><div class="tl-desc">{{ f[1] }}</div></div>
          </div>
        </CardShell>
        <CardShell title="Let's Encrypt 速率限制" icon="info">
          <ul class="bullets"><li>同一组域名每周最多 <b>5</b> 张重复证书</li><li>每个注册域名每周最多 <b>50</b> 张</li><li>每个账户每小时最多 <b>10</b> 次验证失败</li><li>开发测试请使用 <b>Staging</b> 环境</li></ul>
        </CardShell>
      </div>
    </div>

    <StepProgress v-model="prog.visible" title="正在提交申请" :sub="wiz.primary" :steps="SUBMIT_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText"
                  @update:model-value="onProgClose" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
