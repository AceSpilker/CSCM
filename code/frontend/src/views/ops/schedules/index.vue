<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { opsApi } from '@/api/ops'

const list = ref<any[]>([])
const tab = ref('ALL')
const query = reactive({ search: '' })

const tabItems = [
  { key: 'ALL', label: '全部' },
  { key: 'ENABLED', label: '已启用' },
  { key: 'DISABLED', label: '已停用' },
]

async function load() {
  const data: any = await opsApi.schedules()
  list.value = data.list ?? data
}

function visible() {
  let rows = list.value
  if (tab.value === 'ENABLED') rows = rows.filter((r) => r.enabled)
  if (tab.value === 'DISABLED') rows = rows.filter((r) => !r.enabled)
  if (query.search) rows = rows.filter((r) => (r.name + r.task + r.description).toLowerCase().includes(query.search.toLowerCase()))
  return rows
}

async function toggle(row: any) {
  await opsApi.toggleSchedule(row.id)
  ElMessage.success(row.enabled ? `已停用「${row.name}」` : `已启用「${row.name}」`)
  await load()
}

async function run(row: any) {
  const res: any = await opsApi.runSchedule(row.id)
  ElMessage.success(`已投递 ${row.task}（队列 ${res.queue}，Celery ID ${String(res.celeryId).slice(0, 12)}…）`)
}

onMounted(load)
</script>

<template>
  <PageShell title="定时任务" desc="Celery Beat 调度计划（存储于 MySQL）；连续 3 次失败自动暂停并告警">
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="tab = $event" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索名称、任务、说明" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ visible().length }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 240px">任务</th><th>Cron</th><th>说明</th><th>上次执行</th><th>队列</th><th>状态</th><th style="width: 160px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in visible()" :key="row.id">
              <td>
                <div class="ncell">
                  <span class="ncell-ico" :style="row.enabled ? 'background: var(--violet-weak); color: var(--violet-text)' : 'background: var(--surface-3); color: var(--t3)'">
                    <el-icon :size="15"><Timer /></el-icon>
                  </span>
                  <div>
                    <b>{{ row.name }}</b>
                    <span class="sub mono">{{ row.task }}</span>
                  </div>
                </div>
              </td>
              <td><span class="tag tag-mono">{{ row.cron }}</span></td>
              <td><span class="muted" style="font-size: 12.5px">{{ row.description }}</span></td>
              <td><span class="mono num" style="font-size: 12px">{{ row.lastRunAt || '—' }}</span></td>
              <td><span class="tag">{{ row.queue }}</span></td>
              <td><el-switch :model-value="row.enabled" @change="toggle(row)" /></td>
              <td class="r">
                <div class="actions">
                  <button class="btn btn-soft btn-xs" @click="run(row)"><el-icon :size="12"><CaretRight /></el-icon> 立即执行</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
</style>
