<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import Modal from '@/components/ui/Modal.vue'
import StepProgress from '@/components/StepProgress.vue'
import { toast, confirm, taskToast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { notifyApi } from '@/api/notify'

const list = ref<any[]>([])
const recentLogs = ref<any[]>([])
const routing = ref<any[]>([])
/** 路由规则草稿：level → 渠道类型集合（可编辑，保存前与已保存规则对比提示未保存） */
const draft = reactive<Record<string, string[]>>({ CRITICAL: [], WARN: [], INFO: [] })
const CHANNEL_TYPES = ['INAPP', 'WECOM', 'EMAIL', 'DINGTALK', 'TELEGRAM']
const LEVELS = ['CRITICAL', 'WARN', 'INFO']
const dirty = computed(() => LEVELS.some((l) => JSON.stringify([...(draft[l] || [])].sort()) !== JSON.stringify([...(routing.value.find((r: any) => r.level === l)?.channels || [])].sort())))
function syncDraft() {
  for (const l of LEVELS) draft[l] = [...(routing.value.find((r: any) => r.level === l)?.channels || [])]
}
function toggleChannel(level: string, type: string) {
  const arr = draft[level] || (draft[level] = [])
  const i = arr.indexOf(type)
  if (i >= 0) arr.splice(i, 1)
  else arr.push(type)
}
const savingRouting = ref(false)
async function saveRouting() {
  if (!LEVELS.some((l) => draft[l]?.length)) return toast.error('至少为一个级别配置渠道')
  const ok = await confirm({ title: '保存告警路由规则', okText: '确认保存', icon: 'sitemap',
    html: LEVELS.map((l) => `<div class="kv-item"><span>${({ CRITICAL: '严重', WARN: '警告', INFO: '提示' } as Record<string, string>)[l]}</span><b>${draft[l]?.length ? draft[l].map(chName).join(' + ') : '<span class="muted">不通知</span>'}</b></div>`).join('') + '<div class="mt muted" style="font-size: 12px">保存后立即生效，并记录操作日志；已被静默的同类告警不会重复推送。</div>' })
  if (!ok) return
  savingRouting.value = true
  try {
    const r: any = await notifyApi.saveRouting({ CRITICAL: draft.CRITICAL, WARN: draft.WARN, INFO: draft.INFO })
    routing.value = r.rules || routing.value
    syncDraft()
    toast.success('路由规则已保存', '新的告警将按新规则推送')
  } finally {
    savingRouting.value = false
  }
}

/** 渠道类型元信息（原型 CH_META）：图标 / 名称 / 品牌色 */
const CH_META: Record<string, [string, string, string]> = {
  EMAIL: ['mail', 'SMTP 邮件', '#3d63f5'], WECOM: ['message', '企业微信机器人', '#12b76a'], DINGTALK: ['message', '钉钉机器人', '#0ea5e9'],
  TELEGRAM: ['send', 'Telegram Bot', '#8b5cf6'], INAPP: ['bell', '站内通知', '#f5a524'],
}
const chName = (t: string) => CH_META[t]?.[1] || t

async function load() {
  const data: any = await notifyApi.channels()
  list.value = data.list
  recentLogs.value = data.recentLogs || []
  routing.value = data.routing || []
  syncDraft()
}

const dlg = reactive({ visible: false, saving: false, id: 0, channelName: '', channelType: 'WECOM', minLevel: 'INFO', configJson: '', recipients: '', remark: '' })
function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, channelName: '', channelType: 'WECOM', minLevel: 'INFO', configJson: configExample('WECOM'), recipients: '', remark: '' })
}
function configExample(type: string): string {
  const examples: Record<string, string> = {
    EMAIL: '{"host":"smtp.example.com","port":465,"username":"cscm@example.com","password":"***","from":"CSCM <cscm@example.com>"}',
    WECOM: '{"webhook":"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"}',
    DINGTALK: '{"webhook":"https://oapi.dingtalk.com/robot/send?access_token=xxx"}',
    TELEGRAM: '{"botToken":"123:ABC","chatId":"-100123"}',
    INAPP: '{}',
  }
  return examples[type] || '{}'
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, channelName: row.channelName, channelType: row.channelType, minLevel: row.minLevel,
    configJson: '', recipients: row.recipientsMasked === '—' ? '' : row.recipientsMasked, remark: row.remark || '' })
}
const CONFIG_OK = computed(() => {
  if (dlg.channelType === 'INAPP' || !dlg.configJson.trim()) return true
  try { JSON.parse(dlg.configJson); return true } catch { return false }
})
async function save() {
  if (!dlg.channelName.trim()) return toast.warn('请填写渠道名称')
  if (!dlg.id && dlg.channelType !== 'INAPP' && !dlg.configJson.trim()) return toast.warn('请填写渠道配置（JSON）')
  if (!CONFIG_OK.value) return toast.warn('配置须为合法 JSON')
  let config: Record<string, unknown> | undefined
  if (dlg.configJson.trim()) config = JSON.parse(dlg.configJson)
  const payload = { channelName: dlg.channelName.trim(), channelType: dlg.channelType, minLevel: dlg.minLevel, remark: dlg.remark, config,
    recipients: dlg.recipients || dlg.channelName, enabled: true }
  dlg.saving = true
  try {
    if (dlg.id) await notifyApi.updateChannel(dlg.id, payload)
    else await notifyApi.createChannel(payload)
    dlg.visible = false
    toast.success(dlg.id ? '渠道已更新' : '渠道已创建', dlg.channelName)
    await load()
  } finally {
    dlg.saving = false
  }
}
async function toggle(row: any) {
  await notifyApi.toggleChannel(row.id, !row.enabled)
  toast.success('渠道状态已更新', `${row.channelName} · ${row.enabled ? '已停用' : '已启用'}`)
  await load()
}
async function remove(row: any) {
  const ok = await confirm({ title: '删除通知渠道', danger: true, okText: '确认删除', icon: 'trash', text: `删除「${row.channelName}」？告警将不再通过该渠道推送，历史记录保留。` })
  if (!ok) return
  await notifyApi.removeChannel(row.id)
  toast.success('渠道已删除', row.channelName)
  await load()
}

/* 发送测试：分步进度（原型 P.simulate） */
const prog = reactive({ visible: false, status: 'running' as 'running' | 'done' | 'fail', failAt: 0, sub: '', steps: [] as string[], doneText: '', failText: '' })
async function sendTest(row: any) {
  const to = (row.recipientsMasked || '').split(/[，,]/)[0].slice(0, 22)
  Object.assign(prog, { visible: true, status: 'running', failAt: 0, sub: row.channelName,
    steps: ['渲染测试消息', row.enabled ? `发送到 ${chName(row.channelType)}${to && to !== '—' ? ' · ' + to : ''}` : '发送到渠道', '确认送达'] })
  await new Promise((r) => setTimeout(r, 900))
  try {
    if (!row.enabled) throw { body: { msg: '请先启用该渠道并完成配置' } }
    const r: any = await notifyApi.testChannel(row.id)
    prog.doneText = `测试消息已发送，请查收 · ${r.detail || ''}`
    prog.status = 'done'
  } catch (e: any) {
    prog.status = 'fail'
    prog.failAt = /未启用/.test(e?.body?.msg || '') ? 1 : 2
    prog.failText = e?.body?.msg || e?.message || '发送失败'
  } finally {
    await load()
  }
}
const logDlg = reactive({ visible: false, row: null as any })
const logsOf = computed(() => recentLogs.value.filter((l) => l.channelId === logDlg.row?.id))
async function digest() {
  const r: any = await notifyApi.digest()
  taskToast('每日告警汇总', r.taskNo, r.taskId ?? r.task_id ?? r.id)
}

onMounted(load)
</script>

<template>
  <PageShell title="通知配置" desc="告警按级别路由到已启用的渠道；通知失败自动重试 3 次，站内通知始终可用" layout="lay-1fr-auto">
    <template #actions>
      <button v-if="$can('notify:channel:test')" class="btn" type="button" @click="digest"><CIcon name="file-text" />发送每日汇总</button>
      <button v-if="$can('notify:channel:manage')" class="btn btn-primary" type="button" @click="openCreate"><CIcon name="plus" />新增渠道</button>
    </template>

    <div class="scroll-area">
      <div class="prov-grid">
        <div v-for="c in list" :key="c.id" class="prov" :style="{ '--pc': CH_META[c.channelType]?.[2] || '#596683' }">
          <div class="prov-top">
            <span class="prov-logo" :style="{ background: CH_META[c.channelType]?.[2] }"><CIcon :name="CH_META[c.channelType]?.[0] || 'bell'" /></span>
            <div style="flex: 1; min-width: 0">
              <div class="prov-name" style="display: flex; align-items: center; gap: 8px">{{ c.channelName }}
                <span class="pill" :class="c.enabled ? 'pill-green' : 'pill-gray'"><span class="dot" />{{ c.enabled ? '已启用' : '已停用' }}</span>
              </div>
              <div class="prov-meta"><span class="mono">{{ c.channelType }}</span><span>{{ chName(c.channelType) }}</span></div>
            </div>
            <button v-if="$can('notify:channel:manage')" class="switch" :class="{ on: c.enabled }" type="button" :title="c.enabled ? '停用' : '启用'" @click="toggle(c)" />
          </div>
          <div class="prov-rows">
            <div class="prov-row"><span>配置</span><b class="mono">{{ c.channelType === 'INAPP' ? '站内消息（无需配置）' : '••••••••（AES-GCM 加密存储）' }}</b></div>
            <div class="prov-row"><span>接收人</span><b :class="{ mono: c.channelType !== 'INAPP' }">{{ c.recipientsMasked || '—' }}</b></div>
            <div class="prov-row"><span>最低通知级别</span><b><span class="tag" :class="c.minLevel === 'CRITICAL' ? 'tag-rose' : c.minLevel === 'WARN' ? 'tag-amber' : 'tag-blue'">{{ c.minLevel }}</span></b></div>
            <div class="prov-row"><span>最近发送</span><b><template v-if="c.lastSentAt"><span class="mono">{{ c.lastSentAt.slice(5) }}</span> <Pill :map="M.RESULT" :k="c.lastResult || 'SUCCESS'" /></template><template v-else>—</template></b></div>
          </div>
          <div class="prov-foot">
            <button v-if="$can('notify:channel:test')" class="btn btn-sm btn-soft" type="button" @click="sendTest(c)"><CIcon name="send" />发送测试</button>
            <button v-if="$can('notify:channel:manage')" class="btn btn-sm" type="button" @click="openEdit(c)"><CIcon name="edit" />编辑</button>
            <button class="btn btn-sm" style="margin-left: auto" type="button" @click="((logDlg.row = c), (logDlg.visible = true))"><CIcon name="history" />记录</button>
            <button v-if="$can('notify:channel:manage')" class="btn btn-sm btn-ghost link-danger" type="button" title="删除" @click="remove(c)"><CIcon name="trash" /></button>
          </div>
        </div>
        <div v-if="!list.length" class="tbl-empty" style="grid-column: 1 / -1; border: 1px dashed var(--border-2); border-radius: var(--r-lg)"><CIcon name="bell" /><div>暂无通知渠道，新增后告警将按级别路由推送</div></div>
      </div>
    </div>

    <div class="grid g-2">
      <CardShell title="告警路由规则" icon="sitemap" sub="恢复通知：对象恢复正常时按原渠道发送一次" flush>
        <template v-if="$can('notify:channel:manage')" #extra>
          <button v-if="dirty" class="btn btn-xs" type="button" @click="syncDraft()">重置</button>
          <button class="btn btn-primary btn-xs" type="button" :disabled="!dirty || savingRouting" @click="saveRouting"><CIcon name="check" />{{ savingRouting ? '保存中…' : '保存路由' }}</button>
        </template>
        <table class="tbl">
          <thead><tr><th>告警级别</th><th>通知渠道{{ $can('notify:channel:manage') ? '（点击切换）' : '' }}</th><th>静默 / 去重</th></tr></thead>
          <tbody>
            <tr v-for="r in routing" :key="r.level">
              <td><Pill :map="M.SEV" :k="r.level" /></td>
              <td>
                <div v-if="$can('notify:channel:manage')" class="chips" style="flex-wrap: wrap">
                  <button v-for="t in CHANNEL_TYPES" :key="t" class="tag" type="button" :class="{ 'tag-green': (draft[r.level] || []).includes(t) }" :style="{ cursor: 'pointer', opacity: (draft[r.level] || []).includes(t) ? 1 : .6 }" :title="r.activeChannels?.includes(t) ? '该渠道已启用且会被命中' : (draft[r.level] || []).includes(t) ? '已配置，但当前没有启用的此类渠道（或最低级别高于本级）' : '点击加入该级别'" @click="toggleChannel(r.level, t)"><CIcon :name="CH_META[t]?.[0] || 'bell'" :size="12" />{{ chName(t).replace('机器人', '') }}</button>
                </div>
                <div v-else class="chips" style="flex-wrap: nowrap"><span v-for="ch in r.channels" :key="ch" class="tag"><CIcon :name="CH_META[ch]?.[0] || 'bell'" :size="12" />{{ chName(ch).replace('机器人', '') }}</span><span v-if="!r.channels.length" class="muted" style="font-size: 12px">无（未配置启用渠道）</span></div>
                <div class="muted" style="font-size: 11.5px; margin-top: 4px">实际命中：<template v-if="r.activeChannels?.length">{{ r.activeChannels.map(chName).join('、') }}</template><span v-else style="color: var(--amber-text)">无（请先启用对应渠道或检查其最低通知级别）</span></div>
              </td>
              <td><span class="muted" style="font-size: 12.5px">{{ r.silence }}</span></td>
            </tr>
          </tbody>
        </table>
      </CardShell>
      <CardShell title="最近通知记录" icon="history" flush>
        <div class="list">
          <div v-for="l in recentLogs.slice(0, 8)" :key="l.id" class="li" style="cursor: default">
            <span class="ticon" :class="l.status === 'SUCCESS' ? 'bg-green' : 'bg-red'"><CIcon :name="l.status === 'SUCCESS' ? 'check-circle' : 'x-circle'" /></span>
            <div class="li-body"><div class="li-title ellipsis">{{ l.subject }}</div><div class="li-desc ellipsis">{{ l.channelName }}<template v-if="l.error && l.status !== 'SUCCESS'"> · {{ l.error }}</template></div></div>
            <span class="li-meta mono" style="font-size: 11.5px">{{ (l.sentAt || '').slice(5, 16) }}</span>
          </div>
          <div v-if="!recentLogs.length" class="tbl-empty"><CIcon name="history" /><div>暂无通知记录</div></div>
        </div>
      </CardShell>
    </div>

    <Modal v-model="dlg.visible" :title="dlg.id ? '编辑通知渠道' : '新增通知渠道'" width="w-sm" :sub="dlg.channelName || chName(dlg.channelType)">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div class="field"><label>渠道类型</label>
          <select v-model="dlg.channelType" class="fselect" :disabled="!!dlg.id" @change="dlg.configJson = configExample(dlg.channelType)"><option v-for="k in Object.keys(CH_META)" :key="k" :value="k">{{ CH_META[k][1] }}</option></select>
        </div>
        <div class="field"><label>渠道名称<span class="req">*</span></label><input v-model="dlg.channelName" class="finput" placeholder="如 运维值班群" /></div>
        <div class="field"><label>配置<span v-if="dlg.channelType !== 'INAPP'" class="req">*</span></label><textarea v-model="dlg.configJson" class="ftextarea mono" rows="4" :placeholder="dlg.id ? '留空表示不修改（已加密存储）' : 'Webhook 地址 / SMTP 参数（JSON）'" /><div class="hint">{{ dlg.id ? '留空表示不修改；' : '' }}Webhook / SMTP 密码等敏感信息加密存储，不回显明文</div></div>
        <div class="field"><label>接收人</label><input v-model="dlg.recipients" class="finput" placeholder="群名 / 邮箱列表（展示用摘要）" /></div>
        <div class="field"><label>最低通知级别</label>
          <select v-model="dlg.minLevel" class="fselect"><option value="INFO">提示及以上</option><option value="WARN">警告及以上</option><option value="CRITICAL">仅严重</option></select>
        </div>
        <div class="field"><label>备注</label><input v-model="dlg.remark" class="finput" placeholder="可选" /></div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving || !CONFIG_OK" @click="save"><CIcon name="check" />{{ dlg.id ? '保存' : '创建' }}</button>
      </template>
    </Modal>

    <StepProgress v-model="prog.visible" title="发送测试通知" :sub="prog.sub" :steps="prog.steps" :status="prog.status" :fail-at="prog.failAt" :done-text="prog.doneText" :fail-text="prog.failText" />

    <Modal v-model="logDlg.visible" title="通知记录" width="w-sm" :sub="logDlg.row?.channelName">
      <table class="tbl">
        <thead><tr><th>时间</th><th>内容</th><th>结果</th></tr></thead>
        <tbody><tr v-for="l in logsOf" :key="l.id"><td><span class="mono" style="font-size: 12px">{{ (l.sentAt || '').slice(5, 16) }}</span></td><td style="font-size: 12.5px">{{ l.subject }}</td><td><Pill :map="M.RESULT" :k="l.status" /></td></tr></tbody>
      </table>
      <template #foot><button class="btn" type="button" @click="logDlg.visible = false">关闭</button></template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.link-danger { color: var(--red-text); }
</style>
