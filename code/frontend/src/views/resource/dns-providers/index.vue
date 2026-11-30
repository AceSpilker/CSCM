<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { toast, confirm, esc } from '@/components/ui/feedback'
import { M, providerLogoOf } from '@/components/ui/status'
import { providerApi } from '@/api/resource'

const route = useRoute()
const router = useRouter()
const list = ref<any[]>([])

async function load() {
  const data: any = await providerApi.list({ page_size: 200 })
  list.value = data.list || []
}
const logoOf = providerLogoOf
const AUTH_LABEL: Record<string, string> = { token: 'API Token', ak_sk: 'AccessKey / SecretKey', service_account: 'Service Account', tsig: 'TSIG' }

/* -------------------------------------------------- 适配器注册表（docs/api.html dns-providers/types/）
   服务商类型 / 认证方式 / 凭证字段全部来自后端注册表；接口不可用时退回内置列表 */
const FALLBACK: any[] = [
  { code: 'cloudflare', name: 'Cloudflare', strategy: 'certbot_plugin', authType: 'token', fields: [{ key: 'api_token', label: 'API Token', secret: true }] },
  { code: 'aliyun', name: '阿里云 DNS', strategy: 'manual_hook', authType: 'ak_sk', fields: [{ key: 'access_key_id', label: 'AccessKey ID' }, { key: 'access_key_secret', label: 'AccessKey Secret', secret: true }] },
]
const adapters = ref<any[]>(FALLBACK)
const adapterOf = (code: string) => adapters.value.find((a) => a.code === code)
const strategyLabel = (a: any) => (a?.strategy === 'certbot_plugin' ? `官方插件 ${a.plugin}` : '内置适配器 · Hook 模式')

/* -------------------------------------------------- 表单：凭证字段按适配器动态生成 */
const dlg = reactive({
  visible: false, id: 0, saving: false, providerType: 'cloudflare', providerName: '', zoneName: '', authType: 'token',
  cred: {} as Record<string, string>, show: {} as Record<string, boolean>,
  propagationSeconds: 60, credentialExpiresAt: '', remark: '',
})
const curAdapter = computed(() => adapterOf(dlg.providerType) || adapters.value[0])
const curFields = computed<any[]>(() => curAdapter.value?.fields || [])
function openForm(row?: any) {
  dlg.cred = {}; dlg.show = {}
  Object.assign(dlg, row
    ? { visible: true, id: row.id, saving: false, providerType: row.providerType, providerName: row.providerName, zoneName: row.zoneName,
        authType: row.authType || 'token', propagationSeconds: row.propagationSeconds ?? 60, credentialExpiresAt: row.credentialExpiresAt || '', remark: row.remark || '' }
    : { visible: true, id: 0, saving: false, providerType: adapters.value[0]?.code || 'cloudflare', providerName: '', zoneName: '', authType: 'token',
        propagationSeconds: 60, credentialExpiresAt: '', remark: '' })
  if (row?.authType) dlg.authType = row.authType
}
// 切换服务商类型时同步认证方式
watch(() => dlg.providerType, (code) => { const a = adapterOf(code); if (a?.authType) dlg.authType = a.authType })

/** 按适配器字段组装凭证；返回 { credential, missing[] }（missing 为未填字段名） */
function buildCredential(adapter: any, cred: Record<string, string>) {
  const out: Record<string, string> = {}
  const missing: string[] = []
  for (const f of adapter?.fields || []) {
    const v = (cred[f.key] || '').trim()
    if (v) out[f.key] = v
    else missing.push(f.label)
  }
  return { credential: out, missing }
}
function isJsonField(f: any) { return /json$/i.test(f.key || '') }

const TEST_STEPS = ['解密凭证', '调用 API 读取 Zone', '权限检查', '创建并删除测试 TXT 记录']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '' })
async function runTest(p: any) {
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, title: '测试 DNS 凭证', sub: `${p.providerName} · ${p.zoneName || ''}`, doneText: '', failText: '' })
  try {
    const r: any = await providerApi.test(p.id)
    prog.status = 'done'
    prog.doneText = r.mode === 'live'
      ? `凭证有效（已用新凭证创建并删除测试 TXT），可用于 DNS-01 自动验证`
      : `字段校验通过（${(r.fields || []).join('、')}）；该服务商暂不支持在线探测，首次申请时验证`
  } catch (e: any) {
    prog.status = 'fail'
    prog.failAt = /解密|decrypt/i.test(e?.body?.msg || e?.message || '') ? 0 : 1
    prog.failText = e?.body?.msg || e?.message || 'API 返回 401：Token 已过期，请轮换凭证'
  } finally {
    await load()
  }
}

async function save() {
  if (!dlg.providerName.trim()) return toast.error('请填写显示名称')
  if (!dlg.zoneName.trim()) return toast.error('请填写 DNS Zone')
  const { credential, missing } = buildCredential(curAdapter.value, dlg.cred)
  if (dlg.id && Object.keys(credential).length === 0 && missing.length === curFields.value.length) {
    // 编辑且未改凭证：允许留空
  } else if (missing.length) {
    return toast.error(`请填写凭证：${missing.join('、')}`)
  }
  dlg.saving = true
  try {
    let saved: any
    const base = { providerName: dlg.providerName.trim(), providerType: dlg.providerType, zoneName: dlg.zoneName.trim().toLowerCase(),
      authType: dlg.authType, propagationSeconds: dlg.propagationSeconds,
      credentialExpiresAt: dlg.credentialExpiresAt || null, remark: dlg.remark }
    if (dlg.id) saved = await providerApi.update(dlg.id, { ...base, ...(Object.keys(credential).length ? { credential } : {}) })
    else saved = await providerApi.create({ ...base, credential })
    dlg.visible = false
    await load()
    await runTest(saved)
  } finally {
    dlg.saving = false
  }
}

/* -------------------------------------------------- 轮换（docs/modules.html：录入新凭证 → 立即测试 → 通过才替换） */
const rotate = reactive({ visible: false, saving: false, id: 0, name: '', providerType: '', cred: {} as Record<string, string>, show: {} as Record<string, boolean>, expiresAt: '' })
const rotAdapter = computed(() => adapterOf(rotate.providerType))
function openRotate(p: any) {
  Object.assign(rotate, { visible: true, saving: false, id: p.id, name: p.providerName, providerType: p.providerType, cred: {}, show: {}, expiresAt: '' })
}
async function doRotate() {
  const { credential, missing } = buildCredential(rotAdapter.value, rotate.cred)
  if (missing.length) return toast.error(`请填写新凭证：${missing.join('、')}`)
  const ok = await confirm({ title: '确认轮换凭证', okText: '测试并替换', icon: 'key', html: `将先用新凭证执行测试，<b>通过后旧凭证立即作废</b>（版本号 +1）；测试失败则保留旧凭证。` })
  if (!ok) return
  rotate.saving = true
  try {
    await providerApi.rotate(rotate.id, credential, rotate.expiresAt || null)
    rotate.visible = false
    await load()
    await runTest({ id: rotate.id, providerName: rotate.name, zoneName: '' })
  } finally {
    rotate.saving = false
  }
}

async function toggle(p: any) {
  await providerApi.update(p.id, { status: p.status === 'ENABLED' ? 'DISABLED' : 'ENABLED' })
  toast.success(p.status === 'ENABLED' ? '服务商已禁用' : '服务商已启用', p.status === 'ENABLED' ? '禁用期间不会用于新的证书申请与续期' : '')
  await load()
}
async function batchTest() {
  let n = 0
  const targets = list.value.filter((x) => x.status !== 'DISABLED')
  for (const p of targets) {
    try { await providerApi.test(p.id); n++ } catch { /* 失败项状态已回写 */ }
  }
  toast.info('DNS 凭证检测', `已检测 ${targets.length} 个服务商凭证，${n} 个通过，结果已回写至卡片`)
  await load()
}
async function remove(p: any) {
  const ok = await confirm({
    title: '删除 DNS 服务商', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除 DNS 服务商「<b>${esc(p.providerName)}</b>」？<div class="mt kv"><div class="kv-item"><span>DNS Zone</span><b class="mono">${esc(p.zoneName)}</b></div><div class="kv-item"><span>关联域名</span><b>${p.domainCount} 个</b></div></div><div class="mt notice warn"><b>不可恢复</b><div>凭证密文将一并删除；已关联域名时会被阻止。</div></div>`,
  })
  if (!ok) return
  try {
    await providerApi.remove(p.id)
    toast.success('服务商已删除', p.providerName)
  } catch (e: any) {
    toast.error('删除被阻止', e?.body?.msg || '已关联域名时会被阻止')
  }
  await load()
}

/** 凭证有效期状态：expired（已过期）/ soon（7 天内）/ ok */
function expiryState(p: any): 'expired' | 'soon' | '' {
  if (!p.credentialExpiresAt) return ''
  const days = Math.ceil((new Date(p.credentialExpiresAt).getTime() - Date.now()) / 86400000)
  if (days < 0 || p.credentialStatus === 'EXPIRED') return 'expired'
  return days <= 7 ? 'soon' : ''
}
/** 卡片标红：凭证已过期 / 7 天内到期 / 状态 ERROR（docs/modules.html） */
const cardAlert = (p: any) => expiryState(p) || (p.status === 'ERROR' ? 'error' : '')

onMounted(async () => {
  try { const r: any = await providerApi.types(); if (Array.isArray(r) && r.length) adapters.value = r } catch { /* 使用内置列表 */ }
  await load()
  if (route.query.new === '1') {
    openForm()
    router.replace({ path: route.path })
  }
})
</script>

<template>
  <PageShell title="DNS 服务商" desc="通过 DNS 服务商 API 自动创建和删除 _acme-challenge TXT 记录；凭证加密存储，仅保存在中央服务器" layout="lay-1fr-auto">
    <template #actions>
      <button class="btn" type="button" @click="batchTest"><CIcon name="target" />全量检测凭证</button>
      <button v-if="$can('resource:dnsProvider:create')" class="btn btn-primary" type="button" @click="openForm()"><CIcon name="plus" />添加服务商</button>
    </template>
    <div class="scroll-area">
      <div class="prov-grid">
        <div v-for="p in list" :key="p.id" class="prov" :class="{ 'prov-alert': cardAlert(p) }" :style="{ '--pc': logoOf(p.providerType).color }">
          <div class="prov-top">
            <span class="prov-logo" :style="{ background: logoOf(p.providerType).color }">{{ logoOf(p.providerType).short }}</span>
            <div style="flex: 1; min-width: 0">
              <div class="prov-name" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">{{ p.providerName }} <Pill :map="M.PROV" :k="p.status" /></div>
              <div class="prov-meta"><span class="mono">{{ p.zoneName }}</span><span>·</span><span>{{ strategyLabel(adapterOf(p.providerType)) }}</span></div>
            </div>
          </div>
          <div v-if="expiryState(p)" class="notice danger" style="margin-bottom: 10px"><CIcon name="alert-triangle" /><div><b>{{ expiryState(p) === 'expired' ? '凭证已过期' : '凭证将在 7 天内到期' }}</b><div>{{ expiryState(p) === 'expired' ? '已停止用于新的申请与续期，请立即轮换凭证' : `到期日 ${p.credentialExpiresAt}，请及时轮换` }}</div></div></div>
          <div class="prov-rows">
            <div class="prov-row"><span>认证方式</span><b>{{ AUTH_LABEL[p.authType] || p.authType }} <span class="tag" :class="p.credentialStatus === 'VALID' ? 'tag-green' : p.credentialStatus === 'INVALID' || p.credentialStatus === 'EXPIRED' ? 'tag-rose' : ''" style="margin-left: 4px">{{ p.credentialStatus === 'VALID' ? `已加密 · ${p.credentialMasked ? '末 ' + p.credentialMasked.length + ' 位 ' + p.credentialMasked + ' · ' : ''}v` + (p.credentialVersion || 1) : p.credentialStatus === 'INVALID' ? '已失效' : p.credentialStatus === 'EXPIRED' ? '已过期' : '未检测' }}</span></b></div>
            <div class="prov-row"><span>关联域名</span><b>{{ p.domainCount }} 个</b></div>
            <div class="prov-row"><span>凭证轮换</span><b class="mono">{{ p.credentialRotatedAt ? p.credentialRotatedAt.slice(0, 16) : '—' }}</b></div>
            <div class="prov-row"><span>凭证有效期</span><b class="mono" :style="{ color: expiryState(p) ? 'var(--red-text)' : '' }">{{ p.credentialExpiresAt || '长期有效' }}</b></div>
            <div class="prov-row"><span>传播等待</span><b>{{ p.propagationSeconds }} 秒</b></div>
            <div class="prov-row"><span>最近检测</span><b class="mono">{{ p.lastCheckTime ? p.lastCheckTime.slice(5, 16) : '—' }}</b></div>
          </div>
          <div v-if="p.remark" class="mt notice" :class="p.credentialStatus === 'INVALID' ? 'danger' : 'info'"><CIcon :name="p.credentialStatus === 'INVALID' ? 'alert-circle' : 'info'" /><div><b>{{ p.credentialStatus === 'INVALID' ? '需要处理' : '备注' }}</b><div>{{ p.remark }}</div></div></div>
          <div class="prov-foot">
            <button v-if="$can('resource:dnsProvider:rotate')" class="btn btn-sm" :class="cardAlert(p) ? 'btn-danger' : 'btn-soft'" type="button" @click="openRotate(p)"><CIcon name="key" />{{ cardAlert(p) ? '立即轮换' : '轮换凭证' }}</button>
            <button v-if="$can('resource:dnsProvider:test')" class="btn btn-sm" type="button" @click="runTest(p)"><CIcon name="target" />测试</button>
            <button v-if="$can('resource:dnsProvider:update')" class="btn btn-sm btn-icon" type="button" title="编辑" @click="openForm(p)"><CIcon name="edit" /></button>
            <button v-if="$can('resource:dnsProvider:delete')" class="btn btn-sm btn-icon" type="button" title="删除" @click="remove(p)"><CIcon name="trash" /></button>
            <button v-if="$can('resource:dnsProvider:update')" class="btn btn-sm" :class="p.status === 'ENABLED' ? '' : 'btn-soft'" style="margin-left: auto" type="button" @click="toggle(p)"><CIcon :name="p.status === 'ENABLED' ? 'pause' : 'play'" />{{ p.status === 'ENABLED' ? '禁用' : '启用' }}</button>
          </div>
        </div>
        <div class="prov prov-add" @click="openForm()"><CIcon name="plus" /><span>添加 DNS 服务商</span><span style="font-weight: 400; font-size: 12px; color: var(--t3)">{{ adapters.slice(0, 4).map((a) => a.name).join(' · ') }} …</span></div>
      </div>
    </div>
    <div class="grid g-3">
      <CardShell title="适配策略：官方插件 + 内置适配器" icon="plug">
        <ul class="bullets"><li><b>官方插件</b>：Cloudflare、Route 53、Google Cloud DNS 等使用 Certbot 官方 DNS 插件</li><li><b>内置适配器</b>：阿里云、DNSPod、华为云等无官方插件的服务商，由平台 Hook 脚本自动增删 TXT 记录</li><li>两种策略对上层完全一致，新服务商只需实现一个适配器</li></ul>
      </CardShell>
      <CardShell title="令牌与凭证安全" icon="lock">
        <ul class="bullets"><li>凭证使用平台主密钥加密后入库，API 仅返回末 4 位</li><li>支持修改、禁用与轮换；凭证到期前 7 天自动提醒</li><li>日志与任务输出中自动脱敏，不输出完整 Token</li></ul>
      </CardShell>
      <CardShell title="为什么用 DNS-01" icon="info">
        <ul class="bullets"><li>不同域名解析到不同业务服务器，HTTP-01 需要开放验证路径</li><li>DNS-01 不依赖业务服务器端口，由中央服务器统一完成验证</li><li>不允许把人工添加 TXT 记录作为自动续期方案</li></ul>
      </CardShell>
    </div>

    <!-- 添加 / 编辑 -->
    <Modal v-model="dlg.visible" :title="dlg.id ? '编辑 DNS 服务商' : '添加 DNS 服务商'" width="w-lg" sub="凭证仅在中央服务器加密保存，业务服务器不保存任何 DNS 凭证">
      <div class="form-grid">
        <div class="field full"><label>服务商类型<span class="req">*</span></label>
          <div class="radio-cards" style="grid-template-columns: repeat(3, minmax(0, 1fr)); max-height: 168px; overflow: auto">
            <div v-for="a in adapters" :key="a.code" class="rc" :class="{ active: dlg.providerType === a.code }" @click="dlg.providerType = a.code"><b>{{ a.name }}</b><span>{{ strategyLabel(a) }}</span></div>
          </div>
          <div v-if="curAdapter?.doc" class="hint">{{ curAdapter.doc }}</div></div>
        <div class="field"><label>显示名称<span class="req">*</span></label><input v-model="dlg.providerName" class="finput" placeholder="如 生产环境 Cloudflare" /></div>
        <div class="field"><label>DNS Zone<span class="req">*</span></label><input v-model="dlg.zoneName" class="finput mono" placeholder="example.com" />
          <div class="hint">Token 应限制为仅能操作该 Zone 的 DNS 记录</div></div>
        <div class="field"><label>认证方式</label>
          <select v-model="dlg.authType" class="fselect"><option v-for="(label, k) in AUTH_LABEL" :key="k" :value="k">{{ label }}</option></select></div>
        <div class="field"><label>传播等待时间</label>
          <div class="input-group"><input v-model.number="dlg.propagationSeconds" class="finput" type="number" min="10" max="600" /><span class="suffix">秒</span></div>
          <div class="hint">添加 TXT 记录后等待传播的时间</div></div>
        <div v-for="f in curFields" :key="f.key" class="field" :class="{ full: curFields.length > 1 || isJsonField(f) }">
          <label>{{ f.label }}<span v-if="!dlg.id" class="req">*</span></label>
          <div class="input-group">
            <textarea v-if="isJsonField(f)" v-model="dlg.cred[f.key]" class="ftextarea mono" rows="3" :placeholder="dlg.id ? '留空表示不修改' : '粘贴 Service Account JSON'" />
            <input v-else v-model="dlg.cred[f.key]" class="finput mono" :type="f.secret && !dlg.show[f.key] ? 'password' : 'text'" :placeholder="dlg.id ? '留空表示不修改' : f.label" autocomplete="new-password" />
            <span v-if="f.secret && !isJsonField(f)" class="suffix"><span class="link" @click="dlg.show[f.key] = !dlg.show[f.key]">{{ dlg.show[f.key] ? '隐藏' : '显示' }}</span></span>
          </div>
          <div v-if="f.secret" class="hint">保存后仅显示末 4 位，不可再次查看明文</div></div>
        <div class="field"><label>凭证有效期</label><input v-model="dlg.credentialExpiresAt" class="finput mono" type="date" />
          <div class="hint">可选，留空表示长期有效；到期前 7 天平台会提醒轮换</div></div>
        <div class="field full"><label>备注</label><textarea v-model="dlg.remark" class="ftextarea" /></div>
      </div>
      <div class="notice warn mt"><CIcon name="alert-triangle" /><div><b>最小权限原则</b><div>请创建仅具备目标 Zone「DNS 编辑」权限的专用 Token；平台日志不会输出完整 Token。</div></div></div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving" @click="save"><CIcon name="check" />{{ dlg.saving ? '保存中…' : '保存并测试凭证' }}</button>
      </template>
    </Modal>

    <!-- 轮换凭证 -->
    <Modal v-model="rotate.visible" title="轮换凭证" width="w-sm" :sub="`${rotate.name} · ${AUTH_LABEL[rotAdapter?.authType] || ''}`">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div v-for="f in rotAdapter?.fields || []" :key="f.key" class="field"><label>新 {{ f.label }}<span class="req">*</span></label>
          <div class="input-group">
            <textarea v-if="isJsonField(f)" v-model="rotate.cred[f.key]" class="ftextarea mono" rows="3" placeholder="粘贴新的 Service Account JSON" />
            <input v-else v-model="rotate.cred[f.key]" class="finput mono" :type="f.secret && !rotate.show[f.key] ? 'password' : 'text'" :placeholder="`新的 ${f.label}`" autocomplete="new-password" />
            <span v-if="f.secret && !isJsonField(f)" class="suffix"><span class="link" @click="rotate.show[f.key] = !rotate.show[f.key]">{{ rotate.show[f.key] ? '隐藏' : '显示' }}</span></span>
          </div></div>
        <div class="field"><label>凭证有效期</label><input v-model="rotate.expiresAt" class="finput mono" type="date" placeholder="可选" /></div>
      </div>
      <div class="notice warn mt"><CIcon name="alert-triangle" /><div><b>注意</b><div>保存后旧凭证立即失效；使用该服务商的域名下次续期将使用新凭证。</div></div></div>
      <template #foot>
        <button class="btn" type="button" @click="rotate.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="rotate.saving" @click="doRotate"><CIcon name="check" />{{ rotate.saving ? '测试中…' : '保存并测试' }}</button>
      </template>
    </Modal>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="TEST_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
