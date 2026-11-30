<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { serverApi } from '@/api/resource'

const route = useRoute()
const router = useRouter()
const server = ref<any>(null)

const statusType = (v: string) => (v === 'ONLINE' || v === 'RUNNING' || v === 'OK' ? 'success' : v === 'OFFLINE' || v === 'STOPPED' || v === 'WARN' ? 'danger' : 'info')
const kv = (s: any) => [
  ['地址', `${s.host}:${s.sshPort}`], ['SSH 用户', s.sshUsername], ['操作系统', s.osType],
  ['Nginx 路径', s.nginxPath], ['重载方式', s.nginxReloadMethod], ['部署根目录', s.sslBasePath],
  ['Host Key', s.hostKeyFingerprint], ['磁盘', s.diskTotalGb ? `${s.diskUsedGb}G / ${s.diskTotalGb}G` : '—'],
  ['最近检测', fmtTime(s.lastCheckTime)], ['创建时间', fmtTime(s.createTime)],
]

onMounted(async () => {
  server.value = await serverApi.detail(Number(route.params.id))
})
</script>

<template>
  <PageShell :title="server?.serverName || '服务器详情'" :desc="server ? `${server.host}:${server.sshPort} · ${server.osType || '—'}` : ''">
    <template #actions>
      <el-button @click="router.push('/resource/servers')">返回列表</el-button>
    </template>
    <div class="card" v-if="server">
      <div class="card-body">
        <div style="display: flex; gap: 10px; margin-bottom: 18px; flex-wrap: wrap">
          <el-tag :type="statusType(server.sshStatus)">SSH {{ server.sshStatus === 'ONLINE' ? '在线' : server.sshStatus === 'OFFLINE' ? '离线' : '未知' }}</el-tag>
          <el-tag :type="statusType(server.nginxStatus)">Nginx {{ server.nginxStatus === 'RUNNING' ? '运行中' : '未知' }} <template v-if="server.nginxVersion">v{{ server.nginxVersion }}</template></el-tag>
          <el-tag :type="statusType(server.dirPermStatus)">目录权限 {{ server.dirPermStatus }}</el-tag>
          <el-tag type="info">{{ server.domainCount }} 域名 · {{ server.certCount }} 证书</el-tag>
          <el-tag v-if="server.sshLatencyMs != null" type="primary" effect="plain">延迟 {{ server.sshLatencyMs }} ms</el-tag>
        </div>
        <div class="kv">
          <div v-for="[k, v] in kv(server)" :key="k" class="kv-item">
            <span>{{ k }}</span><b class="mono">{{ v }}</b>
          </div>
        </div>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.kv { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 24px; }
.kv-item { display: flex; justify-content: space-between; gap: 12px; border-bottom: 1px dashed var(--border); padding: 7px 2px; font-size: 13px; }
.kv-item span { color: var(--t3); white-space: nowrap; }
.kv-item b { font-weight: 550; color: var(--t1); word-break: break-all; text-align: right; }
.mono { font-family: var(--mono); }
</style>
