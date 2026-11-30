<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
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
  domains: [] as string[],
  domainInput: '',
  serverId: null as number | null,
  dnsProviderId: null as number | null,
  environment: 'staging',
  confirmProduction: false,
  autoDeploy: true,
})

const STEPS = ['基本信息', '验证方式', '确认提交']
const provider = computed(() => providers.value.find((p) => p.id === wiz.dnsProviderId))

function addDomain(raw: string) {
  const names = raw.split(/[\s,;]+/).map((n) => n.trim().toLowerCase()).filter(Boolean)
  for (const n of names) {
    if (!/^[a-z0-9.-]+\.[a-z]{2,}$/.test(n)) {
      ElMessage.warning(`域名格式不正确：${n}`)
      continue
    }
    if (!wiz.domains.includes(n)) wiz.domains.push(n)
  }
  wiz.domainInput = ''
}

function removeDomain(d: string) {
  wiz.domains = wiz.domains.filter((x) => x !== d)
}

const knownDomains = computed(() => wiz.domains.filter((d) => domains.value.some((x) => x.domainName === d)))

async function next() {
  if (step.value === 1) {
    if (!wiz.domains.length) return ElMessage.warning('请至少添加一个域名')
    if (!wiz.serverId) return ElMessage.warning('请选择目标服务器')
    step.value = 2
  } else if (step.value === 2) {
    if (!wiz.dnsProviderId) return ElMessage.warning('请选择 DNS 服务商')
    step.value = 3
    await runPrecheck()
  }
}

async function runPrecheck() {
  prechecking.value = true
  try {
    const data: any = await certApi.precheck({
      domains: wiz.domains, serverId: wiz.serverId!, dnsProviderId: wiz.dnsProviderId!, environment: wiz.environment,
    })
    checks.value = data.checks
  } finally {
    prechecking.value = false
  }
}

const preOk = computed(() => checks.value.length > 0 && checks.value.every((c) => c.ok))

async function submit() {
  if (!preOk.value) return ElMessage.warning('预检未通过，请先处理')
  if (wiz.environment === 'production') {
    await ElMessageBox.confirm(
      'Production 环境受 Let\'s Encrypt 正式速率限制约束，且需要授权。确定以 Production 环境签发吗？',
      'Production 签发确认', { type: 'warning', confirmButtonText: '已获授权，确认签发' })
    wiz.confirmProduction = true
  }
  submitting.value = true
  try {
    const res: any = await certApi.apply({
      domains: wiz.domains, serverId: wiz.serverId, dnsProviderId: wiz.dnsProviderId,
      environment: wiz.environment, confirmProduction: wiz.confirmProduction,
    })
    ElMessage.success(`任务已创建 ${res.taskNo}，正在申请（可在任务管理查看进度）`)
    router.push(`/ops/tasks/${res.taskId}`)
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  const [s, p, d] = await Promise.all([
    serverApi.list({ page_size: 100 }),
    providerApi.list({ page_size: 100 }),
    domainApi.list({ page_size: 100 }),
  ])
  servers.value = (s as any).list.filter((x: any) => x.status === 'ENABLED')
  providers.value = (p as any).list.filter((x: any) => x.status === 'ENABLED')
  domains.value = (d as any).list
  wiz.serverId = servers.value[0]?.id ?? null
  wiz.dnsProviderId = providers.value[0]?.id ?? null
})
</script>

<template>
  <PageShell title="申请证书" desc="DNS-01 验证，_acme-challenge 记录由平台自动维护；开发阶段一律使用 Staging 环境"
             back @back="router.push('/cert/certificates')">
    <template #actions>
      <el-button @click="router.push('/cert/certificates')">取消</el-button>
    </template>
    <div class="fill-grid">
      <div class="wizard-card card">
        <div class="card-head">
          <div class="steps">
            <div v-for="(s, i) in STEPS" :key="s" class="step" :class="{ active: step === i + 1, done: step > i + 1 }">
              <span class="step-no">{{ step > i + 1 ? '✓' : i + 1 }}</span>
              <span class="step-name">{{ s }}</span>
              <el-icon v-if="i < STEPS.length - 1" :size="14" style="color: var(--t4)"><ArrowRight /></el-icon>
            </div>
          </div>
        </div>
        <div class="card-body">
          <!-- 第 1 步：基本信息 -->
          <div v-if="step === 1" class="wiz-form">
            <div class="field-label">域名（主域名在前，支持 SAN 多域名）<span style="color: var(--red-text)">*</span></div>
            <div class="input w-md" style="margin-bottom: 10px">
              <el-icon :size="15"><Link /></el-icon>
              <input v-model="wiz.domainInput" placeholder="输入域名后回车添加，如 api.example.com" @keyup.enter="addDomain(wiz.domainInput)" />
            </div>
            <div class="chips" style="margin-bottom: 18px">
              <span v-for="d in wiz.domains" :key="d" class="chip active mono" @click="removeDomain(d)">
                {{ d }} <el-icon :size="11"><Close /></el-icon>
              </span>
              <span v-if="!wiz.domains.length" style="color: var(--t3); font-size: 12.5px">尚未添加域名</span>
            </div>
            <div class="field-label">目标服务器<span style="color: var(--red-text)">*</span></div>
            <el-select v-model="wiz.serverId" style="width: 100%" placeholder="证书将部署到的服务器">
              <el-option v-for="s in servers" :key="s.id" :value="s.id" :label="`${s.serverName}（${s.host}）`" />
            </el-select>
          </div>

          <!-- 第 2 步：验证方式 -->
          <div v-if="step === 2" class="wiz-form">
            <div class="field-label">验证方式</div>
            <div class="verify-card">
              <span class="dot dot-blue" />
              <div>
                <b>DNS-01 验证（唯一支持）</b>
                <div class="sub">由平台通过 DNS 服务商 API 自动创建 / 清理 _acme-challenge TXT 记录，业务服务器无需开放 80/443。</div>
              </div>
              <el-tag type="primary">自动</el-tag>
            </div>
            <div class="field-label" style="margin-top: 16px">DNS 服务商<span style="color: var(--red-text)">*</span></div>
            <el-select v-model="wiz.dnsProviderId" style="width: 100%">
              <el-option v-for="p in providers" :key="p.id" :value="p.id"
                         :label="`${p.providerName}（${p.zoneName} · 凭证${p.credentialStatus === 'VALID' ? '有效' : '未检测'}）`" />
            </el-select>
            <div v-if="provider" class="notice-tip" style="margin-top: 12px">
              <span class="dot dot-blue" style="margin-top: 5px" />
              <div>所选服务商须能管理全部待签域名所在 Zone（当前 Zone：<b class="mono">{{ provider.zoneName }}</b>）。</div>
            </div>
          </div>

          <!-- 第 3 步：确认提交 -->
          <div v-if="step === 3" class="wiz-form">
            <div class="field-label">申请信息确认</div>
            <div class="confirm-box">
              <div><span>域名</span><b class="mono">{{ wiz.domains.join('、') }}</b></div>
              <div><span>目标服务器</span><b>{{ servers.find((s) => s.id === wiz.serverId)?.serverName }}</b></div>
              <div><span>DNS 服务商</span><b>{{ provider?.providerName }}（{{ provider?.zoneName }}）</b></div>
              <div>
                <span>ACME 环境</span>
                <b>
                  <span class="pill" :class="wiz.environment === 'staging' ? 'pill-blue' : 'pill-rose'">
                    <span class="dot" />{{ wiz.environment === 'staging' ? 'Staging（测试）' : 'Production（正式）' }}
                  </span>
                </b>
              </div>
              <div><span>自动部署</span><b>{{ wiz.autoDeploy ? '签发后自动部署' : '手动部署' }}</b></div>
            </div>
            <div class="field-label" style="margin-top: 16px">
              实时预检
              <el-button v-if="!prechecking" size="small" link type="primary" @click="runPrecheck">重新检测</el-button>
            </div>
            <div v-loading="prechecking" class="checks">
              <div v-for="c in checks" :key="c.item" class="check-row">
                <span class="dot" :class="c.ok ? 'dot-green' : 'dot-red'" />
                <span class="check-name">{{ c.item }}</span>
                <span class="check-detail" :style="{ color: c.ok ? 'var(--t2)' : 'var(--red-text)' }">{{ c.detail }}</span>
                <el-icon :size="14" :style="{ color: c.ok ? 'var(--green)' : 'var(--red)' }">
                  <CircleCheck v-if="c.ok" /><CircleClose v-else />
                </el-icon>
              </div>
            </div>
            <el-checkbox v-if="wiz.environment === 'production'" v-model="wiz.confirmProduction"
                         style="margin-top: 12px; color: var(--red-text)">
              我已获授权，确认以 Production 环境签发（受正式速率限制约束）
            </el-checkbox>
          </div>
        </div>
        <div class="card-foot">
          <el-button v-if="step > 1" @click="step--">上一步</el-button>
          <div class="spacer" />
          <el-button v-if="step < 3" type="primary" @click="next">下一步</el-button>
          <el-button v-else type="primary" :loading="submitting" :disabled="!preOk" @click="submit">
            提交申请（Staging）
          </el-button>
        </div>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.fill-grid { display: grid; min-height: 0; grid-template-rows: minmax(0, 1fr); }
.wiz-form { max-width: 640px; }
.field-label { font-size: 13px; font-weight: 650; color: var(--t2); margin-bottom: 8px; }
.steps { display: flex; align-items: center; gap: 12px; }
.step { display: flex; align-items: center; gap: 8px; color: var(--t3); font-size: 13.5px; }
.step-no {
  width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
  background: var(--surface-3); color: var(--t3); font-weight: 700; font-size: 12.5px;
}
.step.active { color: var(--p-strong); font-weight: 650; }
.step.active .step-no { background: var(--p-grad); color: #fff; box-shadow: var(--sh-p); }
.step.done { color: var(--green-text); }
.step.done .step-no { background: var(--green-weak); color: var(--green-text); }
.verify-card {
  display: flex; align-items: center; gap: 12px; padding: 14px 16px;
  border: 1px solid var(--border); border-radius: 12px; background: var(--surface-2);
}
.verify-card .sub { font-size: 12.5px; color: var(--t2); margin-top: 3px; }
.confirm-box { display: grid; gap: 8px; }
.confirm-box > div {
  display: flex; justify-content: space-between; gap: 12px; padding: 9px 14px;
  background: var(--surface-2); border-radius: 9px; font-size: 13px;
}
.confirm-box span { color: var(--t3); }
.checks { display: grid; gap: 6px; }
.check-row {
  display: grid; grid-template-columns: 10px auto minmax(0, 1fr) 20px; align-items: center; gap: 10px;
  padding: 9px 14px; border: 1px solid var(--border); border-radius: 9px; font-size: 13px;
}
.check-name { font-weight: 600; }
.check-detail { color: var(--t2); text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
