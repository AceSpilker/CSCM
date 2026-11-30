<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import ChartBox from '@/components/ChartBox.vue'
import { toast, taskToast } from '@/components/ui/feedback'
import { M, TONE_VAR, tone } from '@/components/ui/status'
import { certApi } from '@/api/cert'
import { monitorApi } from '@/api/monitor'

const router = useRouter()
const data = ref<any>(null)
const scanning = ref(false)

async function load() {
  data.value = await monitorApi.expiry()
}
const BUCKET_COLOR: Record<string, string> = { normal: 'var(--green)', remind: 'var(--amber)', warn: 'var(--orange)', critical: 'var(--red)', expired: 'var(--rose)' }
const RULE_LEVEL: Record<string, string> = { '> 30 天': 'NORMAL', '15–30 天': 'REMIND', '7–14 天': 'WARN', '1–6 天': 'CRITICAL', '已过期': 'EXPIRED' }
const buckets = computed(() => (data.value?.buckets || []).map((b: any) => ({ ...b, color: BUCKET_COLOR[b.key] })))
/** 区间卡片点击 → 筛选下方「需关注的证书」（docs/modules.html：点击筛选下方列表）；再点一次取消 */
const selected = ref<string>('')
const others = computed(() => data.value?.others || {})
const LEVEL_KEY: Record<string, string> = { NORMAL: 'normal', REMIND: 'remind', WARN: 'warn', CRITICAL: 'critical', EXPIRED: 'expired' }
const attention = computed<any[]>(() => (data.value?.attention || []).filter((c: any) => !selected.value || LEVEL_KEY[c.level] === selected.value))
const toggleBucket = (key: string) => { selected.value = selected.value === key ? '' : key }
const rowCls = (c: any) => (c.level === 'EXPIRED' || c.level === 'CRITICAL' ? 'hl-red' : c.level === 'WARN' ? 'hl-amber' : '')
const leftPct = (d: number | null) => (d == null ? 0 : Math.max(0, Math.min(100, Math.round((d / 90) * 100))))

/** 未来 13 周到期分布（按周到期；前两周高亮） */
const trendOption = computed(() => {
  const t: any[] = data.value?.trend || []
  return {
    grid: { left: 36, right: 12, top: 18, bottom: 28 },
    tooltip: { trigger: 'axis', formatter: (p: any) => `${p[0].name} 周起<br/>到期 <b>${p[0].value}</b> 张` },
    xAxis: { type: 'category', data: t.map((x) => x.week), axisLine: { lineStyle: { color: '#e6eaf2' } }, axisLabel: { color: '#8d97b8', fontSize: 11 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: '#f0f3f8' } }, axisLabel: { color: '#8d97b8', fontSize: 11 } },
    series: [{
      type: 'bar', barWidth: 18, data: t.map((x) => ({ value: x.count, itemStyle: { color: x.hot ? '#f97316' : { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#7b61ff' }, { offset: 1, color: '#3d63f5' }] }, borderRadius: [6, 6, 0, 0] } })),
    }],
  }
})

async function scan() {
  scanning.value = true
  try {
    const r: any = await monitorApi.scanExpiry()
    toast.success('扫描完成', `已更新 ${r?.changed ?? r?.updated ?? '证书'} 到期级别`)
    await load()
  } finally {
    scanning.value = false
  }
}
async function renew(c: any) {
  const res: any = await certApi.renew(c.id)
  taskToast('续期', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}

onMounted(load)
</script>

<template>
  <PageShell title="证书到期监控" desc="每日 02:00 扫描全部证书；告警自动去重，恢复正常后发送恢复通知" layout="lay-3flex">
    <template #actions>
      <button class="btn" type="button" :disabled="scanning" @click="scan"><CIcon name="refresh" />{{ scanning ? '扫描中…' : '立即扫描' }}</button>
      <button class="btn btn-primary" type="button" @click="router.push('/monitor/alerts')"><CIcon name="bell" />告警记录</button>
    </template>

    <div class="grid row-cards-5">
      <div v-for="b in buckets" :key="b.key" class="bucket" :class="{ active: selected === b.key, dim: selected && selected !== b.key }" :style="{ '--bc': b.color }" role="button" tabindex="0" @click="toggleBucket(b.key)" @keydown.enter="toggleBucket(b.key)">
        <div class="bucket-head"><CIcon :name="b.key === 'normal' ? 'shield-check' : 'clock'" />{{ b.label }}</div>
        <div class="bucket-val" :style="b.key === 'normal' ? { color: 'var(--green-text)' } : {}">{{ b.count }}</div>
        <div class="bucket-sub">{{ b.sub }}<template v-if="b.key !== 'normal' && b.count"> · 点击筛选</template></div>
      </div>
    </div>
    <div v-if="others.PENDING || others.ERROR || others.NODATE" class="muted" style="margin-top: -6px; font-size: 12px">另有 <a class="link" @click="router.push({ path: '/cert/certificates', query: { tab: 'PENDING' } })">{{ others.PENDING || 0 }} 张申请中</a> · <a class="link" @click="router.push({ path: '/cert/certificates', query: { tab: 'ERROR' } })">{{ others.ERROR || 0 }} 张异常</a><template v-if="others.NODATE"> · <span style="color: var(--amber-text)">{{ others.NODATE }} 张缺少有效期（请执行检测）</span></template>，不计入到期区间</div>

    <div class="grid g-16">
      <CardShell title="未来 13 周到期分布" icon="clock" sub="按证书 notAfter 统计">
        <template #extra>
          <div class="chart-legend" style="padding-top: 16px"><span class="legend-item"><i style="background: linear-gradient(180deg, #7b61ff, #3d63f5)" />按周到期</span><span class="legend-item"><i style="background: #f97316" />14 天内需关注</span></div>
        </template>
        <div style="display: grid; grid-template-rows: minmax(0, 1fr); height: 100%; min-height: 0"><ChartBox :option="trendOption" /></div>
      </CardShell>
      <CardShell title="告警级别规则" icon="info">
        <table class="perm-matrix">
          <thead><tr><th>剩余有效期</th><th>状态</th><th>通知级别</th></tr></thead>
          <tbody>
            <tr v-for="[d, , lvl] in data?.rules || []" :key="d">
              <td class="mono" style="font-size: 12px">{{ d }}</td>
              <td style="text-align: center"><Pill :map="M.LEVEL" :k="RULE_LEVEL[d] || 'NORMAL'" /></td>
              <td style="text-align: center"><span v-if="lvl === '不通知'" class="muted">不通知</span><span v-else class="tag" :class="lvl === 'CRITICAL' ? 'tag-rose' : 'tag-amber'">{{ lvl }}</span></td>
            </tr>
          </tbody>
        </table>
        <div class="notice info mt"><CIcon name="info" /><div><b>独立机制</b><div>进入预警区间不代表续期失败；续期状态以任务结果为准。</div></div></div>
      </CardShell>
    </div>

    <section class="card">
      <div class="card-head bordered"><div style="min-width: 0"><h3 class="card-title"><CIcon name="alert-triangle" />需关注的证书<span v-if="selected" class="tag" style="margin-left: 8px">{{ buckets.find((b: any) => b.key === selected)?.label }}<span class="link" style="margin-left: 6px" @click="selected = ''">✕</span></span></h3><div class="card-sub">按剩余有效期升序 · 共 {{ data?.attention?.length || 0 }} 张</div></div>
        <a v-if="$can('cert:certificate:view')" class="link" style="margin-left: auto; font-size: 12.5px" @click="router.push('/cert/certificates')">全部证书 <CIcon name="arrow-right" /></a></div>
      <div class="card-body flush">
        <table v-if="attention.length" class="tbl">
          <thead><tr><th>证书</th><th>目标服务器</th><th>到期时间</th><th>级别</th><th>自动续期</th><th>上次续期结果</th><th class="r"></th></tr></thead>
          <tbody>
            <tr v-for="c in attention" :key="c.id" class="clickable" :class="rowCls(c)" @click="router.push(`/cert/certificates/${c.id}`)">
              <td><div class="ncell"><span class="ncell-ico bg-blue"><CIcon name="shield-check" /></span><div style="min-width: 0"><b class="ellipsis" style="max-width: 180px">{{ c.certificateName }}</b><span class="sub mono ellipsis" style="max-width: 180px">{{ c.primaryDomain }}</span></div></div></td>
              <td><div class="ncell"><span class="ncell-ico bg-blue"><CIcon name="server" /></span><div style="min-width: 0"><b>{{ c.serverName }}</b><span class="sub mono">{{ c.serverHost }}</span></div></div></td>
              <td><div class="nw"><div class="num" style="font-weight: 600">{{ c.notAfter || '—' }}</div><div class="days sub" style="white-space: nowrap"><span class="bar"><i :style="{ width: leftPct(c.days) + '%', background: TONE_VAR[tone('LEVEL', c.level)] }" /></span><span :style="{ color: TONE_VAR[tone('LEVEL', c.level)], fontWeight: 600 }">{{ c.days != null && c.days >= 0 ? `剩 ${c.days} 天` : `已过期 ${c.days == null ? '' : -c.days} 天` }}</span></div></div></td>
              <td><Pill :map="M.LEVEL" :k="c.level" /></td>
              <td><span class="tag" :class="c.autoRenew ? 'tag-green' : ''">{{ c.autoRenew ? '开启' : '关闭' }}</span></td>
              <td><Pill v-if="c.lastRenewStatus" :map="M.TASK" :k="c.lastRenewStatus" /><span v-else class="muted">—</span></td>
              <td class="r" @click.stop><div class="actions"><button v-if="$can('cert:certificate:renew')" class="btn btn-soft btn-xs" type="button" @click="renew(c)"><CIcon name="refresh" />立即续期</button><button class="btn btn-ghost btn-xs" type="button" @click="router.push(`/cert/certificates/${c.id}`)"><CIcon name="eye" /></button></div></td>
            </tr>
          </tbody>
        </table>
        <div v-else class="tbl-empty"><CIcon :name="selected ? 'filter' : 'shield-check'" /><div>{{ selected ? '该区间内暂无证书' : '暂无需要关注的证书' }}</div></div>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
