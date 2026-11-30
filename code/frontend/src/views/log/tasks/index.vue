<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { ElMessage } from 'element-plus'
import { logsApi } from '@/api/logs'
import { taskStatusPill, taskStatusText, taskTypeName } from '@/api/task'

const router = useRouter()
const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '', task_type: '' })
const drawer = reactive({ visible: false, taskNo: '', rows: [] as any[] })

const tabItems = [
  { key: 'ALL', label: '全部' },
  { key: 'CERT_ISSUE', label: '证书申请' },
  { key: 'CERT_DEPLOY', label: '部署' },
  { key: 'CERT_RENEW', label: '续期' },
]

async function load() {
  const data: any = await logsApi.tasks({ ...query, task_type: query.task_type || undefined })
  list.value = data.list
  total.value = data.total
}

async function openLogs(row: any) {
  drawer.rows = (await logsApi.taskLogs(row.taskId)) as unknown as any[]
  drawer.taskNo = row.taskNo
  drawer.visible = true
  if (!drawer.rows.length) ElMessage.info('该任务暂无落库日志')
}

onMounted(load)
</script>

<template>
  <PageShell title="任务执行日志" desc="每个任务的步骤输出与结构化日志；敏感信息（私钥、Token）已自动脱敏；保留 90 天">
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.task_type = $event === 'ALL' ? '' : $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索任务编号" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr><th>任务</th><th>类型</th><th>状态</th><th>日志行数</th><th>最后一条</th><th style="width: 110px"></th></tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.taskId">
              <td><b class="mono" style="font-size: 12.5px">{{ row.taskNo }}</b>
                <div class="sub">{{ row.createTime }}</div></td>
              <td><span class="tag tag-mono">{{ taskTypeName[row.taskType] || row.taskType }}</span></td>
              <td><span class="pill" :class="taskStatusPill[row.taskStatus]"><span class="dot" />{{ taskStatusText[row.taskStatus] }}</span></td>
              <td><span class="num" style="font-weight: 600">{{ row.logLines }}</span> 行</td>
              <td>
                <span class="mono sub" style="display: inline-block; max-width: 380px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ row.lastMessage || '—' }}</span>
                <div class="sub mono" v-if="row.lastTime">{{ row.lastTime }}</div>
              </td>
              <td class="r"><div class="actions">
                <button class="btn btn-soft btn-xs" @click="openLogs(row)"><el-icon :size="12"><Document /></el-icon> 查看</button>
              </div></td>
            </tr>
            <tr v-if="!list.length"><td colspan="6"><div class="tbl-empty">暂无任务日志</div></td></tr>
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

    <el-drawer v-model="drawer.visible" :title="`任务日志 · ${drawer.taskNo}`" size="640px">
      <div class="console" style="max-height: calc(100vh - 140px)">
        <div v-for="l in drawer.rows" :key="l.seq" class="ln has-ts">
          <span class="ln-no">{{ l.seq }}</span>
          <span class="ts">{{ l.logTime }}</span>
          <span class="lv" style="font-weight: 700; color: #93c5fd">{{ l.level }}</span>
          <span class="msg">{{ l.message }}</span>
        </div>
        <div v-if="!drawer.rows.length" style="padding: 16px; color: #8d97b8">暂无日志</div>
      </div>
    </el-drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
</style>
