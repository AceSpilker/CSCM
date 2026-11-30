<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { toast, confirm } from '@/components/ui/feedback'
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

/* -------------------------------------------------- 表单（原型 providerForm） */
const TYPES: [string, string, string][] = [
  ['cloudflare', 'Cloudflare', '官方插件 dns-cloudflare'], ['aliyun', '阿里云解析', '内置适配器 · Hook 模式'],
  ['dnspod', 'DNSPod / 腾讯云', '内置适配器 · Hook 模式'], ['huaweicloud', '华为云 DNS', '内置适配器 · Hook 模式'],
  ['route53', 'Amazon Route 53', '官方插件 dns-route53'], ['rfc2136', 'RFC 2136（TSIG）', '官方插件 dns-rfc2136'],
]
const dlg = reactive({
  visible: false, id: 0, saving: false, providerType: 'cloudflare', providerName: '', zoneName: '', authType: 'token',
  apiToken: '', accessKey: '', secretKey: '', showSecret: false, propagationSeconds: 60, credentialExpiresAt: '', remark: '',
})
function openForm(row?: any) {
  Object.assign(dlg, row
    ? { visible: true, id: row.id, saving: false, providerType: row.providerType, providerName: row.providerName, zoneName: row.zoneName,
        authType: row.authType === 'ak_sk' ? 'aksk' : 'token', apiToken: '', accessKey: '', secretKey: '', showSecret: false,
        propagationSeconds: row.propagationSeconds ?? 60, credentialExpiresAt: row.credentialExpiresAt || '', remark: row.remark || '' }
    : { visible: true, id: 0, saving: false, providerType: 'cloudflare', providerName: '', zoneName: '', authType: 'token', apiToken: '',
        accessKey: '', secretKey: '', showSecret: false, propagationSeconds: 60, credentialExpiresAt: '', remark: '' })
}
const typeLabel = computed(() => TYPES.find((t) => t[0] === dlg.providerType)?.[1] || dlg.providerType)

/** 凭证 JSON：token → {apiToken}；AK/SK → {accessKey, secretKey}（services/dns.py 接受的别名键） */
function credential(): Record<string, string> | null {
  if (dlg.authType === 'aksk') {
    if (!dlg.accessKey.trim() || !dlg.secretKey.trim()) return null
    return { accessKey: dlg.accessKey.trim(), secretKey: dlg.secretKey.trim() }
  }
  return dlg.apiToken.trim() ? { apiToken: dlg.apiToken.trim() } : null
}

const TEST_STEPS = ['解密凭证', '调用 API 读取 Zone', '权限检查', '创建并删除测试 TXT 记录']
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, title: '', sub: '', doneText: '', failText: '' })
async function runTest(p: any) {
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, title: '测试 DNS 凭证', sub: `${p.providerName} · ${p.zoneName}`, doneText: '', failText: '' })
  try {
    const r: any = await providerApi.test(p.id)
    prog.status = 'done'
    prog.doneText = `凭证有效（字段：${(r.fields || []).join('、')}），可用于 DNS-01 自动验证`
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
  const cred = dlg.id ? (credential() ?? undefined) : credential()
  if (cred === null) return toast.error(dlg.authType === 'aksk' ? '请填写 AccessKey 与 SecretKey' : '请填写 API Token')
  dlg.saving = true
  try {
    let saved: any
    const base = { providerName: dlg.providerName.trim(), providerType: dlg.providerType, zoneName: dlg.zoneName.trim().toLowerCase(),
      authType: dlg.authType === 'aksk' ? 'ak_sk' : 'token', propagationSeconds: dlg.propagationSeconds,
      credentialExpiresAt: dlg.credentialExpiresAt || null, remark: dlg.remark }
    if (dlg.id) saved = await providerApi.update(dlg.id, { ...base, credential: cred })
    else saved = await providerApi.create({ ...base, credential: cred })
    dlg.visible = false
    await load()
    await runTest(saved)
  } finally {
    dlg.saving = false
  }
}

/* -------------------------------------------------- 轮换 */
const rotate = reactive({ visible: false, saving: false, id: 0, name: '', type: 'token', value: '', ak: '', sk: '', expiresAt: '' })
function openRotate(p: any) {
  Object.assign(rotate, { visible: true, saving: false, id: p.id, name: p.providerName, type: p.authType === 'ak_sk' ? 'aksk' : 'token', value: '', ak: '', sk: '', expiresAt: '' })
}
async function doRotate() {
  const cred = rotate.type === 'aksk'
    ? (rotate.ak.trim() && rotate.sk.trim() ? { accessKey: rotate.ak.trim(), secretKey: rotate.sk.trim() } : null)
    : (rotate.value.trim() ? { apiToken: rotate.value.trim() } : null)
  if (!cred) return toast.error('请填写新凭证')
  rotate.saving = true
  try {
    await providerApi.rotate(rotate.id, cred)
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
  for (const p of list.value.filter((x) => x.status === 'ENABLED')) {
    try { await providerApi.test(p.id); n++ } catch { /* 失败项状态已回写 */ }
  }
  toast.info('DNS 凭证检测', `已检测 ${n} 个服务商凭证，结果已回写至卡片`)
  await load()
}
async function remove(p: any) {
  const ok = await confirm({
    title: '删除 DNS 服务商', danger: true, okText: '确认删除', icon: 'trash',
    html: `删除 DNS 服务商「<b>${p.providerName}</b>」？<div class="mt kv"><div class="kv-item"><span>DNS Zone</span><b class="mono">${p.zoneName}</b></div><div class="kv-item"><span>关联域名</span><b>${p.domainCount} 个</b></div></div>`,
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

onMounted(async () => {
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
        <div v-for="p in list" :key="p.id" class="prov" :style="{ '--pc': logoOf(p.providerType).color }">
          <div class="prov-top">
            <span class="prov-logo" :style="{ background: logoOf(p.providerType).color }">{{ logoOf(p.providerType).short }}</span>
            <div style="flex: 1; min-width: 0">
              <div class="prov-name" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">{{ p.providerName }} <Pill :map="M.PROV" :k="p.status" /></div>
              <div class="prov-meta"><span class="mono">{{ p.zoneName }}</span><span>·</span><span>{{ logoOf(p.providerType).plugin }}</span></div>
            </div>
          </div>
          <div class="prov-rows">
            <div class="prov-row"><span>认证方式</span><b>{{ p.authType === 'ak_sk' ? 'AccessKey / SecretKey' : 'API Token' }} <span class="tag" :class="p.credentialStatus === 'VALID' ? 'tag-green' : p.credentialStatus === 'INVALID' ? 'tag-rose' : ''" style="margin-left: 4px">{{ p.credentialStatus === 'VALID' ? '已加密 · v' + (p.credentialVersion || 1) : p.credentialStatus === 'INVALID' ? '已失效' : '未检测' }}</span></b></div>
            <div class="prov-row"><span>关联域名</span><b>{{ p.domainCount }} 个</b></div>
            <div class="prov-row"><span>凭证轮换</span><b class="mono">{{ p.credentialRotatedAt ? p.credentialRotatedAt.slice(0, 16) : '—' }}</b></div>
            <div v-if="p.credentialExpiresAt" class="prov-row"><span>凭证有效期</span><b class="mono" :style="{ color: new Date(p.credentialExpiresAt) < new Date() ? 'var(--red-text)' : '' }">{{ p.credentialExpiresAt }}</b></div>
            <div v-else class="prov-row"><span>传播等待</span><b>{{ p.propagationSeconds }} 秒</b></div>
            <div class="prov-row"><span>最近检测</span><b class="mono">{{ p.lastCheckTime ? p.lastCheckTime.slice(5, 16) : '—' }}</b></div>
          </div>
          <div v-if="p.remark" class="mt notice" :class="p.credentialStatus === 'INVALID' ? 'danger' : 'info'"><CIcon :name="p.credentialStatus === 'INVALID' ? 'alert-circle' : 'info'" /><div><b>{{ p.credentialStatus === 'INVALID' ? '需要处理' : '备注' }}</b><div>{{ p.remark }}</div></div></div>
          <div class="prov-foot">
            <button v-if="$can('resource:dnsProvider:rotate')" class="btn btn-sm" :class="p.credentialStatus === 'INVALID' ? 'btn-danger' : 'btn-soft'" type="button" @click="openRotate(p)"><CIcon name="key" />{{ p.credentialStatus === 'INVALID' ? '立即轮换' : '轮换凭证' }}</button>
            <button v-if="$can('resource:dnsProvider:test')" class="btn btn-sm" type="button" @click="runTest(p)"><CIcon name="target" />测试</button>
            <button v-if="$can('resource:dnsProvider:update')" class="btn btn-sm btn-icon" type="button" title="编辑" @click="openForm(p)"><CIcon name="edit" /></button>
            <button v-if="$can('resource:dnsProvider:delete')" class="btn btn-sm btn-icon" type="button" title="删除" @click="remove(p)"><CIcon name="trash" /></button>
            <button v-if="$can('resource:dnsProvider:update')" class="btn btn-sm" :class="p.status === 'ENABLED' ? '' : 'btn-soft'" style="margin-left: auto" type="button" @click="toggle(p)"><CIcon :name="p.status === 'ENABLED' ? 'pause' : 'play'" />{{ p.status === 'ENABLED' ? '禁用' : '启用' }}</button>
          </div>
        </div>
        <div class="prov prov-add" @click="openForm()"><CIcon name="plus" /><span>添加 DNS 服务商</span><span style="font-weight: 400; font-size: 12px; color: var(--t3)">Cloudflare · 阿里云 · DNSPod · 华为云 · RFC2136 …</span></div>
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
        <div class="field full"><label>服务商<span class="req">*</span></label>
          <div class="radio-cards" style="grid-template-columns: repeat(3, minmax(0, 1fr))">
            <div v-for="[v, label, sub] in TYPES" :key="v" class="rc" :class="{ active: dlg.providerType === v }" @click="dlg.providerType = v"><b>{{ label }}</b><span>{{ sub }}</span></div>
          </div></div>
        <div class="field"><label>显示名称<span class="req">*</span></label><input v-model="dlg.providerName" class="finput" placeholder="如 生产环境 Cloudflare" /></div>
        <div class="field"><label>DNS Zone<span class="req">*</span></label><input v-model="dlg.zoneName" class="finput mono" placeholder="example.com" />
          <div class="hint">Token 应限制为仅能操作该 Zone 的 DNS 记录</div></div>
        <div class="field"><label>认证方式</label>
          <select v-model="dlg.authType" class="fselect"><option value="token">API Token（推荐）</option><option value="aksk">AccessKey / SecretKey</option></select></div>
        <div class="field"><label>{{ dlg.authType === 'aksk' ? 'AccessKey' : 'API Token' }}<span v-if="!dlg.id" class="req">*</span></label>
          <div class="input-group">
            <input v-if="dlg.authType !== 'aksk'" v-model="dlg.apiToken" class="finput mono" :type="dlg.showSecret ? 'text' : 'password'" :placeholder="dlg.id ? '留空表示不修改' : '输入后加密存储'" />
            <input v-else v-model="dlg.accessKey" class="finput mono" :placeholder="dlg.id ? '留空表示不修改' : 'AccessKey ID'" />
            <span class="suffix"><span class="link" v-if="dlg.authType !== 'aksk'" @click="dlg.showSecret = !dlg.showSecret">{{ dlg.showSecret ? '隐藏' : '显示' }}</span></span>
          </div>
          <div class="hint">保存后仅显示末 4 位，不可再次查看明文</div></div>
        <div v-if="dlg.authType === 'aksk'" class="field"><label>SecretKey<span v-if="!dlg.id" class="req">*</span></label>
          <div class="input-group"><input v-model="dlg.secretKey" class="finput mono" :type="dlg.showSecret ? 'text' : 'password'" :placeholder="dlg.id ? '留空表示不修改' : 'SecretKey'" /><span class="suffix"><span class="link" @click="dlg.showSecret = !dlg.showSecret">{{ dlg.showSecret ? '隐藏' : '显示' }}</span></span></div></div>
        <div class="field"><label>传播等待时间</label>
          <div class="input-group"><input v-model.number="dlg.propagationSeconds" class="finput" type="number" min="10" max="600" /><span class="suffix">秒</span></div>
          <div class="hint">添加 TXT 记录后等待传播的时间</div></div>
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
    <Modal v-model="rotate.visible" title="轮换凭证" width="w-sm" :sub="`${rotate.name} · ${rotate.type === 'aksk' ? 'AccessKey / SecretKey' : 'API Token'}`">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div v-if="rotate.type !== 'aksk'" class="field"><label>新 API Token<span class="req">*</span></label><input v-model="rotate.value" class="finput mono" type="password" placeholder="粘贴新的凭证" /></div>
        <template v-else>
          <div class="field"><label>新 AccessKey<span class="req">*</span></label><input v-model="rotate.ak" class="finput mono" placeholder="AccessKey ID" /></div>
          <div class="field"><label>新 SecretKey<span class="req">*</span></label><input v-model="rotate.sk" class="finput mono" type="password" placeholder="SecretKey" /></div>
        </template>
        <div class="field"><label>凭证有效期</label><input v-model="rotate.expiresAt" class="finput mono" type="date" placeholder="可选" /></div>
      </div>
      <div class="notice warn mt"><CIcon name="alert-triangle" /><div><b>注意</b><div>保存后旧凭证立即失效；使用该服务商的域名下次续期将使用新凭证。</div></div></div>
      <template #foot>
        <button class="btn" type="button" @click="rotate.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="rotate.saving" @click="doRotate"><CIcon name="check" />保存并测试</button>
      </template>
    </Modal>

    <StepProgress v-model="prog.visible" :title="prog.title" :sub="prog.sub" :steps="TEST_STEPS" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
