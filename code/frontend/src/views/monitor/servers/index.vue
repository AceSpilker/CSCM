<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { fmtTime } from '@/api/request'
import { serverApi } from '@/api/resource'

const router = useRouter()
const list = ref<any[]>([])

const sshPill = (v: string) => (v === 'ONLINE' ? 'pill-green' : v === 'OFFLINE' ? 'pill-red' : 'pill-gray')
const sshText = (v: string) => (v === 'ONLINE' ? '在线' : v === 'OFFLINE' ? '离线' : '未知')
const diskPct = (s: any) => (s.diskTotalGb ? Math.round(((s.diskUsedGb || 0) / s.diskTotalGb) * 100) : null)
const diskColor = (p: number | null) => (p == null ? 'var(--t4)' : p > 80 ? 'var(--red)' : p > 60 ? 'var(--orange)' : 'var(--cyan)')

onMounted(async () => {
  const data: any = await serverApi.list({ page_size: 100 })
  list.value = data.list
})
</script>

<template>
  <PageShell title="服务器状态监控" desc="SSH / Nginx / 磁盘 / 目录权限每 5 分钟自动检测；离线服务器由补偿任务在恢复后补部署">
    <template #actions>
      <button class="btn" @click="$router.push('/resource/servers')"><el-icon :size="14"><Cpu /></el-icon> 服务器管理</button>
    </template>
    <div class="pg-body" style="grid-template-rows: minmax(0, 1fr)">
      <div class="grid" style="grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); overflow: auto; align-content: start; min-height: 0">
        <CardShell v-for="s in list" :key="s.id" :title="s.serverName" icon="Cpu" flush>
          <template #extra>
            <span class="pill" :class="sshPill(s.sshStatus)"><span class="dot" />{{ sshText(s.sshStatus) }}<template v-if="s.sshLatencyMs != null"> · {{ s.sshLatencyMs }}ms</template></span>
          </template>
          <div class="srv-body">
            <div class="srv-row"><span>地址</span><b class="mono">{{ s.host }}:{{ s.sshPort }}</b></div>
            <div class="srv-row"><span>Nginx</span>
              <b><span class="pill" :class="s.nginxStatus === 'RUNNING' ? 'pill-green' : s.nginxStatus === 'STOPPED' ? 'pill-red' : 'pill-gray'"><span class="dot" />{{ s.nginxStatus === 'RUNNING' ? '运行中' : '未知' }}</span>
              <template v-if="s.nginxVersion"> <span class="mono">v{{ s.nginxVersion }}</span></template></b></div>
            <div class="srv-row"><span>磁盘</span>
              <b v-if="diskPct(s) != null"><span class="bar" style="width: 90px; display: inline-block"><i :style="{ width: diskPct(s) + '%', background: diskColor(diskPct(s)) }" /></span> {{ s.diskUsedGb }}G / {{ s.diskTotalGb }}G</b>
              <b v-else style="color: var(--t3)">—</b></div>
            <div class="srv-row"><span>证书目录</span>
              <b><span class="pill" :class="s.dirPermStatus === 'OK' ? 'pill-green' : s.dirPermStatus === 'WARN' ? 'pill-amber' : 'pill-gray'">{{ s.dirPermStatus === 'OK' ? '正常' : s.dirPermStatus === 'WARN' ? '属主待修正' : '未知' }}</span></b></div>
            <div class="srv-row"><span>最近检测</span><b class="mono">{{ fmtTime(s.lastCheckTime) }}</b></div>
          </div>
          <div style="margin-top: 12px; text-align: right">
            <el-button size="small" @click="router.push(`/resource/servers/${s.id}`)">详情</el-button>
          </div>
        </CardShell>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.srv-body { display: grid; gap: 8px; font-size: 13px; }
.srv-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.srv-row span { color: var(--t3); }
.srv-row b { font-weight: 550; display: flex; align-items: center; gap: 8px; }
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
