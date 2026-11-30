<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { deploymentApi, deployStatusPill, deployStatusText } from '@/api/task'

const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '' })
const drawer = reactive({ visible: false, d: null as any })

const tabItems = [
  { key: 'ALL', label: '全部' },
  { key: 'SUCCESS', label: '成功' },
  { key: 'ROLLED_BACK', label: '已回滚' },
  { key: 'FAILED', label: '失败' },
]

async function load() {
  const data: any = await deploymentApi.list({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
}

async function openLogs(row: any) {
  drawer.d = await deploymentApi.detail(row.id)
  drawer.visible = true
}

const stepMark = (s: any) => (s.status === 'SUCCESS' ? '✓' : s.status === 'FAILED' ? '✗' : '…')

onMounted(load)
</script>

<template>
  <PageShell title="部署日志" desc="记录证书上传、文件校验、权限设置、Nginx 检查、Reload 与回滚等每个步骤的输出（输出已脱敏）">
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索部署编号、版本" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr><th>部署编号</th><th>证书 → 服务器</th><th>步骤</th><th>校验值</th><th>结果</th><th style="width: 110px"></th></tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id">
              <td><b class="mono" style="font-size: 12.5px">{{ row.deployNo }}</b>
                <div class="sub" v-if="row.taskId">任务 #{{ row.taskId }}</div></td>
              <td><span style="font-weight: 600">{{ row.certName }}</span><span style="color: var(--t3)"> → </span><span class="mono">{{ row.serverName }}</span></td>
              <td><span class="num" style="font-weight: 600">{{ row.currentStep || '—' }}</span>
                <span class="tag tag-mono" style="margin-left: 6px">v{{ row.version }}</span></td>
              <td><span class="mono" style="font-size: 12px; color: var(--t2)">{{ row.checksum.slice(0, 10) }}…</span></td>
              <td><span class="pill" :class="deployStatusPill[row.deployStatus]"><span class="dot" />{{ deployStatusText[row.deployStatus] }}</span></td>
              <td class="r"><div class="actions">
                <button class="btn btn-soft btn-xs" @click="openLogs(row)"><el-icon :size="12"><Document /></el-icon> 查看日志</button>
              </div></td>
            </tr>
            <tr v-if="!list.length"><td colspan="6"><div class="tbl-empty">暂无部署日志（在证书列表点「部署」创建）</div></td></tr>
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

    <el-drawer v-model="drawer.visible" :title="drawer.d?.deployNo" size="640px">
      <template v-if="drawer.d">
        <div style="font-weight: 650; margin-bottom: 10px">执行步骤</div>
        <div class="tl">
          <div v-for="s in drawer.d.steps" :key="s.code" class="tl-item" style="border-left: 3px solid var(--border)">
            <div class="tl-title">{{ stepMark(s) }} {{ s.stepNo }}. {{ s.code }}
              <span class="sub mono" style="margin-left: 8px">{{ s.durationMs }}ms</span></div>
            <div v-if="s.output" class="tl-desc mono">{{ s.output.slice(0, 240) }}</div>
          </div>
        </div>
        <div style="font-weight: 650; margin: 16px 0 10px">任务日志</div>
        <div class="console" style="max-height: 320px">
          <div v-for="l in drawer.d.logs" :key="l.seq" class="ln">
            <span class="ln-no">{{ l.seq }}</span>
            <span class="msg">{{ l.message }}</span>
          </div>
        </div>
      </template>
    </el-drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
.tl { display: grid; gap: 10px; }
.tl-item { border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; }
.tl-title { font-weight: 650; font-size: 13px; }
.tl-desc { font-size: 12px; color: var(--t2); margin-top: 5px; white-space: pre-wrap; word-break: break-all; }
</style>
