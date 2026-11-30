<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { domainApi, providerApi, serverApi } from '@/api/resource'

const list = ref<any[]>([])
const total = ref(0)
const servers = ref<any[]>([])
const providers = ref<any[]>([])
const query = reactive({ page: 1, page_size: 20, search: '', server_id: '' })

const checkLabel: Record<string, string> = { OK: '解析正常', WARN: '警告', FAIL: '异常', UNKNOWN: '未检测' }

async function load() {
  const data: any = await domainApi.list({ ...query, server_id: query.server_id || undefined })
  list.value = data.list
  total.value = data.total
}

async function loadRefs() {
  const [s, p] = await Promise.all([serverApi.list({ page_size: 100 }), providerApi.list({ page_size: 100 })])
  servers.value = (s as any).list
  providers.value = (p as any).list
}

const dlg = reactive({ visible: false, id: 0, domainName: '', serverId: null as number | null, dnsProviderId: null as number | null, remark: '' })

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, domainName: '', serverId: servers.value[0]?.id ?? null, dnsProviderId: providers.value[0]?.id ?? null, remark: '' })
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, domainName: row.domainName, serverId: row.serverId, dnsProviderId: row.dnsProviderId, remark: row.remark })
}
async function save() {
  if (!dlg.domainName) return ElMessage.warning('域名必填')
  if (dlg.id) await domainApi.update(dlg.id, { serverId: dlg.serverId, dnsProviderId: dlg.dnsProviderId, remark: dlg.remark })
  else await domainApi.create({ domainName: dlg.domainName, serverId: dlg.serverId, dnsProviderId: dlg.dnsProviderId, remark: dlg.remark })
  ElMessage.success('已保存')
  dlg.visible = false
  await load()
}
async function check(row: any) {
  await domainApi.check(row.id)
  ElMessage.success('解析检测任务已创建（自动化管理 → 任务管理 查看进度）')
}

async function batchCheck() {
  let n = 0
  for (const row of list.value) {
    try {
      await domainApi.check(row.id)
      n++
    } catch { /* 去重冲突跳过 */ }
  }
  ElMessage.success(`已为 ${n} 个域名创建解析检测任务`)
}
async function remove(row: any) {
  await ElMessageBox.confirm(`删除域名「${row.domainName}」？已被证书覆盖时会被阻止。`, '删除域名', { type: 'warning' })
  await domainApi.remove(row.id)
  ElMessage.success('已删除（逻辑删除）')
  await load()
}
const serverName = (id: number) => servers.value.find((s) => s.id === id)?.serverName || id
const providerName = (id: number) => providers.value.find((p) => p.id === id)?.providerName || id

onMounted(async () => (await loadRefs(), load()))
</script>

<template>
  <PageShell title="域名管理" desc="管理需要签发 HTTPS 证书的域名；统一采用 DNS-01 验证，_acme-challenge 记录由平台自动维护">
    <template #actions>
      <button class="btn" @click="batchCheck"><el-icon :size="14"><Refresh /></el-icon> 全量检测解析</button>
      <button class="btn btn-primary" @click="openCreate"><el-icon :size="14"><Plus /></el-icon> 新增域名</button>
    </template>
    <div class="card">
      <div class="card-body flush">
        <div style="display: flex; gap: 10px; padding: 12px 18px 0">
          <el-input v-model="query.search" placeholder="搜索域名" clearable style="width: 220px" @change="((query.page = 1), load())" />
          <el-select v-model="query.server_id" placeholder="全部服务器" clearable style="width: 180px" @change="((query.page = 1), load())">
            <el-option v-for="s in servers" :key="s.id" :value="s.id" :label="s.serverName" />
          </el-select>
        </div>
        <el-table :data="list" height="100%">
          <el-table-column label="域名" min-width="200">
            <template #default="{ row }"><b class="mono">{{ row.domainName }}</b><div class="sub" v-if="row.remark">{{ row.remark }}</div></template>
          </el-table-column>
          <el-table-column label="所属服务器" min-width="150">
            <template #default="{ row }"><span class="mono">{{ serverName(row.serverId) }}</span></template>
          </el-table-column>
          <el-table-column label="DNS 服务商" min-width="130">
            <template #default="{ row }">{{ providerName(row.dnsProviderId) }}</template>
          </el-table-column>
          <el-table-column label="解析记录" min-width="180">
            <template #default="{ row }"><span v-if="row.recordValue" class="mono">{{ row.recordType }} {{ row.recordValue }}</span><span v-else style="color: var(--t4)">—</span></template>
          </el-table-column>
          <el-table-column label="关联证书" min-width="160">
            <template #default="{ row }">
              <span v-if="row.certName">{{ row.certName }}</span>
              <span v-else style="color: var(--t4)">未关联</span>
            </template>
          </el-table-column>
          <el-table-column label="解析状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="row.dnsCheckStatus === 'OK' ? 'success' : row.dnsCheckStatus === 'FAIL' ? 'danger' : row.dnsCheckStatus === 'WARN' ? 'warning' : 'info'">
                {{ checkLabel[row.dnsCheckStatus] || row.dnsCheckStatus }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最近检测" width="150">
            <template #default="{ row }">{{ fmtTime(row.lastDnsCheckTime) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="150" align="right" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="check(row)">检测</el-button>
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

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑域名' : '新增域名'" width="480px">
      <el-form label-width="110px">
        <el-form-item label="域名" required><el-input v-model="dlg.domainName" :disabled="!!dlg.id" placeholder="如 api.example.com" class="mono-input" /></el-form-item>
        <el-form-item label="所属服务器" required>
          <el-select v-model="dlg.serverId" style="width: 100%">
            <el-option v-for="s in servers" :key="s.id" :value="s.id" :label="s.serverName" />
          </el-select>
        </el-form-item>
        <el-form-item label="DNS 服务商" required>
          <el-select v-model="dlg.dnsProviderId" style="width: 100%">
            <el-option v-for="p in providers" :key="p.id" :value="p.id" :label="`${p.providerName}（${p.zoneName}）`" />
          </el-select>
          <div style="font-size: 12px; color: var(--t3)">服务商必须能管理该域名所在 Zone</div>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="dlg.remark" /></el-form-item>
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
