<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { systemApi } from '@/api/auth'

interface ConfigRow { id: number; key: string; name: string; value: string; isBuiltin: boolean }

/** 分组规则（docs/modules.html 系统配置）：按参数键前缀归入原型六个区块 */
const SECTIONS = [
  { key: 'general', icon: 'settings', title: '基本设置', desc: '平台名称、登录保护与展示偏好', match: (k: string) => k.startsWith('sys.') },
  { key: 'acme', icon: 'award', title: 'ACME 与证书', desc: "Let's Encrypt 环境、账户、密钥与续期参数", match: (k: string) => k.startsWith('cert.acme.') || k.startsWith('cert.renew.') },
  { key: 'storage', icon: 'database', title: '存储与保留', desc: 'Certbot 目录、版本保留与日志保留', match: (k: string) => k.startsWith('storage.') || k.startsWith('retention.') },
  { key: 'deploy', icon: 'send', title: '部署策略', desc: '并发、健康检查与回滚策略', match: (k: string) => k.startsWith('cert.deploy.') },
  { key: 'ssh', icon: 'key', title: 'SSH 连接', desc: '连接超时与 Host Key 策略（界面不提供放宽选项）', match: (k: string) => k.startsWith('ssh.') },
  { key: 'monitor', icon: 'bell', title: '监控告警', desc: '到期预警阈值与告警静默', match: (k: string) => k.startsWith('cert.expiry.') || k.startsWith('alert.') },
  { key: 'security', icon: 'lock', title: '安全与审计', desc: '密码策略与地址白名单', match: (k: string) => k.startsWith('password.') || k.startsWith('security.') },
]
const showSecret = reactive<Record<number, boolean>>({})
const isSecret = (c: ConfigRow) => /password/i.test(c.key) && !/min/i.test(c.key)
const SENSITIVE = ['cert.acme.environment', 'ssh.host_key_policy', 'cert.deploy.auto_rollback', 'sys.login.captchaEnabled', 'security.allow_cidrs']

const list = ref<ConfigRow[]>([])
const draft = reactive<Record<number, string>>({})
const cur = ref(0)
const saving = ref(false)

const section = computed(() => SECTIONS[cur.value])
const rows = computed(() => list.value.filter((c) => section.value.match(c.key)))
const dirty = computed(() => rows.value.filter((c) => (draft[c.id] ?? c.value) !== c.value))

const isBool = (v: string) => v === 'true' || v === 'false'
const isMono = (c: ConfigRow) => /^\/|^[a-z]+:\/\//.test(c.value) || /Dir$|Path$|email|cidrs/.test(c.key)
/** 选项型参数（取值受限）用下拉，避免手输错误 */
const CHOICES: Record<string, [string, string][]> = {
  'cert.acme.environment': [['staging', 'Staging（测试环境）'], ['production', 'Production（正式环境）']],
  'cert.acme.key_type': [['ecdsa', 'ECDSA'], ['rsa', 'RSA 2048']],
  'ssh.host_key_policy': [['strict', 'strict（严格校验，推荐）']],
}
const hintOf = (c: ConfigRow) => (c.key === 'cert.acme.environment' ? '开发联调必须使用 Staging；切换 Production 需二次确认并记录审计' : c.key === 'cert.acme.email' ? '仅用于 ACME 账户注册与到期提醒，不包含私钥' : c.key === 'cert.expiry.levels' ? '逗号分隔的剩余天数，如 30,15,7,1' : '')

const val = (c: ConfigRow) => draft[c.id] ?? c.value
function setVal(c: ConfigRow, v: string) { draft[c.id] = v }
function setBool(c: ConfigRow, v: boolean) { draft[c.id] = v ? 'true' : 'false' }

async function load() {
  list.value = (await systemApi.configs()) as unknown as ConfigRow[]
  Object.keys(draft).forEach((k) => delete draft[Number(k)])
}
async function save() {
  if (!dirty.value.length) return toast.info('没有修改', '当前分区没有需要保存的变更')
  const s = section.value
  const ok = await confirm({ title: '确认保存配置', text: `即将保存「${s.title}」的 ${dirty.value.length} 项修改，变更将记录到操作日志。`, okText: '确认保存' })
  if (!ok) return
  saving.value = true
  try {
    for (const c of dirty.value) await systemApi.updateConfig(c.id, (draft[c.id] ?? c.value).trim())
    toast.success('配置已保存', `${s.title} · ${dirty.value.length} 项已更新`)
    await load()
  } finally {
    saving.value = false
  }
}
const dirtyCount = computed(() => Object.keys(draft).filter((id) => draft[Number(id)] !== list.value.find((c) => c.id === Number(id))?.value).length)

onMounted(load)
</script>

<template>
  <PageShell title="系统配置" desc="运行参数集中管理；ACME 环境、Host Key 策略等敏感项修改需二次确认并记录操作日志" layout="lay-nav">
    <template #actions>
      <span v-if="dirtyCount" class="tag tag-amber" style="height: 26px">{{ dirtyCount }} 项未保存</span>
      <button v-if="$can('system:config:update')" class="btn btn-primary" type="button" :disabled="saving || !dirtyCount" @click="save"><CIcon name="check" />保存修改</button>
    </template>

    <div class="settings-nav">
      <div v-for="(s, i) in SECTIONS" :key="s.key" class="item" :class="{ active: cur === i }" @click="cur = i">
        <CIcon :name="s.icon" />{{ s.title }}
        <span v-if="list.filter((c) => s.match(c.key) && (draft[c.id] ?? c.value) !== c.value).length" class="dot" style="width: 7px; height: 7px; background: var(--amber); margin-left: auto" />
      </div>
    </div>

    <section class="card">
      <div class="card-body" style="display: grid; grid-template-rows: minmax(0, 1fr); overflow: hidden">
        <div class="scroll-area" style="padding: 0">
          <div class="setting-section">
            <div class="setting-title"><CIcon :name="section.icon" />{{ section.title }}</div>
            <div class="setting-desc">{{ section.desc }}</div>
            <div class="form-grid">
              <template v-for="c in rows" :key="c.id">
                <div v-if="isBool(c.value)" class="switch-row" style="grid-column: 1 / -1">
                  <div><b>{{ c.name }}</b><span class="mono" style="font-size: 11.5px">{{ c.key }}</span></div>
                  <button class="switch" :class="{ on: (draft[c.id] ?? c.value) === 'true' }" type="button" @click="setBool(c, (draft[c.id] ?? c.value) !== 'true')" />
                </div>
                <div v-else-if="CHOICES[c.key]" class="field">
                  <label>{{ c.name }}</label>
                  <select :value="val(c)" class="fselect" @change="setVal(c, ($event.target as HTMLSelectElement).value)"><option v-for="o in CHOICES[c.key]" :key="o[0]" :value="o[0]">{{ o[1] }}</option></select>
                  <div v-if="hintOf(c)" class="hint">{{ hintOf(c) }}</div>
                </div>
                <div v-else class="field">
                  <label>{{ c.name }}<span v-if="SENSITIVE.includes(c.key) || isSecret(c)" class="tag tag-amber" style="margin-left: 6px; font-weight: 500">敏感</span></label>
                  <div v-if="isSecret(c)" class="input-group">
                    <input :value="val(c)" class="finput mono" :type="showSecret[c.id] ? 'text' : 'password'" autocomplete="off" @input="setVal(c, ($event.target as HTMLInputElement).value)" />
                    <span class="suffix"><span class="link" @click="showSecret[c.id] = !showSecret[c.id]">{{ showSecret[c.id] ? '隐藏' : '显示' }}</span></span>
                  </div>
                  <input v-else :value="val(c)" class="finput" :class="{ mono: isMono(c) }" @input="setVal(c, ($event.target as HTMLInputElement).value)" />
                  <div class="hint mono">{{ c.key }}</div>
                  <div v-if="hintOf(c)" class="hint">{{ hintOf(c) }}</div>
                </div>
              </template>
              <div v-if="!rows.length" class="muted" style="font-size: 12.5px">该分区暂无参数</div>
            </div>
          </div>
          <div class="setting-section">
            <div class="notice warn"><CIcon name="alert-triangle" /><div><b>敏感配置修改需二次确认</b><div>ACME 环境、Host Key 策略、审计开关等配置在保存时需要二次确认，并自动记录操作人与变更前后值。Host Key 策略固定为 strict，界面不提供放宽选项。</div></div></div>
          </div>
        </div>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
