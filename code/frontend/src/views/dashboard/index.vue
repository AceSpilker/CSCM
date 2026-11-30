<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { fmtTime } from '@/api/request'
import { monitorApi } from '@/api/monitor'
import ChartBox from '@/components/ChartBox.vue'
import { serverApi } from '@/api/resource'
import { taskStatusPill, taskStatusText } from '@/api/task'

const router = useRouter()
const stat = ref<any>(null)
const recentTasks = ref<any[]>([])
const servers = ref<any[]>([])

const abnormal = computed(() => (stat.value?.openAlerts || 0) + (stat.value?.failedTasks || 0))

const AXIS = { axisLabel: { color: '#98a2b8', fontSize: 10 }, axisLine: { lineStyle: { color: '#e8ecf3' } }, axisTick: { show: false } }

const trendOption = computed(() => ({
  grid: { left: 30, right: 10, top: 24, bottom: 22 },
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: (stat.value?.trend || []).map((t: any) => t.week), ...AXIS },
  yAxis: { type: 'value', minInterval: 1, ...AXIS, splitLine: { lineStyle: { color: '#f0f3f8' } } },
  series: [{
    type: 'bar', barMaxWidth: 18, itemStyle: { borderRadius: [5, 5, 0, 0], color: '#3d63f5' },
    data: (stat.value?.trend || []).map((t: any) => t.count),
  }],
}))

const LEVEL_COLORS = ['#12b76a', '#f5a524', '#f97316', '#ef4444', '#e11d48']
const LEVEL_NAMES = ['正常', '提醒', '警告', '严重警告', '已过期']

const donutOption = computed(() => {
  const levels = stat.value?.certs?.levels || {}
  const data = LEVEL_NAMES.map((name, i) => ({ name, value: levels[['NORMAL', 'REMIND', 'WARN', 'CRITICAL', 'EXPIRED'][i]] || 0 }))
    .filter((d) => d.value > 0)
  return {
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, icon: 'circle', itemWidth: 9, itemHeight: 9, textStyle: { color: '#596683', fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['52%', '78%'], center: ['50%', '44%'],
      itemStyle: { borderRadius: 4, borderColor: '#fff', borderWidth: 2 },
      label: { show: false }, data: data.map((d, i) => ({ ...d, itemStyle: { color: LEVEL_COLORS[i] } })),
    }],
  }
})

const barsOption = computed(() => {
  const bars = stat.value?.taskBars || []
  return {
    grid: { left: 30, right: 10, top: 24, bottom: 22 },
    tooltip: { trigger: 'axis' },
    legend: { data: ['成功', '失败'], top: 0, right: 0, icon: 'circle', itemWidth: 9, itemHeight: 9, textStyle: { color: '#596683', fontSize: 11 } },
    xAxis: { type: 'category', data: bars.map((_: any, i: number) => { const d = new Date(Date.now() - (13 - i) * 86400000); return (d.getMonth() + 1) + '/' + d.getDate() }), ...AXIS },
    yAxis: { type: 'value', minInterval: 1, ...AXIS, splitLine: { lineStyle: { color: '#f0f3f8' } } },
    series: [
      { name: '成功', type: 'bar', stack: 't', barMaxWidth: 16, itemStyle: { color: '#3d63f5', borderRadius: [0, 0, 0, 0] }, data: bars.map((b: any) => b[0]) },
      { name: '失败', type: 'bar', stack: 't', barMaxWidth: 16, itemStyle: { color: '#f9736b', borderRadius: [5, 5, 0, 0] }, data: bars.map((b: any) => b[1]) },
    ],
  }
})

const taskPill = (s: string) =>
  s === 'SUCCESS' ? 'pill-green' : s === 'FAILED' ? 'pill-red' : s === 'RUNNING' ? 'pill-blue' : s === 'RETRYING' ? 'pill-amber' : 'pill-gray'

async function load() {
  const data: any = await monitorApi.dashboard()
  stat.value = data
  recentTasks.value = data.recentTasks || []
  const sv: any = await serverApi.list({ page_size: 100 })
  servers.value = sv.list
}

onMounted(load)
</script>

<template>
  <PageShell title="" desc="">
    <div class="fill-grid lay-dash">
    <!-- Hero：系统概览（原型 .hero） -->
    <div class="hero">
      <div class="hero-main">
        <div class="hero-eyebrow">系统概览 · 证书集中管理平台 V2.0</div>
        <div class="hero-title">
          平台运行正常
          <span class="pill pill-amber"><span class="dot" />{{ abnormal }} 项待处理</span>
        </div>
        <div class="hero-sub">DNS-01 自动申请 · Certbot 自动续期 · SSH 安全分发 · 到期监控告警</div>
      </div>
      <div class="hero-metrics">
        <div class="hm" @click="router.push('/resource/servers')">
          <b>{{ stat?.servers.online }}<span style="font-size: 14px; opacity: 0.75">/{{ stat?.servers.total }}</span></b>
          <span>服务器在线</span>
        </div>
        <div class="hm" @click="router.push('/resource/domains')">
          <b>{{ stat?.domains }}</b><span>域名纳管</span>
        </div>
        <div class="hm" @click="router.push('/resource/dns-providers')">
          <b>{{ stat?.providers }}</b><span>DNS 服务商</span>
        </div>
        <div class="hm" @click="router.push('/monitor/expiry')">
          <b>{{ stat?.certs.expiring30 }}</b><span>30 天内到期</span>
        </div>
      </div>
      <div class="hero-right">
        <button class="btn btn-white" @click="router.push('/cert/certificates/apply')">
          <el-icon :size="14"><EditPen /></el-icon> 申请证书
        </button>
        <button class="btn btn-glass" @click="router.push('/ops/tasks?status=FAILED')">
          <el-icon :size="14"><Warning /></el-icon> 查看失败任务
        </button>
      </div>
    </div>

    <!-- 指标卡行（原型 .stats） -->
    <div class="stats">
      <div class="stat" @click="router.push('/resource/servers')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #3d63f5, #7b61ff)"><el-icon :size="20"><Cpu /></el-icon></span>
        <span class="stat-label">服务器总数</span>
        <div class="stat-val">{{ stat?.servers.total }}<small>台</small></div>
        <div class="stat-foot">在线 <b style="color: var(--green-text)">{{ stat?.servers.online }}</b> · 离线 <b style="color: var(--red-text)">{{ stat ? stat.servers.total - stat.servers.online : 0 }}</b></div>
      </div>
      <div class="stat" @click="router.push('/resource/domains')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #0ea5e9, #14b8a6)"><el-icon :size="20"><Link /></el-icon></span>
        <span class="stat-label">域名总数</span>
        <div class="stat-val">{{ stat?.domains }}<small>个</small></div>
        <div class="stat-foot">{{ stat?.providers }} 家 DNS 服务商</div>
      </div>
      <div class="stat" @click="router.push('/cert/certificates')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #12b76a, #14b8a6)"><el-icon :size="20"><Postcard /></el-icon></span>
        <span class="stat-label">证书总数</span>
        <div class="stat-val">{{ stat?.certs.total }}<small>张</small></div>
        <div class="stat-foot">正常 {{ stat?.certs.levels.NORMAL || 0 }} · 自动续期 {{ stat?.certs.autoRenew }}</div>
      </div>
      <div class="stat" @click="router.push('/monitor/expiry')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #f5a524, #f97316)"><el-icon :size="20"><AlarmClock /></el-icon></span>
        <span class="stat-label">30 天内到期</span>
        <div class="stat-val">{{ stat?.certs.expiring30 }}<small>张</small></div>
        <div class="stat-foot">每日 02:00 扫描 · 阈值 30/15/7/1 天</div>
      </div>
      <div class="stat" @click="router.push('/monitor/alerts')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #ef4444, #e11d48)"><el-icon :size="20"><Warning /></el-icon></span>
        <span class="stat-label">未处理告警</span>
        <div class="stat-val">{{ stat?.openAlerts }}<small>项</small></div>
        <div class="stat-foot">按「类型 + 对象」自动去重</div>
      </div>
    </div>

    <!-- 图表行（原型 dash-charts）：到期趋势 / 状态分布 / 近 14 天任务执行 -->
    <div class="grid dash-charts">
      <CardShell title="证书到期趋势" icon="DataLine" sub="未来 13 周每周到期证书数量" flush>
        <template #extra><a class="card-link" @click="router.push('/monitor/expiry')">到期监控 →</a></template>
        <div class="chart-holder">
          <ChartBox :option="trendOption" />
        </div>
      </CardShell>
      <CardShell title="证书状态分布" icon="Postcard" sub="按到期预警级别" flush>
        <div class="chart-holder">
          <ChartBox :option="donutOption" />
        </div>
      </CardShell>
      <CardShell title="近 14 天任务执行" icon="Operation" sub="成功 / 失败（ssl_task 统计）" flush>
        <div class="chart-holder">
          <ChartBox :option="barsOption" />
        </div>
      </CardShell>
    </div>

    <!-- 底部三栏：服务器运行状态 / 最近任务 / 快捷入口 -->
    <div class="grid dash-bottom">
      <CardShell title="服务器运行状态" icon="Cpu" sub="每 5 分钟自动检测" flush>
        <template #extra>
          <a class="card-link" @click="router.push('/resource/servers')">服务器管理 →</a>
        </template>
        <div class="list">
          <div v-for="s in servers.slice(0, 6)" :key="s.id" class="li" @click="router.push(`/resource/servers/${s.id}`)">
            <span class="ncell-ico" style="background: var(--p-weak); color: var(--p-strong)"><el-icon :size="16"><Cpu /></el-icon></span>
            <div class="li-body">
              <div class="li-title">{{ s.serverName }}</div>
              <div class="li-desc mono">{{ s.host }}:{{ s.sshPort }}<template v-if="s.nginxVersion"> · Nginx v{{ s.nginxVersion }}</template></div>
            </div>
            <span class="pill" :class="s.sshStatus === 'ONLINE' ? 'pill-green' : s.sshStatus === 'OFFLINE' ? 'pill-red' : 'pill-gray'"><span class="dot" />{{ s.sshStatus === 'ONLINE' ? '在线' : s.sshStatus === 'OFFLINE' ? '离线' : '未知' }}</span>
          </div>
          <div v-if="!servers.length" class="tbl-empty" style="padding: 30px 0">暂无服务器</div>
        </div>
      </CardShell>

      <CardShell title="最近任务" icon="List" sub="申请 / 续期 / 部署 / 检测" flush>
        <template #extra>
          <a class="card-link" @click="router.push('/ops/tasks')">任务管理 →</a>
        </template>
        <div class="list">
          <div v-for="t in recentTasks" :key="t.id" class="li" @click="router.push(`/ops/tasks/${t.id}`)">
            <div class="li-body">
              <div class="li-title mono" style="font-size: 12.5px">{{ t.taskNo }}</div>
              <div class="li-desc">{{ t.taskName }}</div>
            </div>
            <span class="pill" :class="taskStatusPill[t.taskStatus]"><span class="dot" />{{ taskStatusText[t.taskStatus] }}</span>
            <span class="li-meta">{{ fmtTime(t.createTime).slice(5) }}</span>
          </div>
          <div v-if="!recentTasks.length" class="tbl-empty" style="padding: 30px 0">暂无任务记录</div>
        </div>
      </CardShell>

      <CardShell title="快捷入口" icon="Promotion">
        <div class="quick-grid">
          <div class="quick-item" @click="router.push('/resource/servers')">
            <el-icon :size="16" style="color: var(--p)"><Cpu /></el-icon><span>登记服务器</span>
          </div>
          <div class="quick-item" @click="router.push('/resource/dns-providers')">
            <el-icon :size="16" style="color: var(--cyan-text)"><Connection /></el-icon><span>添加 DNS 服务商</span>
          </div>
          <div class="quick-item" @click="router.push('/cert/certificates/apply')">
            <el-icon :size="16" style="color: var(--green-text)"><EditPen /></el-icon><span>申请证书（Staging）</span>
          </div>
          <div class="quick-item" @click="router.push('/ops/renewal')">
            <el-icon :size="16" style="color: var(--amber-text)"><RefreshRight /></el-icon><span>续期策略配置</span>
          </div>
          <div class="quick-item" @click="router.push('/monitor/alerts')">
            <el-icon :size="16" style="color: var(--red-text)"><Bell /></el-icon><span>告警记录</span>
          </div>
          <div class="quick-item" @click="router.push('/system/config')">
            <el-icon :size="16" style="color: var(--violet-text)"><Tools /></el-icon><span>系统配置</span>
          </div>
        </div>
        <div class="notice-tip">
          <span class="dot dot-blue pulse-blue" style="margin-top: 5px" />
          <div>
            <b>开发约定</b>：ACME 一律使用 Staging 环境；生产签发需经授权（原方案 §22.3）。
          </div>
        </div>
      </CardShell>
    </div>
    </div>
  </PageShell>
</template>

<style scoped>
.fill-grid { display: grid; min-height: 0; grid-template-rows: auto auto minmax(0, 1fr); }
.quick-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.quick-item {
  display: flex; align-items: center; gap: 9px; padding: 11px 13px;
  border: 1px solid var(--border); border-radius: 10px; cursor: pointer;
  font-size: 13px; color: var(--t1); transition: 0.15s;
}
.quick-item:hover { border-color: #c3cdff; background: #f8faff; box-shadow: var(--sh); }
.notice-tip {
  display: flex; gap: 9px; margin-top: 14px; padding: 11px 13px;
  background: var(--p-weak); border-radius: 10px; font-size: 12.5px; color: var(--t2); line-height: 1.6;
}
.stat { cursor: pointer; }
.hm { cursor: pointer; }
</style>

__zcode_status=$?
if [ "$__zcode_status" -eq 0 ]; then pwd -P > '/var/folders/sx/3g131pc13y742s7mlzzrfrb80000gn/T/zcode-91711ba0-6c54-4e36-9016-3ab8aa43f683-cwd'; fi
exit "$__zcode_status"