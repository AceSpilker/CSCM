<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { ElMessage } from 'element-plus'
import { monitorApi } from '@/api/monitor'

const router = useRouter()
const buckets = ref<any[]>([])
const attention = ref<any[]>([])
const rules = ref<any[]>([])

const bucketStyle = (b: any) =>
  b.key === 'normal' ? { borderLeft: '3px solid var(--green)' } :
  b.key === 'remind' ? { borderLeft: '3px solid var(--amber)' } :
  b.key === 'warn' ? { borderLeft: '3px solid var(--orange)' } :
  b.key === 'critical' ? { borderLeft: '3px solid var(--red)' } :
  { borderLeft: '3px solid var(--rose)' }
const levelPill = (l: string) => ({ NORMAL: 'pill-green', REMIND: 'pill-amber', WARN: 'pill-orange', CRITICAL: 'pill-red', EXPIRED: 'pill-red' } as Record<string, string>)[l] || 'pill-gray'

async function load() {
  const data: any = await monitorApi.expiry()
  buckets.value = data.buckets
  attention.value = data.attention
  rules.value = data.rules
}

async function scan() {
  const data: any = await monitorApi.scanExpiry()
  ElMessage.success(`扫描完成：${data.scanned} 张证书，产生 ${data.alerts} 条告警，恢复 ${data.resolved} 条`)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="证书到期监控" desc="每日 02:00 扫描全部证书；告警自动去重，恢复后发送恢复通知">
    <template #actions>
      <button class="btn" @click="scan"><el-icon :size="14"><RefreshRight /></el-icon> 立即扫描</button>
      <button class="btn btn-primary" @click="router.push('/monitor/alerts')"><el-icon :size="14"><Bell /></el-icon> 告警记录</button>
    </template>
    <div class="fill-grid lay-3flex">
      <div class="grid row-cards-5">
        <div v-for="b in buckets" :key="b.key" class="stat" :style="bucketStyle(b)">
          <span class="stat-label">{{ b.label.split("（")[0] }}</span>
          <div class="stat-val">{{ b.count }}</div>
          <div class="stat-foot">{{ b.sub }}</div>
        </div>
      </div>
      <div class="grid g-16">
        <CardShell title="到期分布" icon="DataLine">
          <div class="rules-mono" style="display: grid; gap: 6px">
            <div v-for="r in rules" :key="r[0]" style="display: grid; grid-template-columns: auto auto 1fr; gap: 14px; font-size: 13px">
              <b class="mono">{{ r[0] }}</b><span>{{ r[1] }}</span><span style="color: var(--t3); text-align: right">通知级别 {{ r[2] }}</span>
            </div>
          </div>
        </CardShell>
        <CardShell title="告警级别规则" icon="Bell">
          <div style="font-size: 13px; color: var(--t2); line-height: 1.9">
            预警阈值 <b class="mono">30,15,7,1</b> 天（系统配置可调）；告警按「类型 + 对象」去重，重复出现累加次数；恢复后自动关闭并发送恢复通知。
          </div>
        </CardShell>
      </div>
      <CardShell title="需关注的证书" icon="AlarmClock" sub="按剩余有效期升序" flush>
        <div class="list-scroll">
          <table class="tbl">
            <thead><tr><th>证书</th><th>域名</th><th>到期时间</th><th>级别</th><th>自动续期</th><th style="width: 120px"></th></tr></thead>
            <tbody>
              <tr v-for="row in attention" :key="row.id">
                <td><b>{{ row.certificateName }}</b></td>
                <td><span class="mono">{{ row.primaryDomain }}</span></td>
                <td><span class="mono num">{{ row.notAfter }}</span>
                  <span v-if="row.days != null" class="pill" :class="levelPill(row.level)" style="margin-left: 6px">{{ row.days < 0 ? `已过期 ${-row.days} 天` : `剩 ${row.days} 天` }}</span></td>
                <td><span class="pill" :class="levelPill(row.level)"><span class="dot" />{{ row.levelText }}</span></td>
                <td><span class="pill" :class="row.autoRenew ? 'pill-green' : 'pill-gray'">{{ row.autoRenew ? '开启' : '关闭' }}</span></td>
                <td class="r"><div class="actions">
                  <button class="btn btn-ghost btn-xs" @click="router.push(`/cert/certificates/${row.id}`)">详情</button>
                </div></td>
              </tr>
              <tr v-if="!attention.length"><td colspan="6"><div class="tbl-empty">暂无到期风险证书 ✓</div></td></tr>
            </tbody>
          </table>
        </div>
      </CardShell>
    </div>
  </PageShell>
</template>

<style scoped>
.fill-grid { display: grid; min-height: 0; }
.stat { cursor: default; }
.stat-val { font-size: 26px; font-weight: 750; }
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
