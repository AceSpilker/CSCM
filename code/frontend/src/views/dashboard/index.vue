<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import ChartBox from '@/components/ChartBox.vue'
import { taskToast } from '@/components/ui/feedback'
import { M, TTYPE, TONE_VAR } from '@/components/ui/status'
import { taskApi } from '@/api/task'
import { monitorApi } from '@/api/monitor'
import { systemApi } from '@/api/auth'

const router = useRouter()
const d = ref<any>(null)
const FEED = [['deploy', '最近部署'], ['issue', '证书申请'], ['logs', '操作日志']] as const
const feed = ref<'deploy' | 'issue' | 'logs'>('deploy')
const servers = computed<any[]>(() => d.value?.servers?.list || [])
const failed = computed<any[]>(() => d.value?.failedTaskList || [])
const levels = computed<Record<string, number>>(() => d.value?.certs?.levels || {})
const openAlerts = computed(() => d.value?.openAlerts || 0)
const abnormal = computed(() => openAlerts.value + (levels.value.EXPIRED || 0) + (levels.value.ERROR || 0) > 0)
const expiring = computed(() => (levels.value.REMIND || 0) + (levels.value.WARN || 0) + (levels.value.CRITICAL || 0))
const okTasks = computed(() => (d.value?.taskBars || []).reduce((a: number, b: number[]) => a + b[0], 0))
const badTasks = computed(() => (d.value?.taskBars || []).reduce((a: number, b: number[]) => a + b[1], 0))
const taskRate = computed(() => (okTasks.value + badTasks.value ? Math.round((okTasks.value / (okTasks.value + badTasks.value)) * 100) : 100))
const dow = ['日', '一', '二', '三', '四', '五', '六'][new Date().getDay()]
const fmtTime = (v?: string | null) => (v ? v.slice(5, 16) : '—')
const bars = computed(() => (d.value?.taskBars || []).map((b: number[], i: number) => {
  const dt = new Date(Date.now() - (13 - i) * 86400000)
  return { label: `${dt.getMonth() + 1}/${dt.getDate()}`, ok: b[0], bad: b[1] }
}))
const maxBar = computed(() => Math.max(1, ...bars.value.map((b: any) => b.ok + b.bad)))
const trendTotal = computed(() => (d.value?.trend || []).reduce((a: number, t: any) => a + t.count, 0))

const LEVEL_META = [
  ['NORMAL', '正常', 'green'], ['REMIND', '提醒', 'amber'], ['WARN', '警告', 'orange'], ['CRITICAL', '严重警告', 'red'],
  ['EXPIRED', '已过期', 'rose'], ['ERROR', '异常', 'violet'], ['PENDING', '申请中', 'blue'],
] as const
/** 画布图表（ECharts）无法解析 CSS 变量，这里用色值 */
const HEX: Record<string, string> = { green: '#12b76a', amber: '#f5a524', orange: '#f97316', red: '#ef4444', rose: '#e11d48', violet: '#8b5cf6', blue: '#3d63f5' }
const pct = (n: number) => (d.value?.certs?.total ? Math.round((n / d.value.certs.total) * 100) : 0)

const trendOption = computed(() => {
  const t: any[] = d.value?.trend || []
  return {
    grid: { left: 28, right: 8, top: 16, bottom: 24 },
    tooltip: { trigger: 'axis', formatter: (p: any) => `${p[0].name} 周起<br/>到期 <b>${p[0].value}</b> 张` },
    xAxis: { type: 'category', data: t.map((x) => x.week), axisLine: { lineStyle: { color: '#e6eaf2' } }, axisLabel: { color: '#8d97b8', fontSize: 10.5, interval: (i: number) => i % 2 === 0 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: '#f0f3f8' } }, axisLabel: { color: '#8d97b8', fontSize: 10.5 } },
    series: [{ type: 'bar', barWidth: 16, data: t.map((x) => ({ value: x.count, itemStyle: { color: x.hot ? '#f97316' : { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#7b61ff' }, { offset: 1, color: '#3d63f5' }] }, borderRadius: [6, 6, 0, 0] } })) }],
  }
})
const donutOption = computed(() => ({
  tooltip: { trigger: 'item', formatter: '{b}<br/>{c} 张（{d}%）' },
  series: [{
    type: 'pie', radius: ['60%', '82%'], center: ['50%', '50%'], padAngle: 2,
    itemStyle: { borderRadius: 5, borderColor: '#fff', borderWidth: 0 }, label: { show: false }, silent: false,
    data: LEVEL_META.filter(([k]) => levels.value[k]).map(([k, name, color]) => ({ name, value: levels.value[k], itemStyle: { color: HEX[color] } })),
  }],
}))

const diskPct = (s: any) => (s.diskTotalGb ? Math.round(((s.diskUsedGb || 0) / s.diskTotalGb) * 100) : 0)
async function retry(t: any) {
  const res: any = await taskApi.retry(t.id)
  taskToast('重试', res.taskNo || t.taskNo, res.taskId ?? res.task_id ?? res.id)
  await load()
}
async function load() {
  const [data, status] = await Promise.all([monitorApi.dashboard(), systemApi.status().catch(() => null)])
  d.value = { ...(data as any), status } as any
}
onMounted(load)
</script>

<template>
  <PageShell layout="lay-dash" no-head>
    <!-- Hero（第 1 行） -->
    <div class="hero">
      <div class="hero-main">
        <div class="hero-eyebrow">系统概览 · {{ d?.date }} 周{{ dow }}</div>
        <div class="hero-title">{{ abnormal ? '存在待处理事项' : '平台运行正常' }} <span class="pill" :class="abnormal ? 'pill-amber' : 'pill-green'" style="background: rgba(255,209,102,.22); color: #ffe08a"><span class="dot" style="background: #ffd166" />{{ openAlerts }} 项待处理</span></div>
        <div class="hero-sub">上次续期检查 {{ fmtTime(d?.lastRenewCheck) }} · {{ d?.servers.total ?? 0 }} 台服务器 / {{ d?.domains ?? 0 }} 个域名 / {{ d?.certs.total ?? 0 }} 张证书</div>
      </div>
      <div class="hero-metrics">
        <div class="hm" @click="router.push('/resource/servers')"><b>{{ d?.servers.online ?? 0 }}<span style="font-size: 14px; opacity: .75">/{{ d?.servers.total ?? 0 }}</span></b><span>服务器在线</span></div>
        <div class="hm" @click="router.push('/cert/certificates')"><b>{{ levels.NORMAL || 0 }}<span style="font-size: 14px; opacity: .75">/{{ d?.certs.total ?? 0 }}</span></b><span>证书正常</span></div>
        <div class="hm" @click="router.push('/monitor/expiry')"><b>{{ expiring }}</b><span>30 天内到期</span></div>
        <div class="hm" @click="router.push('/monitor/alerts')"><b>{{ openAlerts }}</b><span>未处理告警</span></div>
      </div>
      <div class="hero-right">
        <Ring :value="taskRate" :size="96" color="#ffe08a" track="rgba(255,255,255,.22)" :label="taskRate + '%'" sub="任务成功率" />
        <div class="hero-btns">
          <button class="btn btn-white" type="button" @click="router.push('/cert/certificates/apply')"><CIcon name="award" />申请证书</button>
          <button class="btn btn-glass" type="button" @click="router.push('/ops/tasks?status=FAILED')"><CIcon name="alert-triangle" />查看失败任务</button>
        </div>
      </div>
    </div>

    <!-- 指标卡（第 2 行） -->
    <div class="stats stagger">
      <div class="stat" @click="router.push('/resource/servers')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #3d63f5, #6f8bff)"><CIcon name="server" /></span>
        <span class="stat-label">服务器总数</span><div class="stat-val">{{ d?.servers.total ?? 0 }}<small>台</small></div>
        <div class="stat-foot">在线 <b style="color: var(--green-text)">{{ d?.servers.online ?? 0 }}</b> · 离线 <b style="color: var(--red-text)">{{ (d?.servers.total ?? 0) - (d?.servers.online ?? 0) }}</b></div>
      </div>
      <div class="stat" @click="router.push('/resource/domains')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #06b6d4, #67e8f9)"><CIcon name="globe" /></span>
        <span class="stat-label">域名总数</span><div class="stat-val">{{ d?.domains ?? 0 }}<small>个</small></div>
        <div class="stat-foot"><b>{{ d?.providers ?? 0 }}</b> 家 DNS 服务商</div>
      </div>
      <div class="stat" @click="router.push('/cert/certificates?tab=NORMAL')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #12b76a, #4ade9a)"><CIcon name="shield-check" /></span>
        <span class="stat-label">正常证书</span><div class="stat-val">{{ levels.NORMAL || 0 }}<small>张</small></div>
        <div class="stat-foot">占比 <b>{{ pct(levels.NORMAL || 0) }}%</b> · 续期 <b>{{ d?.certs.autoRenew ?? 0 }}</b></div>
      </div>
      <div class="stat" @click="router.push('/monitor/expiry')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #f59e0b, #fcd34d)"><CIcon name="clock" /></span>
        <span class="stat-label">即将到期</span><div class="stat-val">{{ expiring }}<small>张</small></div>
        <div class="stat-foot">严重 <b style="color: var(--red-text)">{{ levels.CRITICAL || 0 }}</b> · 警告 <b style="color: var(--orange-text)">{{ levels.WARN || 0 }}</b></div>
      </div>
      <div class="stat" @click="router.push('/cert/certificates?tab=ERROR')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #ef4444, #fb7f87)"><CIcon name="alert-triangle" /></span>
        <span class="stat-label">过期 / 异常</span><div class="stat-val">{{ (levels.EXPIRED || 0) + (levels.ERROR || 0) }}<small>张</small></div>
        <div class="stat-foot">过期 <b style="color: var(--rose-text)">{{ levels.EXPIRED || 0 }}</b> · 异常 <b style="color: var(--violet-text)">{{ levels.ERROR || 0 }}</b></div>
      </div>
    </div>

    <!-- 图表行（第 3 行） -->
    <div class="grid dash-charts">
      <CardShell title="证书到期趋势" icon="clock" sub="未来 13 周每周到期证书数量" link="到期监控" body-class="grid-body" @go="router.push('/monitor/expiry')">
        <div class="chart-holder"><ChartBox :option="trendOption" /></div>
        <div class="chart-legend"><span class="legend-item"><i style="background: linear-gradient(180deg, #7b61ff, #3d63f5)" />按周到期</span><span class="legend-item"><i style="background: #f97316" />14 天内</span><span class="legend-item" style="margin-left: auto; color: var(--t3)">未来 13 周共 <b style="color: var(--t1)">{{ trendTotal }} 张</b></span></div>
      </CardShell>
      <CardShell title="证书状态分布" icon="shield-check" sub="按到期预警级别" link="证书列表" body-class="grid-body no-gap" @go="router.push('/cert/certificates')">
        <div class="donut-col donut-sm">
          <div class="donut-chart"><ChartBox :option="donutOption" /></div>
          <div class="scroll-area" style="padding: 0 2px 0 0; align-self: stretch; min-height: 0; overflow-y: auto; overflow-x: hidden"><div class="legend-list">
            <div v-for="[k, name, color] in LEVEL_META" :key="k" class="legend-row" @click="router.push({ path: '/cert/certificates', query: { tab: k } })"><i :style="{ background: TONE_VAR[color] }" /><span>{{ name }}</span><b>{{ levels[k] || 0 }}</b><em>{{ pct(levels[k] || 0) }}%</em></div>
          </div></div>
        </div>
      </CardShell>
      <CardShell title="近 14 天任务执行" icon="list-checks" sub="申请 / 续期 / 部署 / 检测" link="任务管理" body-class="grid-body bars-body" @go="router.push('/ops/tasks')">
        <div class="bars-fill">
          <div class="bars">
            <div v-for="(b, i) in bars" :key="i" class="bar-col">
              <div class="bar-tip">{{ b.label }} · 成功 {{ b.ok }} / 失败 {{ b.bad }}</div>
              <div class="bar-stack" :style="{ height: Math.round(((b.ok + b.bad) / maxBar) * 100) + '%' }"><i v-if="b.ok" :style="{ flex: b.ok, background: 'linear-gradient(180deg,#8b6cff,#3d63f5)' }" /><i v-if="b.bad" :style="{ flex: b.bad, background: '#f9736b' }" /></div>
              <span>{{ i % 2 ? '' : b.label }}</span>
            </div>
          </div>
        </div>
        <div class="chart-legend"><span class="legend-item"><i style="background: linear-gradient(180deg, #8b6cff, #3d63f5)" />成功 <b>{{ okTasks }}</b></span><span class="legend-item"><i style="background: #f9736b" />失败 <b>{{ badTasks }}</b></span><span class="legend-item" style="margin-left: auto">成功率 <b style="color: var(--green-text)">{{ taskRate }}%</b></span></div>
        <div style="display: flex; gap: 6px; flex-wrap: wrap; padding-top: 10px; border-top: 1px solid var(--border); font-size: 12px; color: var(--t2)">
          <span class="tag" style="height: 22px"><span class="dot pulse" :style="{ width: '6px', height: '6px', background: d?.status?.mysql ? 'var(--green)' : 'var(--red)' }" />{{ d?.status?.mysql ? `MySQL 已连接${d.status.mysqlVersion ? ' · ' + d.status.mysqlVersion : ''}` : 'MySQL 不可用' }}</span>
          <span class="tag" style="height: 22px"><span class="dot pulse" :style="{ width: '6px', height: '6px', background: d?.status?.redis ? 'var(--green)' : 'var(--red)' }" />{{ d?.status?.redis ? 'Redis 已连接' : 'Redis 不可用' }}</span>
          <span class="tag" style="height: 22px"><span class="dot pulse" :style="{ width: '6px', height: '6px', background: d?.status?.workers ? 'var(--green)' : 'var(--red)' }" />Celery {{ d?.status?.workers ? `${d.status.workers} 个 worker 在线` : '无 worker 在线' }}</span>
          <span class="tag" style="height: 22px"><span class="dot pulse" :style="{ width: '6px', height: '6px', background: d?.status?.beatLastRun ? 'var(--green)' : 'var(--amber)' }" />Beat {{ d?.status?.beatLastRun ? '运行中' : '待调度' }}</span>
        </div>
      </CardShell>
    </div>

    <!-- 状态行（第 4 行） -->
    <div class="grid dash-bottom">
      <CardShell title="服务器运行状态" icon="server" :sub="`最近检测 ${d?.servers.lastCheckTime ? d.servers.lastCheckTime.slice(11, 16) : '—'} · 每 5 分钟自动检测`" link="服务器管理" flush @go="router.push('/resource/servers')">
        <div class="list">
          <div v-for="s in servers" :key="s.id" class="li" @click="router.push(`/resource/servers/${s.id}`)">
            <span class="ncell-ico bg-blue"><CIcon name="box" /></span>
            <div class="li-body" style="min-width: 0"><div class="li-title"><span class="ellipsis">{{ s.serverName }}</span></div><div class="li-desc mono ellipsis">{{ s.host }}:{{ s.sshPort }}<template v-if="s.nginxVersion"> · Nginx {{ s.nginxVersion }}</template></div></div>
            <div v-if="s.diskTotalGb" class="bar" style="width: 70px; align-self: center" :title="`磁盘 ${s.diskUsedGb || 0}G / ${s.diskTotalGb}G`"><i :style="{ width: diskPct(s) + '%', background: diskPct(s) > 80 ? 'var(--orange)' : 'var(--cyan)' }" /></div>
            <div style="display: flex; gap: 6px; flex: none"><Pill :map="M.SSH" :k="s.sshStatus" :text="s.sshStatus === 'ONLINE' && s.sshLatencyMs != null ? `在线 ${s.sshLatencyMs}ms` : undefined" /><Pill :map="M.NGINX" :k="s.nginxStatus" /></div>
          </div>
          <div v-if="!servers.length" class="tbl-empty"><CIcon name="server" /><div>暂无服务器</div></div>
        </div>
      </CardShell>
      <CardShell title="失败任务" icon="alert-triangle" :sub="`${d?.failedTasks ?? 0} 个任务执行失败且尚未解决`" link="全部" flush @go="router.push('/ops/tasks?status=FAILED')">
        <div class="list">
          <div v-for="t in failed" :key="t.id" class="li" @click="router.push(`/ops/tasks/${t.id}`)">
            <span class="ticon" :class="'bg-' + (TTYPE[t.taskType]?.[2] || 'gray')"><CIcon :name="TTYPE[t.taskType]?.[0] || 'hash'" /></span>
            <div class="li-body"><div class="li-title"><span class="mono" style="font-weight: 600">{{ t.taskNo }}</span><Pill :map="M.TASK" :k="t.taskStatus" /></div><div class="li-desc">{{ t.taskName }}</div><div v-if="t.errorMessage" class="li-desc" style="color: var(--red-text); white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical">{{ t.errorMessage }}</div></div>
            <div style="display: flex; flex-direction: column; align-items: flex-end; gap: 8px; flex: none"><span class="li-meta">{{ fmtTime(t.endTime || t.createTime) }}</span><button class="btn btn-xs btn-soft" type="button" @click.stop="retry(t)"><CIcon name="refresh" />重试</button></div>
          </div>
          <div v-if="!failed.length" class="tbl-empty"><CIcon name="check-circle" /><div>没有失败任务</div></div>
        </div>
      </CardShell>
      <section class="card tab-card">
        <div class="card-head">
          <div style="min-width: 0"><h3 class="card-title"><CIcon name="activity" />最近动态</h3></div>
          <a class="card-link" @click="router.push('/ops/tasks')">全部记录<CIcon name="chevron-right" /></a>
        </div>
        <div class="tabs">
          <div v-for="f in FEED" :key="f[0]" class="tab" :class="{ active: feed === f[0] }" @click="feed = f[0]">{{ f[1] }}</div>
        </div>
        <div class="tab-scroll">
          <template v-if="feed === 'deploy'">
            <div class="tl" style="padding: 14px 18px 6px; --tl-indent: 18px">
              <div v-for="x in d?.recentDeployments || []" :key="x.id" class="tl-item" :class="x.deployStatus === 'SUCCESS' ? 'ok' : x.deployStatus === 'ROLLED_BACK' ? 'warn' : 'fail'" @click="router.push('/cert/deployments')">
                <div class="tl-time">{{ x.deployTime }}</div>
                <div class="tl-title">{{ x.certName }} → {{ x.serverName }}</div>
                <div class="tl-desc"><Pill :map="M.DEPLOY" :k="x.deployStatus" /> <span class="mono" style="font-size: 11.5px">{{ x.version }}</span><template v-if="x.rollbackTime"> · 回滚于 {{ x.rollbackTime }}</template></div>
              </div>
              <div v-if="!(d?.recentDeployments || []).length" class="tbl-empty"><CIcon name="send" /><div>暂无部署记录</div></div>
            </div>
          </template>
          <table v-else-if="feed === 'issue'" class="tbl">
            <thead><tr><th>证书 / 域名</th><th>环境</th><th>状态</th><th class="col-md">时间</th></tr></thead>
            <tbody>
              <tr v-for="t in d?.issueTasks || []" :key="t.id" class="clickable" @click="router.push(`/ops/tasks/${t.id}`)">
                <td><div class="ncell"><span class="ncell-ico bg-violet"><CIcon name="award" /></span><div style="min-width: 0"><b class="ellipsis" style="max-width: 160px">{{ t.certificateName || t.taskName.replace('申请证书 ', '') }}</b><span class="sub mono">{{ t.taskNo }}</span></div></div></td>
                <td><span class="tag" :class="t.environment === 'staging' ? 'tag-amber' : 'tag-green'">{{ t.environment === 'staging' ? 'Staging' : 'Production' }}</span></td>
                <td><Pill :map="M.TASK" :k="t.taskStatus" /></td>
                <td class="col-md"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ fmtTime(t.createTime) }}</span></td>
              </tr>
              <tr v-if="!(d?.issueTasks || []).length"><td colspan="4"><div class="tbl-empty"><CIcon name="award" /><div>暂无证书申请任务</div></div></td></tr>
            </tbody>
          </table>
          <div v-else class="list">
            <div v-for="l in d?.opLogs || []" :key="l.id" class="li" @click="router.push('/log/operations')">
              <span class="avatar sm" :style="{ background: l.user === '系统' ? 'linear-gradient(135deg,#98a2b8,#bac2d2)' : 'linear-gradient(135deg,#3d63f5,#7b61ff)', margin: 0 }">{{ (l.user || '?').charAt(0) }}</span>
              <div class="li-body"><div class="li-title">{{ l.user }} <span style="font-weight: 500; color: var(--t2)">{{ l.action }}</span> <span class="tag">{{ l.moduleName }}</span></div><div class="li-desc ellipsis">{{ l.object }}</div></div>
              <span class="li-meta">{{ fmtTime(l.time) }}</span>
            </div>
            <div v-if="!(d?.opLogs || []).length" class="tbl-empty"><CIcon name="file-text" /><div>暂无操作日志</div></div>
          </div>
        </div>
      </section>
    </div>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
.stat { cursor: pointer; }
.hm { cursor: pointer; }
.donut-chart { width: 148px; height: 148px; }
/* 环图档位与原型 .donut-sm 一致（124px）；行高跟随卡片体，图例区拿到全部可用高度，仅在确实放不下时局部滚动 */
.donut-sm { grid-template-rows: minmax(0, 1fr); }
/* 单子项卡片不需要 grid-body 的两段 10px 行距，否则图例区少 20px 放不下 7 行 */
:deep(.card-body.no-gap) { row-gap: 0; }
/* 低分辨率下柱状图区至少保留 40px（放不下时卡片体局部滚动），避免只剩一条被裁切的坐标轴标签 */
:deep(.card-body.bars-body) { grid-template-rows: minmax(40px, 1fr) auto auto; }
.donut-sm .donut-chart { width: 124px; height: 124px; }
.chart-holder { min-height: 0; height: 100%; }
</style>
