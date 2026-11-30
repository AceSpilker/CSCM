<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { notifyApi } from '@/api/notify'

const list = ref<any[]>([])
const recentLogs = ref<any[]>([])

const TYPE_LABEL: Record<string, string> = {
  EMAIL: '邮件 SMTP', WECOM: '企业微信', DINGTALK: '钉钉', TELEGRAM: 'Telegram', INAPP: '站内通知',
}

async function load() {
  const data: any = await notifyApi.channels()
  list.value = data.list
  recentLogs.value = data.recentLogs || []
}

const dlg = reactive({
  visible: false, id: 0, channelName: '', channelType: 'WECOM', minLevel: 'INFO',
  configJson: '', recipients: '', enabled: true, remark: '',
})

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, channelName: '', channelType: 'WECOM', minLevel: 'INFO',
    configJson: '', recipients: '', enabled: true, remark: '' })
}

function configExample(type: string): string {
  const examples: Record<string, string> = {
    EMAIL: '{"host":"smtp.example.com","port":465,"username":"cscm@example.com","password":"***","from":"CSCM <cscm@example.com>","recipients":["ops@example.com"]}',
    WECOM: '{"webhook":"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"}',
    DINGTALK: '{"webhook":"https://oapi.dingtalk.com/robot/send?access_token=xxx"}',
    TELEGRAM: '{"botToken":"123:ABC","chatId":"-100123"}',
    INAPP: '{}',
  }
  return examples[type] || '{}'
}

function onTypeChange() {
  dlg.configJson = dlg.channelType === 'INAPP' ? '{}' : configExample(dlg.channelType)
}

function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, channelName: row.channelName, channelType: row.channelType,
    minLevel: row.minLevel, configJson: '', recipients: row.recipientsMasked, enabled: row.enabled, remark: row.remark })
}

async function save() {
  if (!dlg.channelName) return ElMessage.warning('名称必填')
  if (!dlg.id && dlg.channelType !== 'INAPP' && !dlg.configJson) return ElMessage.warning('配置必填（JSON）')
  let config: Record<string, unknown> | undefined
  if (dlg.configJson) {
    try {
      config = JSON.parse(dlg.configJson)
    } catch {
      return ElMessage.warning('配置须为合法 JSON')
    }
  }
  const payload = { channelName: dlg.channelName, channelType: dlg.channelType, minLevel: dlg.minLevel,
                    enabled: dlg.enabled, remark: dlg.remark, config,
                    recipients: dlg.recipients || dlg.channelName }
  if (dlg.id) await notifyApi.updateChannel(dlg.id, payload)
  else await notifyApi.createChannel(payload)
  ElMessage.success('已保存（配置 AES-GCM 加密，仅回显脱敏摘要）')
  dlg.visible = false
  await load()
}

async function test(row: any) {
  const data: any = await notifyApi.testChannel(row.id)
  ElMessage.success(`测试发送成功：${data.detail}`)
  await load()
}

async function remove(row: any) {
  await ElMessageBox.confirm(`删除通知渠道「${row.channelName}」？`, '删除渠道', { type: 'warning' })
  await notifyApi.removeChannel(row.id)
  ElMessage.success('已删除（逻辑删除）')
  await load()
}

const levelPill = (l: string) => ({ INFO: 'pill-blue', WARN: 'pill-amber', CRITICAL: 'pill-red' } as Record<string, string>)[l] || 'pill-gray'
const logResultPill = (s: string) => (s === 'SUCCESS' ? 'pill-green' : 'pill-red')

onMounted(load)
</script>

<template>
  <PageShell title="通知配置" desc="告警按「类型 + 对象」去重后路由到启用渠道；凭证 AES-GCM 加密，仅回显脱敏摘要">
    <template #actions>
      <button class="btn btn-primary" @click="openCreate"><el-icon :size="14"><Plus /></el-icon> 新增通知渠道</button>
    </template>
    <div class="pg-body" style="grid-template-rows: minmax(0, 1fr) auto">
      <div class="prov-grid">
        <div v-for="c in list" :key="c.id" class="card">
          <div class="card-body">
            <div style="display: flex; align-items: center; gap: 10px">
              <div class="prov-logo">{{ c.channelType.slice(0, 2) }}</div>
              <div style="min-width: 0">
                <b>{{ c.channelName }}</b>
                <div class="sub mono">{{ TYPE_LABEL[c.channelType] || c.channelType }}</div>
              </div>
              <div style="flex: 1" />
              <span class="pill" :class="levelPill(c.minLevel)"><span class="dot" />≥ {{ c.minLevel }}</span>
              <span class="pill" :class="c.enabled ? 'pill-green' : 'pill-gray'"><span class="dot" />{{ c.enabled ? '启用' : '停用' }}</span>
            </div>
            <div class="prov-meta">
              <div><span>接收人</span><b>{{ c.recipientsMasked }}</b></div>
              <div><span>最近发送</span><b>{{ fmtTime(c.lastSentAt) }}</b></div>
              <div><span>结果</span><b :style="{ color: c.lastResult === 'FAILED' ? 'var(--red-text)' : 'var(--t1)' }">{{ c.lastResult || '—' }}</b></div>
              <div v-if="c.remark"><span>备注</span><b>{{ c.remark }}</b></div>
            </div>
            <div style="display: flex; gap: 8px; margin-top: 12px">
              <el-button size="small" type="primary" plain @click="test(c)">测试发送</el-button>
              <el-button size="small" @click="openEdit(c)">编辑</el-button>
              <el-button size="small" type="danger" plain @click="remove(c)">删除</el-button>
            </div>
          </div>
        </div>
        <div v-if="!list.length" class="card">
          <div class="card-body" style="display: grid; place-items: center; color: var(--t3)">
            暂无通知渠道，点击右上角「新增通知渠道」
          </div>
        </div>
      </div>
      <CardShell title="最近发送记录" icon="Tickets" flush>
        <div class="list-scroll" style="max-height: 220px">
          <table class="tbl">
            <thead><tr><th>时间</th><th>主题</th><th>结果</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="l in recentLogs" :key="l.id">
                <td><span class="mono num" style="font-size: 12px">{{ l.sentAt }}</span></td>
                <td>{{ l.subject }}</td>
                <td><span class="pill" :class="logResultPill(l.status)"><span class="dot" />{{ l.status }}</span></td>
                <td><span class="sub" style="white-space: normal">{{ l.error || '—' }}</span></td>
              </tr>
              <tr v-if="!recentLogs.length"><td colspan="4"><div class="tbl-empty">暂无发送记录</div></td></tr>
            </tbody>
          </table>
        </div>
      </CardShell>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑通知渠道' : '新增通知渠道'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="渠道名称" required><el-input v-model="dlg.channelName" placeholder="如 运维企业微信" /></el-form-item>
        <el-form-item label="渠道类型" required>
          <el-select v-model="dlg.channelType" style="width: 100%" @change="onTypeChange">
            <el-option v-for="(label, t) in TYPE_LABEL" :key="t" :value="t" :label="label" />
          </el-select>
        </el-form-item>
        <el-form-item label="最低通知级别">
          <el-radio-group v-model="dlg.minLevel">
            <el-radio-button value="INFO">INFO</el-radio-button>
            <el-radio-button value="WARN">WARN</el-radio-button>
            <el-radio-button value="CRITICAL">CRITICAL</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="dlg.channelType !== 'INAPP'" :label="dlg.id ? '新配置（留空不改）' : '配置（JSON）'" :required="!dlg.id">
          <el-input v-model="dlg.configJson" type="textarea" :rows="3" class="mono-input" :placeholder="configExample(dlg.channelType)" />
        </el-form-item>
        <el-form-item label="接收人摘要"><el-input v-model="dlg.recipients" placeholder="展示用摘要，如 运维群 / ops@example.com" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="dlg.enabled" /></el-form-item>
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
.prov-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 14px;
  overflow: auto;
  min-height: 0;
  align-content: start;
}
.prov-logo {
  width: 38px; height: 38px; border-radius: 10px; background: var(--p-weak);
  color: var(--p-strong); display: grid; place-items: center; font-weight: 700; font-size: 13px;
}
.prov-meta { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 16px; margin-top: 12px; font-size: 12.5px; }
.prov-meta div { display: flex; justify-content: space-between; gap: 8px; }
.prov-meta span { color: var(--t3); }
.prov-meta b { font-weight: 550; word-break: break-all; text-align: right; }
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); }
.mono-input :deep(input), .mono-input :deep(textarea) { font-family: var(--mono); }
</style>
