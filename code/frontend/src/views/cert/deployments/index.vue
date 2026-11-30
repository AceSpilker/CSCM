<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { deploymentApi, deployStatusPill, deployStatusText, taskTypeName } from '@/api/task'

const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '' })

const TABS = [['ALL', '全部'], ['SUCCESS', '成功'], ['ROLLED_BACK', '已回滚'], ['FAILED', '失败']] as const
const tabItems = computed(() => TABS.map(([k, label]) => ({ key: k, label })))

async function load() {
  const data: any = await deploymentApi.list({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
}

const drawer = reactive({ visible: false, d: null as any })

async function openDetail(row: any) {
  drawer.d = await deploymentApi.detail(row.id)
  drawer.visible = true
}

const stepIcon = (s: any) =>
  s.status === 'SUCCESS' ? '✓' : s.status === 'FAILED' ? '✗' : s.status === 'RUNNING' ? '…' : '·'
const stepClass = (s: any) =>
  s.status === 'SUCCESS' ? 'st-ok' : s.status === 'FAILED' ? 'st-fail' : s.status === 'RUNNING' ? 'st-run' : 'st-pending'

async function rollback(row: any) {
  await ElMessageBox.confirm(
    `回滚部署「${row.deployNo}」到上一版本 ${row.prevVersion}？回滚会切换 current 并 reload，nginx -t 必须通过。`,
    '回滚确认', { type: 'warning' })
  const res: any = await deploymentApi.rollback(row.id)
  ElMessage.success(`回滚任务已创建 ${res.taskNo}`)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="部署记录" desc="每次部署生成独立的版本目录并原子切换 current；检查失败自动回滚，历史版本可用于回滚">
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
            <tr>
              <th style="width: 150px">部署编号</th><th>证书 → 服务器</th><th>版本</th>
              <th>校验值</th><th>状态</th><th>Nginx / 健康</th><th>部署时间</th><th style="width: 150px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id" :class="{ 'hl-red': row.deployStatus === 'FAILED' }">
              <td><b class="mono" style="font-size: 12.5px">{{ row.deployNo }}</b>
                <div class="sub" v-if="row.taskId">任务 #{{ row.taskId }}</div></td>
              <td>
                <span style="font-weight: 600">{{ row.certName }}</span>
                <span style="color: var(--t3)"> → </span>
                <span class="mono">{{ row.serverName }}</span>
                <div class="sub mono">{{ row.primaryDomain }}</div>
              </td>
              <td><span class="mono">{{ row.version }}</span>
                <div class="sub mono" v-if="row.prevVersion">← {{ row.prevVersion }}</div></td>
              <td><span class="mono" style="font-size: 12px; color: var(--t2)">{{ row.checksum.slice(0, 10) }}…</span></td>
              <td><span class="pill" :class="deployStatusPill[row.deployStatus]"><span class="dot" />{{ deployStatusText[row.deployStatus] }}</span></td>
              <td>
                <span class="tag" :class="row.nginxCheck === 'PASS' ? 'tag-green' : row.nginxCheck === 'FAIL' ? 'tag-rose' : ''">{{ row.nginxCheck }}</span>
                <span class="tag" :class="row.healthCheck === 'PASS' ? 'tag-green' : row.healthCheck === 'FAIL' ? 'tag-rose' : ''" style="margin-left: 4px">{{ row.healthCheck }}</span>
              </td>
              <td>
                <span class="mono num" style="font-size: 12px">{{ row.deployTime || fmtTime(row.createTime) }}</span>
                <div class="sub" v-if="row.rollbackTime">回滚于 {{ row.rollbackTime }}</div>
              </td>
              <td class="r">
                <div class="actions">
                  <button class="btn btn-soft btn-xs" @click="openDetail(row)"><el-icon :size="12"><Document /></el-icon> 日志</button>
                  <button v-if="row.deployStatus === 'SUCCESS' && row.prevVersion" class="btn btn-ghost btn-xs"
                          style="color: var(--amber-text)" @click="rollback(row)"><el-icon :size="12"><RefreshLeft /></el-icon> 回滚</button>
                </div>
              </td>
            </tr>
            <tr v-if="!list.length">
              <td colspan="8"><div class="tbl-empty"><el-icon :size="36" style="color: var(--t4)"><Promotion /></el-icon><div>暂无部署记录（在证书列表点「部署」创建）</div></div></td>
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

    <el-drawer v-model="drawer.visible" :title="drawer.d?.deployNo" size="640px">
      <template v-if="drawer.d">
        <div style="display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap">
          <span class="pill" :class="deployStatusPill[drawer.d.deployStatus]"><span class="dot" />{{ deployStatusText[drawer.d.deployStatus] }}</span>
          <span class="tag tag-mono">{{ drawer.d.primaryDomain }}</span>
          <span class="tag">{{ drawer.d.serverName }}</span>
          <span class="tag tag-mono">v{{ drawer.d.version }}</span>
        </div>
        <div v-if="drawer.d.error" class="notice-tip err" style="margin-bottom: 14px">
          <span class="dot dot-red" style="margin-top: 5px" /><div>{{ drawer.d.error }}</div>
        </div>
        <div style="font-weight: 650; margin-bottom: 10px">执行步骤</div>
        <div class="tl">
          <div v-for="s in drawer.d.steps" :key="s.code" class="tl-item" :class="stepClass(s)">
            <div class="tl-time">{{ s.startedAt || '' }}<template v-if="s.durationMs != null"> · {{ s.durationMs }}ms</template></div>
            <div class="tl-title">{{ stepIcon(s) }} {{ s.stepNo }}. {{ s.code }}</div>
            <div v-if="s.output" class="tl-desc mono">{{ s.output.slice(0, 300) }}</div>
          </div>
        </div>
        <div style="font-weight: 650; margin: 16px 0 10px">任务日志</div>
        <div class="console" style="max-height: 320px">
          <div v-for="l in drawer.d.logs" :key="l.seq" class="ln">
            <span class="ln-no">{{ l.seq }}</span>
            <span class="msg">{{ l.message }}</span>
          </div>
          <div v-if="!drawer.d.logs?.length" style="padding: 14px; color: #8d97b8">暂无日志</div>
        </div>
      </template>
    </el-drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
.tl { display: grid; gap: 10px; }
.tl-item {
  border: 1px solid var(--border); border-left-width: 3px; border-radius: 10px;
  padding: 10px 14px; background: var(--surface);
}
.tl-item.st-ok { border-left-color: var(--green); }
.tl-item.st-fail { border-left-color: var(--red); background: var(--red-weak); }
.tl-item.st-run { border-left-color: var(--p); }
.tl-item.st-pending { opacity: 0.55; }
.tl-time { font-size: 11.5px; color: var(--t3); font-family: var(--mono); }
.tl-title { font-weight: 650; margin-top: 3px; }
.tl-desc { font-size: 12px; color: var(--t2); margin-top: 5px; word-break: break-all; white-space: pre-wrap; }
.notice-tip { display: flex; gap: 9px; padding: 11px 13px; background: var(--red-weak); color: var(--red-text); border-radius: 10px; font-size: 12.5px; line-height: 1.6; }
</style>

__zcode_status=$?
if [ "$__zcode_status" -eq 0 ]; then pwd -P > '/var/folders/sx/3g131pc13y742s7mlzzrfrb80000gn/T/zcode-20bb945d-82a7-47a1-b7f9-8009173a0568-cwd'; fi
exit "$__zcode_status"