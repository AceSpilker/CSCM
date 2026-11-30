<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import CopyText from '@/components/CopyText.vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Drawer from '@/components/ui/Drawer.vue'
import StepList from '@/components/StepList.vue'
import { toast, toastLink, confirm, esc } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { depStepsOf, type StepRow } from '@/components/ui/taskSteps'
import { deploymentApi } from '@/api/task'
import { logsApi } from '@/api/logs'

const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.search))
function clearFilter() {
  query.search = ''
  query.page = 1
  load()
}
const total = ref(0)
const query = reactive({ page: 1, page_size: 20, search: '' })
const drawer = reactive({ visible: false, d: null as any, steps: [] as StepRow[] })

async function load() {
  loading.value = true
  try {
    const data: any = await logsApi.deployments(query)
    list.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}
let timer: number | null = null
watch(() => query.search, () => {
  if (timer) clearTimeout(timer)
  timer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

async function openLogs(row: any) {
  const d: any = await logsApi.deploymentDetail(row.id)
  drawer.d = d
  drawer.steps = depStepsOf(d.steps)
  drawer.visible = true
}
async function exportCsv() {
  await logsApi.exportDeployments({ search: query.search || undefined })
  toast.success('导出完成', `已导出 ${total.value} 条部署日志`)
}
/** 回滚到此版本（docs/modules.html：仅 SUCCESS 且非当前版本；本身是 CERT_ROLLBACK 任务，需二次确认） */
async function rollback(d: any) {
  drawer.visible = false
  const ok = await confirm({ title: '回滚证书版本', danger: true, okText: '确认回滚', icon: 'rollback',
    html: `将 <b>${esc(d.serverName)}</b> 上的 current 软链指回 <b class="mono">releases/${esc(d.version || d.releaseVersion)}</b>，随后执行 nginx -t 与 reload；检查不通过会自动切回原版本。` })
  if (!ok) return
  const res: any = await deploymentApi.rollback(d.id)
  toastLink('warn', '回滚任务已创建', `${res.taskNo} · 已进入后台队列`, '查看任务', () => router.push(`/ops/tasks/${res.task_id || res.id}`))
  await load()
}
/** 重新部署（docs/modules.html：仅 FAILED / ROLLED_BACK 的记录，以证书当前版本重新执行） */
async function redeploy(d: any) {
  drawer.visible = false
  const ok = await confirm({ title: '重新部署', okText: '确认部署', icon: 'send',
    html: `将证书 <b>${esc(d.certName || d.certificateName || '')}</b> 的当前版本重新部署到 <b>${esc(d.serverName)}</b>，线上将在健康检查通过后切换到新版本。` })
  if (!ok) return
  const res: any = await deploymentApi.redeploy(d.id)
  toastLink('info', '重新部署任务已创建', `${res.taskNo} · 已进入后台队列`, '查看任务', () => router.push(`/ops/tasks/${res.task_id || res.id}`))
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="部署日志" desc="记录证书上传、文件校验、权限设置、Nginx 检查、Reload 与回滚等每个步骤的输出">
    <template #actions>
      <button class="btn" type="button" @click="exportCsv"><CIcon name="file-text" />导出</button>
    </template>
    <section class="card list-card">
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索部署编号、证书、服务器" @keyup.esc="((query.search = ''), load())" />
        </div>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr><th>部署编号</th><th>证书 → 服务器</th><th>步骤</th><th>校验值</th><th>结果</th><th class="r"></th></tr>
            </thead>
            <tbody>
              <tr v-for="d in list" :key="d.id" class="clickable" :class="d.deployStatus === 'FAILED' ? 'hl-red' : d.deployStatus === 'ROLLED_BACK' ? 'hl-amber' : ''" @click="openLogs(d)">
                <td><b class="mono" style="font-size: 12.5px">{{ d.deployNo }}</b><div class="sub mono">{{ d.deployTime || d.createTime }}</div></td>
                <td><div style="max-width: 300px; min-width: 0"><span style="font-weight: 600" class="ellipsis">{{ d.certName }}</span> <span class="muted">→</span> <span class="ellipsis" style="font-weight: 600">{{ d.serverName }}</span><div class="sub mono ellipsis">{{ d.serverHost }}</div></div></td>
                <td class="nw"><span class="num">{{ d.stepOk }} / {{ d.stepTotal }}</span> 完成<span v-if="d.deployStatus !== 'SUCCESS'" class="tag tag-rose" style="margin-left: 6px">{{ d.deployStatus === 'ROLLED_BACK' ? '含回滚' : d.failedStep ? `失败于 ${d.failedStep}` : '失败' }}</span></td>
                <td class="nw"><CopyText :value="d.checksum" :head="16" :tail="4" label="校验值" style="font-size: 12px; color: var(--t2)" /></td>
                <td><Pill :map="M.DEPLOY" :k="d.deployStatus" /></td>
                <td class="r" @click.stop><div class="actions">
                  <button class="btn btn-soft btn-xs" type="button" @click="openLogs(d)"><CIcon name="terminal" />查看日志</button>
                  <button class="btn btn-ghost btn-xs" type="button" title="部署详情" @click="router.push(`/cert/deployments`)"><CIcon name="arrow-right" /></button>
                </div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="layers"
          title="暂无部署日志"
          desc="部署任务执行后可在这里检索各步骤输出"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Drawer v-model="drawer.visible" width="w-lg">
      <template #title><span v-if="drawer.d" class="mono">{{ drawer.d.deployNo }}</span> <Pill v-if="drawer.d" :map="M.DEPLOY" :k="drawer.d.deployStatus" /></template>
      <template #sub>{{ drawer.d ? `${drawer.d.certName} → ${drawer.d.serverName} · ${drawer.d.deployTime || drawer.d.createTime}` : '' }}</template>
      <template v-if="drawer.d">
        <div class="kv">
          <div class="kv-item"><span>证书</span><b>{{ drawer.d.certName }}</b></div>
          <div class="kv-item"><span>目标服务器</span><b class="mono">{{ drawer.d.serverName }} · {{ drawer.d.serverHost }}</b></div>
          <div class="kv-item"><span>版本</span><b class="mono">releases/{{ drawer.d.version }}</b></div>
          <div class="kv-item"><span>上一版本</span><b class="mono">{{ drawer.d.prevVersion ? 'releases/' + drawer.d.prevVersion : '—（首次部署）' }}</b></div>
          <div class="kv-item"><span>SHA-256 校验值</span><b><CopyText :value="drawer.d.checksum" label="校验值" /></b></div>
          <div class="kv-item"><span>触发方式</span><b>{{ drawer.d.triggeredBy || '系统' }}<template v-if="drawer.d.taskNo"> · 任务 {{ drawer.d.taskNo }}</template></b></div>
        </div>
        <div v-if="drawer.d.error" class="mt notice danger"><CIcon name="alert-circle" /><div><b>失败原因</b><div>{{ drawer.d.error }}</div></div></div>
        <div class="mt">
          <div class="setting-title" style="font-size: 13px; margin-bottom: 10px"><CIcon name="layers" />执行步骤</div>
          <StepList :steps="drawer.steps" />
        </div>
        <div class="mt">
          <div class="console-head"><span class="dots"><i style="background: #ff5f57" /><i style="background: #febc2e" /><i style="background: #28c840" /></span>deploy {{ drawer.d.deployNo }} · {{ drawer.d.serverHost }}</div>
          <div class="console has-head" style="max-height: 320px">
            <div v-for="l in drawer.d.logs" :key="l.seq" class="ln"><span class="no">{{ l.seq }}</span><span class="lv" :class="'lv-' + (l.level || 'INFO').toLowerCase()">{{ l.level }}</span><span>{{ l.message }}</span></div>
            <div v-if="!drawer.d.logs?.length" class="dim">暂无日志输出</div>
          </div>
        </div>
      </template>
      <template #foot>
        <button v-if="drawer.d?.canRollback && $can('cert:deployment:rollback')" class="btn btn-danger" type="button" @click="rollback(drawer.d)"><CIcon name="rollback" />回滚到此版本</button>
        <button v-if="drawer.d?.canRedeploy && $can('cert:certificate:deploy')" class="btn btn-primary" type="button" @click="redeploy(drawer.d)"><CIcon name="send" />重新部署</button>
        <button class="btn" type="button" @click="drawer.visible = false">关闭</button>
      </template>
    </Drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
