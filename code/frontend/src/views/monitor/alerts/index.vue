<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { monitorApi } from '@/api/monitor'

const list = ref<any[]>([])
const total = ref(0)
const tab = ref('OPEN')
const query = reactive({ page: 1, page_size: 20, search: '' })

const tabItems = computed(() => [
  { key: 'OPEN', label: '未处理' },
  { key: 'ACK', label: '已确认' },
  { key: 'RESOLVED', label: '已恢复' },
  { key: 'ALL', label: '全部' },
])

const levelPill = (l: string) => (l === 'CRITICAL' ? 'pill-red' : l === 'WARN' ? 'pill-amber' : 'pill-blue')
const statusPill = (s: string) => ({ OPEN: 'pill-red', ACKNOWLEDGED: 'pill-amber', RESOLVED: 'pill-green' } as Record<string, string>)[s] || 'pill-gray'
const statusText = (s: string) => ({ OPEN: '未处理', ACKNOWLEDGED: '已确认', RESOLVED: '已恢复' } as Record<string, string>)[s] || s

async function load() {
  const data: any = await monitorApi.alerts({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
}

async function ack(row: any, action = 'ack') {
  if (action === 'resolve') {
    await ElMessageBox.confirm(`确认关闭告警「${row.title}」？恢复后发送恢复通知。`, '关闭告警', { type: 'warning' })
  }
  await monitorApi.alertAck(row.id, action)
  ElMessage.success(action === 'resolve' ? '告警已关闭' : '已确认')
  await load()
}

async function silence(row: any) {
  await monitorApi.alertSilence(row.id, 240)
  ElMessage.success('已静默 240 分钟（静默期内不重复通知）')
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="告警记录" desc="告警按「类型 + 对象」自动去重，重复出现只累加次数；状态恢复后自动关闭并发送恢复通知">
    <template #actions>
      <button class="btn" @click="load"><el-icon :size="14"><Refresh /></el-icon> 刷新</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索告警内容、对象" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 80px">级别</th><th>告警内容</th><th>对象</th><th>重复</th>
              <th>首次 / 最近</th><th>状态</th><th style="width: 190px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id" :class="{ 'hl-red': row.level === 'CRITICAL' && row.status === 'OPEN' }">
              <td><span class="pill" :class="levelPill(row.level)"><span class="dot" />{{ row.level }}</span></td>
              <td>
                <b>{{ row.title }}</b>
                <div class="sub mono">{{ row.alertNo }} · {{ row.type }}<template v-if="row.content"> · {{ row.content }}</template></div>
              </td>
              <td><span class="mono" style="font-size: 12.5px">{{ row.objectType }} #{{ row.objectId }}</span></td>
              <td><span v-if="row.repeat > 1" class="tag tag-amber">{{ row.repeat }} 次</span><span v-else class="sub">1 次</span></td>
              <td>
                <span class="mono num" style="font-size: 12px">{{ row.firstSeen }}</span>
                <div class="sub mono" v-if="row.lastSeen !== row.firstSeen">最近 {{ row.lastSeen }}</div>
              </td>
              <td><span class="pill" :class="statusPill(row.status)"><span class="dot" />{{ statusText(row.status) }}</span></td>
              <td class="r">
                <div class="actions">
                  <button v-if="row.status === 'OPEN'" class="btn btn-soft btn-xs" @click="ack(row)">确认</button>
                  <button v-if="row.status !== 'RESOLVED'" class="btn btn-ghost btn-xs" style="color: var(--green-text)" @click="ack(row, 'resolve')">恢复</button>
                  <button v-if="row.status !== 'RESOLVED'" class="btn btn-ghost btn-xs" @click="silence(row)">静默</button>
                </div>
              </td>
            </tr>
            <tr v-if="!list.length"><td colspan="7"><div class="tbl-empty">暂无告警 ✓</div></td></tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <span>共 {{ total }} 条 · 每页 {{ query.page_size }} 条</span><span class="spacer" />
        <button class="pg" :disabled="query.page <= 1" @click="((query.page--), load())"><el-icon :size="13"><ArrowLeft /></el-icon></button>
        <button class="pg active">{{ query.page }}</button>
        <button class="pg" :disabled="query.page * query.page_size >= total" @click="((query.page++), load())"><el-icon :size="13"><ArrowRight /></el-icon></button>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
</style>
