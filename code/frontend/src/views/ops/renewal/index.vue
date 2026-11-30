<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { opsApi } from '@/api/ops'

const groups = ref<any[]>([])
const schedule = ref<any>(null)
const edits = reactive<Record<number, string>>({})
const saving = ref(false)

const BOOL_KEYS = ['cert.renew.enabled', 'cert.deploy.auto_rollback']
const isBool = (k: string) => BOOL_KEYS.includes(k)

async function load() {
  const data: any = await opsApi.renewal()
  groups.value = data.groups
  schedule.value = data.schedule
  for (const g of data.groups) for (const f of g.fields) edits[f.configId] = f.value
}

function setBool(f: any, v: any) {
  edits[f.configId] = v ? 'true' : 'false'
}

async function save() {
  await ElMessageBox.confirm(
    '保存续期配置？ACME / Host Key / 审计相关的修改需要二次确认并记录操作日志。', '保存配置', { type: 'warning' })
  saving.value = true
  try {
    const updates = Object.entries(edits).map(([configId, value]) => ({ configId: Number(configId), value }))
    await opsApi.saveRenewal(updates)
    ElMessage.success('配置已保存（记录到操作日志）')
    await load()
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <PageShell title="自动续期配置" desc="续期由 Certbot 判断（剩余有效期不足 1/3 时续期）；到期预警与自动续期是两个独立机制">
    <template #actions>
      <button class="btn btn-primary" :disabled="saving" @click="save">
        <el-icon :size="14"><Check /></el-icon> 保存配置
      </button>
    </template>
    <div class="pg-body lay-2">
      <div style="display: grid; gap: 14px; grid-auto-rows: min-content; overflow: auto; min-height: 0">
        <CardShell v-for="g in groups" :key="g.group" :title="g.title" :icon="g.group === 'renew' ? 'RefreshRight' : g.group === 'retry' ? 'Warning' : 'Promotion'">
          <div style="display: grid; gap: 12px">
            <div v-for="f in g.fields" :key="f.key">
              <div class="field-label">{{ f.label }}</div>
              <el-switch v-if="isBool(f.key)" :model-value="edits[f.configId] === 'true'" @update:model-value="setBool(f, $event)" />
              <el-input v-else v-model="edits[f.configId]" :class="{ 'mono-input': /hook|minutes|path/.test(f.key) }" />
            </div>
          </div>
        </CardShell>
      </div>
      <div style="display: grid; gap: 14px; grid-auto-rows: min-content; min-height: 0; overflow: auto">
        <CardShell title="续期检查计划" icon="Timer" sub="由 Celery Beat 管理，修改请到定时任务页">
          <div class="cron-box mono" v-if="schedule">{{ schedule.cron }}</div>
          <div style="font-size: 12.5px; color: var(--t2); margin-top: 10px; line-height: 1.7">
            Certbot 官方建议每日运行两次（<span class="mono">17 3,15 * * *</span> = 每天 03:17 / 15:17），分钟数随机避免整点拥堵；提前运行可更早发现网络或验证异常。
          </div>
          <div style="display: flex; gap: 8px; margin-top: 14px">
            <button class="btn" @click="$router.push('/ops/schedules')"><el-icon :size="14"><Timer /></el-icon> 打开定时任务</button>
          </div>
        </CardShell>
        <CardShell title="续期窗口说明" icon="InfoFilled">
          <div style="font-size: 13px; color: var(--t2); line-height: 1.9">
            <div>· 续期窗口由 Certbot 判断（约剩余 30 天 / 有效期 1/3），平台<b>不人为固定间隔重新申请</b>，避免触发 Let's Encrypt 速率限制。</div>
            <div>· 手动续期未到窗口时任务记为 <b class="mono">SKIPPED</b>；强制续期需二次确认并记录审计。</div>
            <div>· 续期失败保留原有有效证书，仅对该证书停止重试并告警，其他证书不受影响。</div>
            <div>· 续期成功后按证书的「自动部署」开关自动创建部署任务（Deploy Hook 平台侧实现）。</div>
          </div>
        </CardShell>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.field-label { font-size: 12.5px; color: var(--t3); margin-bottom: 6px; }
.cron-box {
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px;
  padding: 10px 14px; font-size: 14px; color: var(--p-strong); font-weight: 650; display: inline-block;
}
.mono, :deep(.mono) { font-family: var(--mono); }
.mono-input :deep(input) { font-family: var(--mono); }
</style>
