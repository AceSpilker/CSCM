<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm, esc } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { monitorApi } from '@/api/monitor'

const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.level || query.search || tab.value !== 'OPEN'))
function clearFilter() {
  query.search = ''
  query.level = ''
  tab.value = 'OPEN'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ OPEN: 0, ACK: 0, RESOLVED: 0, ALL: 0 })
const tab = ref('OPEN')
const query = reactive({ page: 1, page_size: 20, search: '', level: '' })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'OPEN', label: '未处理', cntClass: 'danger' }, { key: 'ACK', label: '已确认', cntClass: 'warn' },
  { key: 'RESOLVED', label: '已恢复' }, { key: 'ALL', label: '全部' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

/** 告警类型 → 中文名（prototype ALERT_TYPE） */
const ALERT_TYPE: Record<string, string> = {
  CERT_EXPIRING: '证书即将到期', CERT_EXPIRED: '证书已过期', RENEW_FAILED: '续期失败', ISSUE_FAILED: '申请失败', SSH_FAILED: 'SSH 连接失败',
  DEPLOY_FAILED: '部署失败', NGINX_CHECK_FAILED: 'Nginx 检查失败', HTTPS_FAILED: 'HTTPS 检查失败', DNS_CHECK: 'DNS 解析异常', DNS_VERIFY_FAILED: 'DNS 验证失败',
  TASK_FAILED: '任务连续失败', CERT_MISMATCH: '证书指纹不一致', CERT_VERIFY: '证书检测异常',
}
/** 通知渠道 → [图标, 名称] */
const CH: Record<string, string[]> = { EMAIL: ['mail', '邮件'], WECOM: ['message', '企业微信'], DINGTALK: ['message', '钉钉'], WEBHOOK: ['link', 'Webhook'], TELEGRAM: ['send', 'Telegram'], INAPP: ['bell', '站内'] }
const chOf = (c: string) => CH[c.toUpperCase()] || ['bell', c]

async function load() {
  loading.value = true
  try {
    const data: any = await monitorApi.alerts({ ...query, tab: tab.value })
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
watch(() => query.level, () => ((query.page = 1), load()))

async function ack(row: any, action: 'ack' | 'resolve' = 'ack') {
  if (action === 'resolve') {
    const ok = await confirm({ title: '关闭告警', text: `确认关闭告警「${row.title}」？恢复后发送恢复通知。`, icon: 'check-circle', okText: '确认关闭' })
    if (!ok) return
  }
  await monitorApi.alertAck(row.id, action)
  toast.success(action === 'resolve' ? '告警已关闭' : '告警已确认', row.title)
  detail.visible = false
  await load()
}
async function silence(row: any) {
  const ok = await confirm({ title: '静默告警', text: `静默「${row.title}」240 分钟？静默期内不重复通知。`, icon: 'bell', okText: '静默 4 小时' })
  if (!ok) return
  await monitorApi.alertSilence(row.id, 240)
  toast.success('已静默 240 分钟', '静默期内不重复通知')
  detail.visible = false
  await load()
}
async function ackAll() {
  const ok = await confirm({ title: '全部标为已确认', text: `将 ${counts.OPEN ?? 0} 条未处理告警标记为已确认？`, icon: 'check', okText: '全部确认' })
  if (!ok) return
  const r: any = await monitorApi.alertAckAll()
  toast.success('已全部标为已确认', `共 ${r.count} 条`)
  await load()
}

/* 告警详情弹窗 */
const detail = reactive({ visible: false, row: null as any })
function openDetail(row: any) { detail.row = row; detail.visible = true }

onMounted(load)
</script>

<template>
  <PageShell title="告警记录" desc="告警按「类型 + 对象」自动去重，重复出现只累加次数；状态恢复后自动关闭并发送恢复通知">
    <template #actions>
      <button v-if="$can('monitor:alert:ack')" class="btn" type="button" @click="ackAll"><CIcon name="check" />全部标为已确认</button>
      <button class="btn btn-primary" type="button" @click="router.push('/notify/channel')"><CIcon name="message" />通知配置</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索告警内容、对象" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.level" class="fselect" style="width: auto; min-width: 120px">
          <option value="">全部级别</option><option value="CRITICAL">严重</option><option value="WARN">警告</option><option value="INFO">提示</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>级别</th><th>告警内容</th><th>对象</th><th class="col-lg">重复</th><th class="col-md">通知渠道</th><th>首次 / 最近</th><th>状态</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="a in list" :key="a.id" class="clickable" :class="{ 'hl-red': a.status === 'OPEN' && a.level === 'CRITICAL' }" @click="openDetail(a)">
                <td><Pill :map="M.SEV" :k="a.level" /></td>
                <td style="max-width: 360px"><b style="font-weight: 600">{{ a.title }}</b><div class="sub">{{ ALERT_TYPE[a.type] || a.type }} · {{ a.content }}</div></td>
                <td><span class="mono" style="font-size: 12.5px">{{ a.objectType }}#{{ a.objectId }}</span></td>
                <td class="col-lg"><span class="tag" :class="a.repeat > 1 ? 'tag-amber' : ''">{{ a.repeat }} 次</span></td>
                <td class="col-md">
                  <div class="chips" style="flex-wrap: nowrap"><span v-for="c in (a.channels?.length ? a.channels : ['INAPP'])" :key="c" class="tag"><CIcon :name="chOf(c)[0]" />{{ chOf(c)[1] }}</span></div>
                </td>
                <td><span class="mono" style="font-size: 12px">{{ a.firstSeen }}</span><div class="sub mono">{{ a.lastSeen }}</div></td>
                <td><Pill :map="M.ALERT" :k="a.status" /></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button class="btn btn-soft btn-xs" type="button" @click="openDetail(a)"><CIcon name="eye" />查看</button>
                    <button v-if="a.status === 'OPEN' && $can('monitor:alert:ack')" class="btn btn-ghost btn-xs" type="button" @click="ack(a)"><CIcon name="check" />确认</button>
                    <button v-if="a.status !== 'RESOLVED' && $can('monitor:alert:ack')" class="btn btn-ghost btn-xs" type="button" @click="ack(a, 'resolve')"><CIcon name="check-circle" />恢复</button>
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
          icon="shield-check"
          title="暂无告警"
          desc="监控任务发现异常时会在这里出现"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Modal v-model="detail.visible" title="告警详情" :sub="detail.row?.firstSeen" width="w-sm">
      <template v-if="detail.row">
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 14px">
          <Pill :map="M.SEV" :k="detail.row.level" /><Pill :map="M.ALERT" :k="detail.row.status" />
        </div>
        <div style="font-size: 14px; font-weight: 650; margin-bottom: 12px">{{ detail.row.title }}</div>
        <div class="kv">
          <div class="kv-item"><span>告警类型</span><b>{{ ALERT_TYPE[detail.row.type] || detail.row.type }}</b></div>
          <div class="kv-item"><span>对象</span><b class="mono">{{ detail.row.objectType }}#{{ detail.row.objectId }}</b></div>
          <div class="kv-item"><span>重复次数</span><b>{{ detail.row.repeat }} 次</b></div>
          <div class="kv-item"><span>最近发生</span><b class="mono">{{ detail.row.lastSeen }}</b></div>
          <div class="kv-item"><span>通知渠道</span><b>{{ (detail.row.channels?.length ? detail.row.channels : ['INAPP']).map((c: string) => chOf(c)[1]).join('、') }}</b></div>
          <div class="kv-item"><span>确认人</span><b>{{ detail.row.ackedBy || '—' }}</b></div>
        </div>
        <div v-if="detail.row.content" class="notice info mt"><CIcon name="info" /><div><b>详情</b><div v-html="esc(detail.row.content)" /></div></div>
        <div class="notice info mt"><CIcon name="info" /><div><b>恢复通知</b><div>当对象状态恢复正常（如证书续期成功、服务器重新上线），告警将自动关闭并发送恢复通知。</div></div></div>
        <div v-if="detail.row.silencedUntil" class="notice warn mt"><CIcon name="alert-triangle" /><div><b>已静默至 {{ detail.row.silencedUntil }}</b></div></div>
      </template>
      <template #foot>
        <button class="btn" type="button" @click="detail.visible = false">关闭</button>
        <button v-if="detail.row?.status !== 'RESOLVED' && $can('monitor:alert:silence')" class="btn" type="button" @click="silence(detail.row)"><CIcon name="bell" />静默 4 小时</button>
        <button v-if="detail.row?.status === 'OPEN' && $can('monitor:alert:ack')" class="btn btn-soft" type="button" @click="ack(detail.row)">确认</button>
        <button v-if="detail.row && detail.row.status !== 'RESOLVED' && $can('monitor:alert:ack')" class="btn btn-primary" type="button" @click="ack(detail.row, 'resolve')">标为已恢复</button>
      </template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
</style>
