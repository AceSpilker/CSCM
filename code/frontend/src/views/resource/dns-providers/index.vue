<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { domainApi, providerApi } from '@/api/resource'

const list = ref<any[]>([])

async function load() {
  const data: any = await providerApi.list()
  list.value = data.list
}

const dlg = reactive({
  visible: false, id: 0, providerName: '', providerType: 'cloudflare', strategy: 'certbot_plugin',
  certbotPlugin: 'dns-cloudflare', zoneName: '', authType: 'token',
  credentialJson: '', propagationSeconds: 60, apiBaseUrl: '', remark: '',
})
const rotateDlg = reactive({ visible: false, id: 0, name: '', credentialJson: '' })

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, providerName: '', providerType: 'cloudflare', strategy: 'certbot_plugin',
    certbotPlugin: 'dns-cloudflare', zoneName: '', authType: 'token', credentialJson: '',
    propagationSeconds: 60, apiBaseUrl: '', remark: '' })
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, providerName: row.providerName, providerType: row.providerType,
    strategy: row.strategy, certbotPlugin: row.certbotPlugin, zoneName: row.zoneName, authType: row.authType,
    credentialJson: '', propagationSeconds: row.propagationSeconds, apiBaseUrl: row.apiBaseUrl, remark: row.remark })
}
async function save() {
  if (!dlg.providerName || !dlg.zoneName || (!dlg.id && !dlg.credentialJson))
    return ElMessage.warning('名称 / Zone 必填；新建必须录入凭证')
  let credential: Record<string, unknown> | undefined
  if (dlg.credentialJson) {
    try {
      credential = JSON.parse(dlg.credentialJson)
    } catch {
      return ElMessage.warning('凭证须为 JSON，如 {"apiToken":"…"}')
    }
  }
  const payload = { ...dlg, credential, zoneName: dlg.zoneName.trim().toLowerCase() }
  if (dlg.id) await providerApi.update(dlg.id, payload)
  else await providerApi.create(payload)
  ElMessage.success('已保存（凭证 AES-GCM 加密，仅回显末 4 位）')
  dlg.visible = false
  await load()
}
async function test(row: any) {
  const data: any = await providerApi.test(row.id)
  ElMessage.success(`凭证有效（${(data.fields || []).join('、')}）`)
  await load()
}
async function openRotate(row: any) {
  Object.assign(rotateDlg, { visible: true, id: row.id, name: row.providerName, credentialJson: '' })
}
async function rotate() {
  let credential: Record<string, unknown>
  try {
    credential = JSON.parse(rotateDlg.credentialJson)
  } catch {
    return ElMessage.warning('新凭证须为 JSON')
  }
  await providerApi.rotate(rotateDlg.id, credential)
  ElMessage.success('凭证已轮换（旧密文立即失效）')
  rotateDlg.visible = false
  await load()
}
async function remove(row: any) {
  await ElMessageBox.confirm(`删除 DNS 服务商「${row.providerName}」？已关联域名时会被阻止。`, '删除服务商', { type: 'warning' })
  await providerApi.remove(row.id)
  ElMessage.success('已删除（逻辑删除）')
  await load()
}
const credType = (s: string) => (s === 'VALID' ? 'success' : s === 'EXPIRED' ? 'danger' : s === 'INVALID' ? 'danger' : 'info')

onMounted(load)
</script>

<template>
  <PageShell title="DNS 服务商" desc="凭证仅在中央服务器加密保存，业务服务器不保存任何 DNS 凭证；API 只回显末 4 位">
    <template #actions>
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon> 添加 DNS 服务商</el-button>
    </template>
    <div class="prov-grid">
      <div v-for="p in list" :key="p.id" class="card prov-card">
        <div class="card-body">
          <div style="display: flex; align-items: center; gap: 10px">
            <div class="prov-logo">{{ p.providerType.slice(0, 2).toUpperCase() }}</div>
            <div style="min-width: 0">
              <b>{{ p.providerName }}</b>
              <div class="sub mono">{{ p.providerType }} · {{ p.zoneName }}</div>
            </div>
            <div style="flex: 1" />
            <el-tag size="small" :type="credType(p.credentialStatus)">凭证{{ ({ VALID: '有效', EXPIRED: '已过期', INVALID: '无效', UNKNOWN: '未检测' } as Record<string, string>)[p.credentialStatus] || p.credentialStatus }}</el-tag>
            <el-tag size="small" :type="p.status === 'ENABLED' ? 'success' : 'info'">{{ p.status === 'ENABLED' ? '启用' : '停用' }}</el-tag>
          </div>
          <div class="prov-meta">
            <div><span>接入</span><b>{{ p.strategy === 'certbot_plugin' ? `官方插件 ${p.certbotPlugin}` : 'Hook 模式' }}</b></div>
            <div><span>凭证</span><b class="mono">{{ p.credentialMasked }}</b></div>
            <div><span>传播等待</span><b>{{ p.propagationSeconds }} 秒</b></div>
            <div><span>关联域名</span><b>{{ p.domainCount }} 个</b></div>
            <div><span>最近测试</span><b>{{ fmtTime(p.lastCheckTime) }}</b></div>
            <div v-if="p.credentialExpiresAt"><span>凭证有效期</span><b style="color: var(--amber-text)">{{ p.credentialExpiresAt }}</b></div>
          </div>
          <div style="display: flex; gap: 8px; margin-top: 12px">
            <el-button size="small" type="primary" plain @click="test(p)">测试凭证</el-button>
            <el-button size="small" @click="openRotate(p)">轮换</el-button>
            <el-button size="small" @click="openEdit(p)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="remove(p)">删除</el-button>
          </div>
        </div>
      </div>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑 DNS 服务商' : '添加 DNS 服务商'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="名称" required><el-input v-model="dlg.providerName" placeholder="如 CF-主域名" /></el-form-item>
        <el-form-item label="服务商类型" required>
          <el-select v-model="dlg.providerType" style="width: 100%">
            <el-option v-for="t in ['cloudflare', 'aliyun', 'dnspod', 'huaweicloud', 'route53', 'rfc2136']" :key="t" :value="t" :label="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="DNS Zone" required><el-input v-model="dlg.zoneName" placeholder="example.com" class="mono-input" /></el-form-item>
        <el-form-item label="接入策略">
          <el-radio-group v-model="dlg.strategy">
            <el-radio-button value="certbot_plugin">官方插件</el-radio-button>
            <el-radio-button value="manual_hook">Hook 模式</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="dlg.strategy === 'certbot_plugin'" label="插件名"><el-input v-model="dlg.certbotPlugin" class="mono-input" /></el-form-item>
        <el-form-item label="凭证类型">
          <el-radio-group v-model="dlg.authType">
            <el-radio-button value="token">API Token</el-radio-button>
            <el-radio-button value="ak_sk">AK/SK</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="dlg.id ? '新凭证（留空不改）' : '凭证（JSON）'" :required="!dlg.id">
          <el-input v-model="dlg.credentialJson" type="textarea" :rows="3" class="mono-input" placeholder='如 {"apiToken":"v1.0-xxx"}' />
          <div style="font-size: 12px; color: var(--t3)">保存后 AES-GCM 加密（AAD 绑定行），永不回显明文</div>
        </el-form-item>
        <el-form-item label="传播等待（秒）"><el-input-number v-model="dlg.propagationSeconds" :min="10" :max="600" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="dlg.remark" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rotateDlg.visible" :title="`轮换凭证 · ${rotateDlg.name}`" width="480px">
      <el-alert type="warning" :closable="false" show-icon title="轮换后旧凭证立即失效，请确认新凭证已生效" style="margin-bottom: 14px" />
      <el-input v-model="rotateDlg.credentialJson" type="textarea" :rows="3" class="mono-input" placeholder='新凭证 JSON，如 {"apiToken":"v1.0-new"}' />
      <template #footer>
        <el-button @click="rotateDlg.visible = false">取消</el-button>
        <el-button type="warning" @click="rotate">确认轮换</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>

<style scoped>
.prov-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 14px;
  overflow: auto;
  min-height: 0;
  align-content: start;
}
.prov-logo {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--surface-3);
  color: var(--t2);
  display: grid;
  place-items: center;
  font-weight: 700;
  font-size: 13px;
}
.prov-meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 16px;
  margin-top: 12px;
  font-size: 12.5px;
}
.prov-meta div { display: flex; justify-content: space-between; gap: 8px; }
.prov-meta span { color: var(--t3); }
.prov-meta b { font-weight: 550; color: var(--t1); word-break: break-all; text-align: right; }
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); }
.mono-input :deep(input), .mono-input :deep(textarea) { font-family: var(--mono); }
</style>
