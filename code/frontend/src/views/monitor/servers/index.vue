<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import ChartBox from '@/components/ChartBox.vue'
import { toast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { monitorApi } from '@/api/monitor'

const router = useRouter()
const data = ref<any>(null)
const osColor = (k: string) => ({ ubuntu: ['#fff0e9', '#e95420'], debian: ['#fdeff1', '#a81d33'], centos: ['#faedf6', '#932279'] } as Record<string, string[]>)[k] || ['#f1f4fa', '#596683']

async function load() { data.value = await monitorApi.servers() }
const servers = computed(() => data.value?.list || [])

/** 近 24 小时在线率（按小时采样，来自 SERVER_CHECK 任务结果） */
const hoursOption = computed(() => {
  const h: any[] = data.value?.hours || []
  return {
    grid: { left: 36, right: 12, top: 18, bottom: 28 },
    tooltip: { trigger: 'axis', formatter: (p: any) => (p[0].value == null ? `${p[0].name}<br/>无采样` : `${p[0].axisValueLabel}<br/>在线率 <b>${p[0].value}%</b>`) },
    xAxis: { type: 'category', boundaryGap: false, data: h.map((x) => x.hour), axisLine: { lineStyle: { color: '#e6eaf2' } }, axisLabel: { color: '#8d97b8', fontSize: 11 }, axisTick: { show: false } },
    yAxis: { type: 'value', min: 0, max: 100, splitLine: { lineStyle: { color: '#f0f3f8' } }, axisLabel: { color: '#8d97b8', fontSize: 11, formatter: '{value}%' } },
    series: [{
      type: 'line', smooth: true, symbol: 'none', data: h.map((x) => x.rate), connectNulls: true,
      lineStyle: { color: '#12b76a', width: 2.2 },
      areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(18,183,106,.28)' }, { offset: 1, color: 'rgba(18,183,106,0)' }] } },
    }],
  }
})

async function checkAll() {
  const r: any = await monitorApi.serversCheck()
  toast.info('服务器连接检测', `已为 ${r.count} 台服务器创建检测任务 · 已进入后台队列，可在任务管理中查看进度`)
}
const ck = (ok: boolean, warn: boolean, offline: boolean) => (ok ? 'ok' : warn ? 'warn' : offline ? 'na' : 'fail')
const ckIcon = (ok: boolean, warn: boolean, offline: boolean) => (ok ? 'check-circle' : warn ? 'alert-triangle' : offline ? 'info' : 'x-circle')

onMounted(load)
</script>

<template>
  <PageShell title="服务器状态监控" desc="每 5 分钟检测 SSH 连通性、Nginx 运行状态、磁盘空间与证书目录权限" layout="lay-auto-1fr">
    <template #actions>
      <span class="tag tag-green" style="height: 26px"><CIcon name="clock" />上次检测 {{ data?.lastCheckTime ? data.lastCheckTime.slice(5, 16) : '—' }}</span>
      <button v-if="$can('resource:server:check')" class="btn btn-primary" type="button" @click="checkAll"><CIcon name="activity" />立即全量检测</button>
    </template>

    <div class="grid row-cards-5">
      <div v-for="s in servers" :key="s.id" class="srv-card" @click="router.push(`/resource/servers/${s.id}`)">
        <div class="srv-top">
          <span class="ncell-ico" :style="{ background: osColor(s.osType)[0], color: osColor(s.osType)[1], width: '40px', height: '40px', borderRadius: '11px' }"><CIcon name="server" /></span>
          <div style="flex: 1; min-width: 0"><b style="font-size: 14.5px">{{ s.serverName }}</b><div class="muted mono" style="font-size: 12px">{{ s.host }}:{{ s.sshPort }}</div></div>
          <Pill :map="M.SRV" :k="s.status" />
        </div>
        <div class="srv-checks">
          <div class="srv-check" :class="ck(s.sshStatus === 'ONLINE', false, s.sshStatus === 'OFFLINE')"><CIcon :name="ckIcon(s.sshStatus === 'ONLINE', false, s.sshStatus === 'OFFLINE')" />SSH<b>{{ s.sshLatencyMs != null ? s.sshLatencyMs + ' ms' : s.sshStatus === 'OFFLINE' ? '超时' : '—' }}</b></div>
          <div class="srv-check" :class="ck(s.nginxStatus === 'RUNNING', false, s.sshStatus === 'OFFLINE')"><CIcon :name="ckIcon(s.nginxStatus === 'RUNNING', false, s.sshStatus === 'OFFLINE')" />Nginx<b>{{ s.nginxStatus === 'RUNNING' && s.nginxVersion ? 'v' + s.nginxVersion : '未知' }}</b></div>
          <div class="srv-check" :class="ck(!!s.diskTotalGb && (s.diskUsedGb || 0) / s.diskTotalGb < 0.8, !!s.diskTotalGb && (s.diskUsedGb || 0) / s.diskTotalGb >= 0.8, s.sshStatus === 'OFFLINE')"><CIcon :name="ckIcon(!!s.diskTotalGb && (s.diskUsedGb || 0) / s.diskTotalGb < 0.8, !!s.diskTotalGb && (s.diskUsedGb || 0) / s.diskTotalGb >= 0.8, s.sshStatus === 'OFFLINE')" />磁盘<b>{{ s.diskTotalGb ? `${s.diskUsedGb || 0}G` : '—' }}</b></div>
          <div class="srv-check" :class="ck(s.dirPermStatus === 'OK', s.dirPermStatus === 'WARN', s.sshStatus === 'OFFLINE')"><CIcon :name="ckIcon(s.dirPermStatus === 'OK', s.dirPermStatus === 'WARN', s.sshStatus === 'OFFLINE')" />目录权限<b>{{ s.dirPermStatus === 'OK' ? '正常' : s.dirPermStatus === 'WARN' ? '异常' : '—' }}</b></div>
        </div>
        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 12px; font-size: 11.5px; color: var(--t3)"><span>最近检测 {{ s.lastCheckTime ? s.lastCheckTime.slice(11, 16) : '—' }}</span><span>{{ s.certCount }} 张证书 · {{ s.domainCount }} 个域名</span></div>
      </div>
      <div v-if="!servers.length" class="bucket" style="--bc: var(--t4)"><div class="bucket-head"><CIcon name="server" />暂无服务器</div><div class="bucket-val">0</div><div class="bucket-sub">请先在「服务器管理」中添加</div></div>
    </div>

    <CardShell title="近 24 小时可用率" icon="activity" sub="按小时采样（取服务器检测任务结果）">
      <template #extra>
        <div class="chart-legend" style="padding-top: 16px">
          <span class="legend-item"><i style="background: #12b76a" />在线率 {{ data?.total ? Math.round(100 * data.online / data.total) : '—' }}%（{{ data?.online ?? 0 }} / {{ data?.total ?? 0 }}）</span>
          <span v-for="s in servers.filter((x: any) => x.sshStatus === 'OFFLINE')" :key="s.id" class="legend-item" style="color: var(--red-text)"><i style="background: #ef4444" />{{ s.serverName }} 离线</span>
        </div>
      </template>
      <div style="display: grid; grid-template-rows: minmax(0, 1fr); height: 100%; min-height: 0"><ChartBox :option="hoursOption" /></div>
    </CardShell>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
