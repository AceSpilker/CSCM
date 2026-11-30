<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { credentialApi, serverApi } from '@/api/resource'

const router = useRouter()
const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const creds = ref<any[]>([])
const query = reactive({ page: 1, page_size: 20, search: '' })

const TABS = [['ALL', '全部'], ['ONLINE', '在线'], ['OFFLINE', '离线'], ['DISABLED', '已禁用']] as const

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
  // 测试连接（同步）：指纹不符 / 认证失败按业务错误提示
  const data: any = await serverApi.test(row.id)
  ElMessage.success(`在线 · 延迟 ${data.latencyMs}ms · Nginx ${data.nginx} ${data.nginxVersion || ''}`)
  await load()
}

async function check(row: any) {
  // 检测（202 + 任务号）：可跳转任务详情
  await serverApi.check(row.id)
  ElMessage.success(`检测任务已创建：${'任务 ' + row.serverName}（自动化管理 → 任务管理）`)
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
      <el-button @click="load"><el-icon><Refresh /></el-icon> 刷新</el-button>
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon> 新增服务器</el-button>
    </template>
    <div class="card">
      <div class="card-body flush">
        <div style="display: flex; align-items: center; gap: 10px; padding: 12px 18px 0">
          <el-radio-group v-model="tab" @change="((query.page = 1), load())">
            <el-radio-button v-for="[v, t] in TABS" :key="v" :value="v">{{ t }}</el-radio-button>
          </el-radio-group>
          <el-input v-model="query.search" placeholder="搜索名称、IP、用户" clearable style="width: 220px" @change="((query.page = 1), load())" />
        </div>
        <el-table :data="list" height="100%">
          <el-table-column label="服务器" min-width="190">
            <template #default="{ row }">
              <el-link type="primary" @click="router.push(`/resource/servers/${row.id}`)">
                <b>{{ row.serverName }}</b>
              </el-link>
              <div class="sub">{{ row.osType }}<template v-if="row.remark"> · {{ row.remark }}</template></div>
            </template>
          </el-table-column>
          <el-table-column label="地址" min-width="140">
            <template #default="{ row }"><span class="mono">{{ row.host }}:{{ row.sshPort }}</span></template>
          </el-table-column>
          <el-table-column label="SSH 用户" width="110">
            <template #default="{ row }"><span class="mono">{{ row.sshUsername }}</span></template>
          </el-table-column>
          <el-table-column label="Nginx" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="row.nginxStatus === 'RUNNING' ? 'success' : row.nginxStatus === 'STOPPED' ? 'danger' : 'info'">
                {{ row.nginxStatus === 'RUNNING' ? '运行中' : row.nginxStatus === 'STOPPED' ? '已停止' : '未知' }}
              </el-tag>
              <div class="sub mono" v-if="row.nginxVersion">v{{ row.nginxVersion }}</div>
            </template>
          </el-table-column>
          <el-table-column label="SSH 状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.sshStatus === 'ONLINE' ? 'success' : row.sshStatus === 'OFFLINE' ? 'danger' : 'info'">
                {{ row.sshStatus === 'ONLINE' ? '在线' : row.sshStatus === 'OFFLINE' ? '离线' : '未知' }}
              </el-tag>
              <div class="sub" v-if="row.sshLatencyMs != null">{{ row.sshLatencyMs }} ms</div>
            </template>
          </el-table-column>
          <el-table-column label="关联" width="130">
            <template #default="{ row }">
              <el-tag size="small" type="primary" effect="plain">{{ row.domainCount }} 域名</el-tag>
              <el-tag size="small" type="warning" effect="plain" style="margin-left: 4px">{{ row.certCount }} 证书</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最近检测" width="130">
            <template #default="{ row }"><span class="sub">{{ fmtTime(row.lastCheckTime) }}</span></template>
          </el-table-column>
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'ENABLED' ? 'success' : 'info'">{{ row.status === 'ENABLED' ? '启用' : '禁用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" align="right" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="testConn(row)">测试</el-button>
              <el-button link @click="check(row)">检测</el-button>
              <el-button link @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" @click="remove(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div style="display: flex; justify-content: flex-end; padding: 12px 18px">
          <el-pagination v-model:current-page="query.page" :page-size="query.page_size" :total="total" layout="total, prev, pager, next" @current-change="load" />
        </div>
      </div>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑服务器' : '新增服务器'" width="620px">
      <el-form label-width="130px">
        <el-form-item label="服务器名称" required><el-input v-model="dlg.serverName" :disabled="!!dlg.id" placeholder="唯一，如 gateway-01" /></el-form-item>
        <el-form-item label="地址" required><el-input v-model="dlg.host" placeholder="IP 或主机名" /></el-form-item>
        <el-form-item label="SSH 端口"><el-input-number v-model="dlg.sshPort" :min="1" :max="65535" /></el-form-item>
        <el-form-item label="SSH 用户" required><el-input v-model="dlg.sshUsername" placeholder="部署专用用户，如 cscm-deploy" /></el-form-item>
        <el-form-item label="SSH 凭证" required>
          <el-select v-model="dlg.credentialId" style="width: 100%" placeholder="选择凭证（凭证管理在下方域名页或暂用接口创建）">
            <el-option v-for="c in creds" :key="c.id" :value="c.id" :label="`${c.credentialName}（${c.keyType} · ${c.privateKeyMasked}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="Host Key 指纹" required>
          <el-input v-model="dlg.hostKeyFingerprint" :disabled="!!dlg.id" placeholder="SHA256:…（首连确认后不可随意变更）" class="mono-input" />
        </el-form-item>
        <el-form-item label="操作系统"><el-input v-model="dlg.osType" placeholder="ubuntu / debian / centos" /></el-form-item>
        <el-form-item label="Nginx 路径"><el-input v-model="dlg.nginxPath" class="mono-input" /></el-form-item>
        <el-form-item label="证书部署根目录"><el-input v-model="dlg.sslBasePath" class="mono-input" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="dlg.remark" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
.mono-input :deep(input) { font-family: var(--mono); }
</style>
