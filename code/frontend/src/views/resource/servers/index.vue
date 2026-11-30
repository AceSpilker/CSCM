<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { credentialApi, serverApi } from '@/api/resource'

const router = useRouter()
const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const creds = ref<any[]>([])
const query = reactive({ page: 1, page_size: 20, search: '' })

const TABS = [['ALL', '全部'], ['ONLINE', '在线'], ['OFFLINE', '离线'], ['DISABLED', '已禁用']] as const
const tabItems = computed(() => TABS.map(([k, label]) => ({ key: k, label })))

const sshPill = (v: string) => v === 'ONLINE' ? 'pill-green' : v === 'OFFLINE' ? 'pill-red' : 'pill-gray'
const sshText = (v: string) => v === 'ONLINE' ? '在线' : v === 'OFFLINE' ? '离线' : '未知'
const nginxPill = (v: string) => v === 'RUNNING' ? 'pill-green' : v === 'STOPPED' ? 'pill-red' : 'pill-gray'
const nginxText = (v: string) => v === 'RUNNING' ? '运行中' : v === 'STOPPED' ? '已停止' : '未知'
const diskPct = (row: any) => (row.diskTotalGb ? Math.round(((row.diskUsedGb || 0) / row.diskTotalGb) * 100) : null)

async function load() {
  const data: any = await serverApi.list({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
}

const dlg = reactive({
  visible: false, id: 0,
  serverName: '', host: '', sshPort: 22, sshUsername: '', credentialId: null as number | null,
  hostKeyFingerprint: '', osType: 'ubuntu', nginxPath: '/usr/sbin/nginx',
  nginxReloadMethod: 'signal', sslBasePath: '/etc/nginx/ssl', remark: '',
})

async function loadCreds() {
  const data: any = await credentialApi.list({ page: 1, page_size: 100 })
  creds.value = data.list
}

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, serverName: '', host: '', sshPort: 22, sshUsername: '',
    credentialId: creds.value[0]?.id ?? null, hostKeyFingerprint: '', osType: 'ubuntu',
    nginxPath: '/usr/sbin/nginx', nginxReloadMethod: 'signal', sslBasePath: '/etc/nginx/ssl', remark: '' })
}

function openEdit(row: any) {
  Object.assign(dlg, {
    visible: true, id: row.id, serverName: row.serverName, host: row.host, sshPort: row.sshPort,
    sshUsername: row.sshUsername, credentialId: row.credentialId, hostKeyFingerprint: row.hostKeyFingerprint,
    osType: row.osType, nginxPath: row.nginxPath, nginxReloadMethod: row.nginxReloadMethod,
    sslBasePath: row.sslBasePath, remark: row.remark,
  })
}

async function save() {
  if (!dlg.serverName || !dlg.host || !dlg.sshUsername || !dlg.credentialId)
    return ElMessage.warning('服务器名称 / 地址 / SSH 用户 / 凭证必填')
  const payload = { ...dlg, credentialId: dlg.credentialId }
  if (dlg.id) {
    await serverApi.update(dlg.id, payload)
    ElMessage.success('已保存')
  } else {
    await serverApi.create(payload)
    ElMessage.success('已创建（首次部署前请先「测试连接」确认指纹）')
  }
  dlg.visible = false
  await load()
}

async function testConn(row: any) {
  const data: any = await serverApi.test(row.id)
  ElMessage.success(`在线 · 延迟 ${data.latencyMs}ms · Nginx ${data.nginx} ${data.nginxVersion || ''}`)
  await load()
}

async function check(row: any) {
  const res: any = await serverApi.check(row.id)
  ElMessage.success(`检测任务已创建 ${res.taskNo}（自动化管理 → 任务管理）`)
}

async function batchCheck() {
  let n = 0
  for (const row of list.value.filter((x) => x.status === 'ENABLED')) {
    try {
      await serverApi.check(row.id)
      n++
    } catch { /* 已有同类任务在跑则跳过（3001） */ }
  }
  ElMessage.success(`已为 ${n} 台服务器创建检测任务（自动化管理 → 任务管理）`)
}

async function remove(row: any) {
  await ElMessageBox.confirm(`删除服务器「${row.serverName}」？删除后同名可重新创建。`, '删除服务器', { type: 'warning' })
  await serverApi.remove(row.id)
  ElMessage.success('已删除（逻辑删除）')
  await load()
}

onMounted(() => (load(), loadCreds()))
</script>

<template>
  <PageShell title="服务器管理" desc="统一管理需要部署证书的业务服务器；SSH 凭证加密存储，Host Key 严格校验">
    <template #actions>
      <button class="btn" @click="batchCheck"><el-icon :size="14"><DataLine /></el-icon> 批量检测</button>
      <button class="btn" @click="load"><el-icon :size="14"><Refresh /></el-icon> 刷新</button>
      <button class="btn btn-primary" @click="openCreate"><el-icon :size="14"><Plus /></el-icon> 新增服务器</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索名称、IP、用户" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 台</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 220px">服务器</th><th>地址</th><th>SSH 用户</th><th>Nginx</th>
              <th>SSH 状态</th><th>关联</th><th>最近检测</th><th>状态</th><th style="width: 190px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id" class="clickable" @click="router.push(`/resource/servers/${row.id}`)">
              <td>
                <div class="ncell">
                  <span class="ncell-ico" style="background: var(--p-weak); color: var(--p-strong)"><el-icon :size="16"><Cpu /></el-icon></span>
                  <div>
                    <b>{{ row.serverName }}</b>
                    <span class="sub">{{ row.osType }}<template v-if="row.remark"> · {{ row.remark }}</template></span>
                  </div>
                </div>
              </td>
              <td><span class="mono num">{{ row.host }}:{{ row.sshPort }}</span></td>
              <td><span class="mono">{{ row.sshUsername }}</span></td>
              <td>
                <span class="pill" :class="nginxPill(row.nginxStatus)"><span class="dot" />{{ nginxText(row.nginxStatus) }}</span>
                <div class="sub mono" v-if="row.nginxVersion">v{{ row.nginxVersion }}</div>
              </td>
              <td>
                <span class="pill" :class="sshPill(row.sshStatus)"><span class="dot" />{{ sshText(row.sshStatus) }}</span>
                <div class="sub" v-if="row.sshLatencyMs != null">{{ row.sshLatencyMs }} ms</div>
              </td>
              <td>
                <div class="chips" style="flex-wrap: nowrap">
                  <span class="tag tag-blue">{{ row.domainCount }} 域名</span>
                  <span class="tag tag-violet">{{ row.certCount }} 证书</span>
                </div>
              </td>
              <td><span class="mono" style="font-size: 12px; color: var(--t2)">{{ fmtTime(row.lastCheckTime) }}</span></td>
              <td>
                <span class="pill" :class="row.status === 'ENABLED' ? 'pill-green' : 'pill-gray'">
                  <span class="dot" />{{ row.status === 'ENABLED' ? '启用' : '禁用' }}
                </span>
              </td>
              <td class="r">
                <div class="actions" @click.stop>
                  <button class="btn btn-soft btn-xs" @click="testConn(row)"><el-icon :size="12"><Connection /></el-icon> 测试</button>
                  <button class="btn btn-ghost btn-xs" @click="check(row)"><el-icon :size="12"><DataLine /></el-icon> 检测</button>
                  <button class="btn btn-ghost btn-xs" @click="openEdit(row)"><el-icon :size="12"><Edit /></el-icon></button>
                  <button class="btn btn-ghost btn-xs" style="color: var(--red-text)" @click="remove(row)"><el-icon :size="12"><Delete /></el-icon></button>
                </div>
              </td>
            </tr>
            <tr v-if="!list.length">
              <td colspan="9"><div class="tbl-empty"><el-icon :size="36" style="color: var(--t4)"><Box /></el-icon><div>暂无服务器，点击右上角「新增服务器」</div></div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <span>共 {{ total }} 条 · 每页 {{ query.page_size }} 条</span>
        <span class="spacer" />
        <button class="pg" :disabled="query.page <= 1" @click="((query.page--), load())"><el-icon :size="13"><ArrowLeft /></el-icon></button>
        <button class="pg active">{{ query.page }}</button>
        <button class="pg" :disabled="query.page * query.page_size >= total" @click="((query.page++), load())"><el-icon :size="13"><ArrowRight /></el-icon></button>
      </div>
    </section>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑服务器' : '新增服务器'" width="620px">
      <el-form label-width="130px">
        <el-form-item label="服务器名称" required><el-input v-model="dlg.serverName" :disabled="!!dlg.id" placeholder="唯一，如 gateway-01" /></el-form-item>
        <el-form-item label="地址" required><el-input v-model="dlg.host" placeholder="IP 或主机名" /></el-form-item>
        <el-form-item label="SSH 端口"><el-input-number v-model="dlg.sshPort" :min="1" :max="65535" /></el-form-item>
        <el-form-item label="SSH 用户" required><el-input v-model="dlg.sshUsername" placeholder="部署专用用户，如 cscm-deploy" /></el-form-item>
        <el-form-item label="SSH 凭证" required>
          <el-select v-model="dlg.credentialId" style="width: 100%" placeholder="选择凭证">
            <el-option v-for="c in creds" :key="c.id" :value="c.id" :label="`${c.credentialName}（${c.keyType} · ${c.privateKeyMasked}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="Host Key 指纹" required>
          <el-input v-model="dlg.hostKeyFingerprint" :disabled="!!dlg.id" placeholder="SHA256:…（首连确认后不可随意变更）" />
        </el-form-item>
        <el-form-item label="操作系统"><el-input v-model="dlg.osType" placeholder="ubuntu / debian / centos" /></el-form-item>
        <el-form-item label="Nginx 路径"><el-input v-model="dlg.nginxPath" /></el-form-item>
        <el-form-item label="证书部署根目录"><el-input v-model="dlg.sslBasePath" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="dlg.remark" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>
