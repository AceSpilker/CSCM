<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { monitorApi } from '@/api/monitor'

const rows = ref<any[]>([])
const tab = ref('ALL')
const query = reactive({ search: '' })
const tabItems = [{ key: 'ALL', label: '全部' }, { key: 'PASS', label: '正常' }, { key: 'FAIL', label: '失败' }, { key: 'NONE', label: '未检测' }]

async function load() {
  rows.value = (await monitorApi.httpsList()) as unknown as any[]
}

function visible() {
  let r = rows.value
  if (tab.value !== 'ALL' && tab.value !== 'NONE') r = r.filter((x) => x.result === tab.value)
  if (tab.value === 'NONE') r = r.filter((x) => x.result === '—')
  if (query.search) r = r.filter((x) => x.domain.includes(query.search))
  return r
}

async function check() {
  const res: any = await monitorApi.httpsCheck()
  ElMessage.success(`HTTPS 检查任务已创建 ${res.taskNo}（无 Worker 时任务保持排队）`)
}

const resultPill = (r: string) => (r === 'PASS' ? 'pill-green' : r === 'FAIL' ? 'pill-red' : 'pill-gray')
const resultText = (r: string) => (r === 'PASS' ? '正常' : r === 'FAIL' ? '失败' : '未检测')

onMounted(load)
</script>

<template>
  <PageShell title="HTTPS 健康检查" desc="从中央服务器发起 TLS 握手，比对线上证书指纹与中央库是否一致；每 10 分钟自动执行">
    <template #actions>
      <button class="btn" @click="load"><el-icon :size="14"><Refresh /></el-icon> 刷新</button>
      <button class="btn btn-primary" @click="check"><el-icon :size="14"><CaretRight /></el-icon> 立即全量检查</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="tab = $event" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索域名" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ visible().length }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr><th>域名</th><th>服务器</th><th>检查结果</th><th>失败原因</th><th>检查时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in visible()" :key="row.id" :class="{ 'hl-amber': row.result === 'FAIL' }">
              <td><b class="mono">{{ row.domain }}</b></td>
              <td><span class="mono">{{ row.serverHost }}</span></td>
              <td><span class="pill" :class="resultPill(row.result)"><span class="dot" />{{ resultText(row.result) }}</span></td>
              <td><span class="sub" style="white-space: normal">{{ row.error || '—' }}</span></td>
              <td><span class="mono num" style="font-size: 12px">{{ row.checkTime || fmtTime(null) }}</span></td>
            </tr>
            <tr v-if="!visible().length"><td colspan="5"><div class="tbl-empty">暂无已部署证书（申请并部署后自动纳入检查）</div></td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); }
</style>
