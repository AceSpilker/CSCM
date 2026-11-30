<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { fmtTime } from '@/api/request'
import { domainApi, providerApi, serverApi } from '@/api/resource'
import http from '@/api/request'

const router = useRouter()
const servers = ref<any[]>([])
const domains = ref(0)
const providers = ref(0)
const recentTasks = ref<any[]>([])

const online = computed(() => servers.value.filter((s) => s.sshStatus === 'ONLINE').length)
const abnormal = computed(() => servers.value.filter((s) => s.status !== 'ENABLED' || s.sshStatus === 'OFFLINE').length)

const statusPill = (v: string) => (v === 'ONLINE' ? 'pill-green' : v === 'OFFLINE' ? 'pill-red' : 'pill-gray')
const taskPill = (s: string) =>
  s === 'SUCCESS' ? 'pill-green' : s === 'FAILED' ? 'pill-red' : s === 'RUNNING' ? 'pill-blue' : s === 'RETRYING' ? 'pill-amber' : 'pill-gray'

async function load() {
  const [s, d, p, t] = await Promise.all([
    serverApi.list({ page_size: 100 }),
    domainApi.list({ page_size: 1 }),
    providerApi.list({ page_size: 1 }),
    http.get('/api/v1/tasks/', { params: { page_size: 6 } }),
  ])
  servers.value = (s as any).list
  domains.value = (d as any).total
  providers.value = (p as any).total
  recentTasks.value = (t as any).list
}

onMounted(load)
</script>

<template>
  <PageShell title="" desc="">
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
          <b>{{ online }}<span style="font-size: 14px; opacity: 0.75">/{{ servers.length }}</span></b>
          <span>服务器在线</span>
        </div>
        <div class="hm" @click="router.push('/resource/domains')">
          <b>{{ domains }}</b><span>域名纳管</span>
        </div>
        <div class="hm" @click="router.push('/resource/dns-providers')">
          <b>{{ providers }}</b><span>DNS 服务商</span>
        </div>
        <div class="hm" @click="router.push('/monitor/expiry')">
          <b>0</b><span>30 天内到期</span>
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
        <div class="stat-val">{{ servers.length }}<small>台</small></div>
        <div class="stat-foot">在线 <b style="color: var(--green-text)">{{ online }}</b> · 离线 <b style="color: var(--red-text)">{{ servers.length - online }}</b></div>
      </div>
      <div class="stat" @click="router.push('/resource/domains')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #0ea5e9, #14b8a6)"><el-icon :size="20"><Link /></el-icon></span>
        <span class="stat-label">域名总数</span>
        <div class="stat-val">{{ domains }}<small>个</small></div>
        <div class="stat-foot">{{ providers }} 家 DNS 服务商</div>
      </div>
      <div class="stat" @click="router.push('/cert/certificates')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #12b76a, #14b8a6)"><el-icon :size="20"><Postcard /></el-icon></span>
        <span class="stat-label">证书总数</span>
        <div class="stat-val">0<small>张</small></div>
        <div class="stat-foot">阶段 2 上线申请后统计</div>
      </div>
      <div class="stat" @click="router.push('/monitor/expiry')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #f5a524, #f97316)"><el-icon :size="20"><AlarmClock /></el-icon></span>
        <span class="stat-label">30 天内到期</span>
        <div class="stat-val">0<small>张</small></div>
        <div class="stat-foot">每日 02:00 扫描</div>
      </div>
      <div class="stat" @click="router.push('/monitor/alerts')">
        <span class="stat-ico" style="background: linear-gradient(135deg, #ef4444, #e11d48)"><el-icon :size="20"><Warning /></el-icon></span>
        <span class="stat-label">未处理告警</span>
        <div class="stat-val">{{ abnormal }}<small>项</small></div>
        <div class="stat-foot">按「类型 + 对象」自动去重</div>
      </div>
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
            <span class="pill" :class="statusPill(s.sshStatus)"><span class="dot" />{{ s.sshStatus === 'ONLINE' ? '在线' : s.sshStatus === 'OFFLINE' ? '离线' : '未知' }}</span>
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
            <span class="pill" :class="taskPill(t.taskStatus)"><span class="dot" />{{ t.taskStatus }}</span>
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
  </PageShell>
</template>

<style scoped>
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