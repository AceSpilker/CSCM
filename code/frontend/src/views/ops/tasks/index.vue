<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { taskApi, taskStatusPill, taskStatusText, taskTypeName } from '@/api/task'

const router = useRouter()
const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '' })

const TABS = [['ALL', '全部'], ['RUNNING', '执行中'], ['SUCCESS', '成功'], ['FAILED', '失败'], ['CANCELLED', '取消 / 跳过']] as const
const tabItems = computed(() => TABS.map(([k, label]) => ({ key: k, label })))

async function load() {
  const params: any = { ...query }
  if (tab.value !== 'ALL') params.task_status = tab.value === 'RUNNING' ? undefined : tab.value
  if (tab.value === 'RUNNING') params.task_status = undefined, params.tab_running = true
  // RUNNING 需要匹配多状态（PENDING/QUEUED/RUNNING/RETRYING）：直接用 status in 参数展开
  if (tab.value === 'RUNNING') delete params.tab_running
  const data: any = await taskApi.list(tab.value === 'RUNNING'
    ? { ...query, task_status__in: 'PENDING,QUEUED,RUNNING,RETRYING' } : params)
  list.value = data.list
  total.value = data.total
}

async function retry(row: any) {
  const res: any = await taskApi.retry(row.id)
  ElMessage.success(`重试任务已提交 ${res.taskNo}`)
  await load()
}

async function cancel(row: any) {
  await ElMessageBox.confirm(`取消任务「${row.taskNo}」？进行中的远端动作会尽力终止。`, '取消任务', { type: 'warning' })
  await taskApi.cancel(row.id)
  ElMessage.success('任务已取消')
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="任务管理" desc="证书申请、续期、部署与检测均为异步任务；同任务编号可追溯完整执行步骤与日志">
    <template #actions>
      <button class="btn" @click="load"><el-icon :size="14"><Refresh /></el-icon> 刷新</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索任务编号、名称" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 170px">任务编号</th><th>类型</th><th>任务名称</th><th>状态</th>
              <th>开始 / 结束</th><th>重试</th><th style="width: 160px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id" class="clickable" @click="router.push(`/ops/tasks/${row.id}`)">
              <td>
                <b class="mono" style="font-size: 12.5px">{{ row.taskNo }}</b>
                <div class="sub">{{ row.triggerType === 'manual' ? '手动 · ' : '定时 · ' }}{{ row.triggeredByName || '系统' }}</div>
              </td>
              <td><span class="tag tag-mono">{{ taskTypeName[row.taskType] || row.taskType }}</span></td>
              <td>{{ row.taskName }}</td>
              <td>
                <span class="pill" :class="taskStatusPill[row.taskStatus]"><span class="dot" />{{ taskStatusText[row.taskStatus] }}</span>
                <div class="bar" style="width: 70px; margin-top: 5px" v-if="row.taskStatus === 'RUNNING'">
                  <i :style="{ width: row.progress + '%', background: 'var(--p)' }" />
                </div>
              </td>
              <td>
                <span class="mono num" style="font-size: 12px">{{ row.startTime || '—' }}</span>
                <div class="sub mono" v-if="row.endTime">{{ row.endTime }} · {{ Math.round((row.durationMs || 0) / 1000) }}s</div>
              </td>
              <td><span class="num" style="font-weight: 600">{{ row.retryCount }}</span> <span class="sub">/ {{ row.maxRetry }}</span></td>
              <td class="r">
                <div class="actions" @click.stop>
                  <button class="btn btn-soft btn-xs" @click="router.push(`/ops/tasks/${row.id}`)">详情</button>
                  <button v-if="row.taskStatus === 'FAILED' && row.retryCount < row.maxRetry" class="btn btn-ghost btn-xs" @click="retry(row)">
                    <el-icon :size="12"><RefreshRight /></el-icon> 重试
                  </button>
                  <button v-if="!['SUCCESS', 'FAILED', 'SKIPPED', 'CANCELLED'].includes(row.taskStatus)" class="btn btn-ghost btn-xs" @click="cancel(row)">
                    <el-icon :size="12"><CircleClose /></el-icon> 取消
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="!list.length">
              <td colspan="7"><div class="tbl-empty"><el-icon :size="36" style="color: var(--t4)"><List /></el-icon><div>暂无任务</div></div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <span>共 {{ total }} 条 · 每页 {{ query.page_size }} 条</span>
        <span class="spacer" />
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
