<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { toast, confirm, taskToast } from '@/components/ui/feedback'
import { opsApi } from '@/api/ops'
import { certApi } from '@/api/cert'

const groups = ref<any[]>([])
const schedule = ref<any>(null)
const edits = reactive<Record<number, string>>({})
const saving = ref(false)
const certs = ref<any[]>([])

const BOOL_KEYS = ['cert.renew.enabled', 'cert.deploy.auto_rollback']
const isBool = (k: string) => BOOL_KEYS.includes(k)
const field = (key: string) => groups.value.flatMap((g) => g.fields).find((f) => f.key === key)
const val = (key: string) => field(key) ? edits[field(key).configId] : ''
const setVal = (key: string, v: string) => { const f = field(key); if (f) edits[f.configId] = v }

async function load() {
  const data: any = await opsApi.renewal()
  groups.value = data.groups
  schedule.value = data.schedule
  for (const g of data.groups) for (const f of g.fields) edits[f.configId] = f.value
  const c: any = await certApi.list({ page_size: 200 })
  certs.value = (c.list || []).filter((x: any) => x.status !== 'PENDING' && x.status !== 'ARCHIVED')
}

const renewOn = computed(() => certs.value.filter((c) => c.autoRenew).length)
const expiring = computed(() => certs.value.filter((c) => ['REMIND', 'WARN', 'CRITICAL'].includes(c.expiryLevel)).length)
const expired = computed(() => certs.value.filter((c) => c.expiryLevel === 'EXPIRED').length)
/** 预计续期窗口：到期前 30 天 */
const windowOf = (notAfter: string) => { const d = new Date(notAfter + 'T00:00:00'); d.setDate(d.getDate() - 30); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} 起` }

async function save() {
  const ok = await confirm({ title: '确认保存配置', text: '即将保存「自动续期配置」的修改，变更将记录到操作日志。', icon: 'settings', okText: '确认保存' })
  if (!ok) return
  saving.value = true
  try {
    const updates = Object.entries(edits).map(([configId, value]) => ({ configId: Number(configId), value }))
    await opsApi.saveRenewal(updates)
    toast.success('配置已保存', '自动续期配置 已更新')
    await load()
  } finally {
    saving.value = false
  }
}
async function runNow() {
  const r: any = await opsApi.runScheduleByTask('cscm.tasks.certbot.renew_all')
  taskToast('续期检查', r.taskNo, r.taskId ?? r.task_id ?? r.id)
}
async function toggleCert(c: any, k: 'autoRenew' | 'autoDeploy') {
  await certApi.update(c.id, { [k]: !c[k] })
  toast.success('设置已保存', c.certificateName)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="自动续期配置" desc="续期由 Certbot 判断（剩余有效期不足 1/3 时续期）；到期预警与自动续期是两个独立机制" layout="lay-2">
    <template #actions>
      <button class="btn" type="button" @click="runNow"><CIcon name="play" />立即执行续期检查</button>
      <button v-if="$can('monitor:task:manage')" class="btn btn-primary" type="button" :disabled="saving" @click="save"><CIcon name="check" />{{ saving ? '保存中…' : '保存配置' }}</button>
    </template>

    <div class="col">
      <CardShell title="续期策略" icon="refresh">
        <div style="display: grid; gap: 10px">
          <div class="switch-row"><div><b>全局自动续期</b><span>关闭后仅可手动续期，所有证书停止自动续期</span></div><button class="switch" :class="{ on: val('cert.renew.enabled') === 'true' }" type="button" @click="setVal('cert.renew.enabled', val('cert.renew.enabled') === 'true' ? 'false' : 'true')" /></div>
          <div class="field"><label>续期检查计划（Cron）</label>
            <div class="input-group"><input class="finput mono" :value="schedule?.cron || '—'" readonly /><span class="suffix">Asia/Shanghai</span></div>
            <div class="hint">由定时任务页维护；Certbot 官方建议每日运行两次，可更早发现网络或验证异常</div></div>
          <div class="field"><label>续期窗口</label><input class="finput" value="由 Certbot 判断（约剩余 30 天）" readonly />
            <div class="hint">不人为固定间隔重新申请，避免触发 Let's Encrypt 速率限制</div></div>
        </div>
      </CardShell>
      <CardShell title="失败重试" icon="alert-triangle">
        <div class="form-grid">
          <div class="field"><label>最大自动重试</label><div class="input-group"><input v-model="edits[field('cert.renew.max_retry')?.configId]" class="finput" type="number" min="0" max="10" /><span class="suffix">次</span></div></div>
          <div class="field"><label>连续失败告警阈值</label><div class="input-group"><input v-model="edits[field('cert.renew.fail_alert_threshold')?.configId]" class="finput" type="number" min="1" max="20" /><span class="suffix">次</span></div></div>
          <div class="field"><label>退避策略</label>
            <select class="fselect" :value="edits[field('cert.renew.backoff_minutes')?.configId]" @change="setVal('cert.renew.backoff_minutes', ($event.target as HTMLSelectElement).value)">
              <option value="5,15,60">递增等待 5 分钟 → 15 分钟 → 60 分钟</option>
              <option value="15,15,15">固定间隔 15 分钟</option>
              <option value="10,30,90">递增等待 10 分钟 → 30 分钟 → 90 分钟</option>
            </select></div>
          <div class="field"><label>检查失败自动回滚</label>
            <select class="fselect" :value="edits[field('cert.deploy.auto_rollback')?.configId]" @change="setVal('cert.deploy.auto_rollback', ($event.target as HTMLSelectElement).value)">
              <option value="true">检查失败自动回滚（推荐）</option>
              <option value="false">不回滚，保留现场人工处理</option>
            </select></div>
        </div>
        <div class="notice warn mt"><CIcon name="alert-triangle" /><div><b>续期失败不影响其他证书</b><div>续期失败时保留原有有效证书，仅对该证书停止重试并告警；其他证书的正常续期不受影响。</div></div></div>
      </CardShell>
      <CardShell title="Deploy Hook" icon="zap">
        <div style="display: grid; gap: 10px">
          <div class="switch-row"><div><b>续期成功后自动部署</b><span>Hook 读取 $RENEWED_LINEAGE 并创建部署任务</span></div><button class="switch on" type="button" /></div>
          <div class="field"><label>Hook 脚本路径</label><input v-model="edits[field('cert.deploy.hook_path')?.configId]" class="finput mono" /></div>
          <div class="form-grid">
            <div class="field"><label>并发部署任务上限</label><div class="input-group"><input v-model="edits[field('cert.deploy.max_concurrent')?.configId]" class="finput" type="number" min="1" max="20" /><span class="suffix">个</span></div></div>
            <div class="field"><label>单服务器并发上限</label><div class="input-group"><input v-model="edits[field('cert.deploy.per_server')?.configId]" class="finput" type="number" min="1" max="5" /><span class="suffix">个</span></div></div>
          </div>
        </div>
      </CardShell>
    </div>

    <CardShell title="证书续期计划" icon="calendar" sub="全局开关优先于单个证书开关" flush>
      <div class="chips" style="margin: 12px 18px 0">
        <span class="tag tag-green">开启自动续期 {{ renewOn }}</span>
        <span class="tag tag-amber">即将进入续期窗口 {{ expiring }}</span>
        <span class="tag tag-rose">已过期 {{ expired }}</span>
      </div>
      <table class="tbl">
        <thead><tr><th>证书</th><th>预计续期窗口</th><th>自动续期</th><th>自动部署</th></tr></thead>
        <tbody>
          <tr v-for="c in certs" :key="c.id">
            <td><div class="nw"><b style="font-weight: 600">{{ c.certificateName }}</b><div class="sub mono">到期 {{ c.notAfter || '—' }}</div></div></td>
            <td><span class="mono" style="font-size: 12px; color: var(--t2)">{{ c.notAfter ? windowOf(c.notAfter) : '—' }}</span></td>
            <td><button class="switch sm" :class="{ on: c.autoRenew }" type="button" @click="toggleCert(c, 'autoRenew')" /></td>
            <td><button class="switch sm" :class="{ on: c.autoDeploy }" type="button" @click="toggleCert(c, 'autoDeploy')" /></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!certs.length" class="tbl-empty"><CIcon name="inbox" /><div>暂无证书</div></div>
    </CardShell>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
