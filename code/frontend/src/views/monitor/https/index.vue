<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import CopyText from '@/components/CopyText.vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { taskToast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { monitorApi } from '@/api/monitor'

const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const counts = reactive<Record<string, number>>({ ALL: 0, PASS: 0, WARN: 0, FAIL: 0 })
const lastCheckTime = ref<string | null>(null)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '' })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'PASS', label: '正常' }, { key: 'WARN', label: '警告', cntClass: 'warn' }, { key: 'FAIL', label: '失败', cntClass: 'danger' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

async function load() {
  loading.value = true
  try {
    const data: any = await monitorApi.httpsList({ ...query, tab: tab.value })
    list.value = data.list
    total.value = data.total
    Object.assign(counts, data.counts || {})
    lastCheckTime.value = data.lastCheckTime
  } finally {
    loading.value = false
  }
}
let searchTimer: number | null = null
watch(() => query.search, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

const rowCls = (h: any) => (h.result === 'FAIL' ? 'hl-red' : h.result === 'WARN' ? 'hl-amber' : '')
async function checkAll() {
  const res: any = await monitorApi.httpsCheck()
  taskToast('HTTPS 健康检查', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}
async function recheck(h: any) {
  const res: any = await monitorApi.httpsCheckOne(h.certId)
  taskToast('HTTPS 检查', res.taskNo, res.taskId ?? res.task_id ?? res.id)
}

onMounted(load)
</script>

<template>
  <PageShell title="HTTPS 健康检查" desc="从中央服务器发起 TLS 握手，比对线上证书指纹与中央库是否一致；每 10 分钟自动执行">
    <template #actions>
      <button v-if="$can('monitor:alert:view')" class="btn btn-primary" type="button" @click="checkAll"><CIcon name="play" />立即全量检查</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索域名" @keyup.esc="((query.search = ''), load())" />
        </div>
        <span class="spacer" />
        <span class="muted" style="font-size: 12.5px">上次检查 {{ lastCheckTime || '—' }}</span>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>域名</th><th>HTTP 状态</th><th>握手耗时</th><th class="col-xl">线上证书指纹</th><th>证书链</th><th>结果</th><th class="col-lg">检查时间</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="h in list" :key="h.id" class="clickable" :class="rowCls(h)" @click="router.push(`/cert/certificates/${h.certId}`)">
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :class="h.result === 'PASS' ? 'bg-green' : h.result === 'FAIL' ? 'bg-red' : 'bg-amber'"><CIcon name="gauge" /></span>
                    <div style="min-width: 0"><b class="mono">{{ h.domain }}</b><span class="sub ellipsis">{{ h.error || (h.result === 'PASS' ? `TLS 握手成功${h.tlsOk == null ? '' : ''} · ${h.serverHost || ''}` : h.result === 'WARN' ? '线上证书与中央库指纹不一致（可能经过 CDN / 代理）' : 'TLS 握手失败') }}</span></div>
                  </div>
                </td>
                <td><span v-if="h.httpStatus" class="mono" style="font-weight: 600">{{ h.httpStatus }}</span><span v-else class="muted">超时</span></td>
                <td><span v-if="h.handshakeMs != null" class="num">{{ h.handshakeMs }} ms</span><span v-else>—</span></td>
                <td class="col-xl"><div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap"><CopyText :value="h.servedFingerprint" :head="10" :tail="6" label="线上证书指纹" /><span v-if="h.fingerprintMatch == null" class="tag">—</span><span v-else class="tag" :class="h.fingerprintMatch ? 'tag-green' : 'tag-amber'" :title="h.fingerprintMatch ? '与中央库一致' : `中央库指纹 ${h.expectedFingerprint || '—'}`">{{ h.fingerprintMatch ? '一致' : '不一致' }}</span></div></td>
                <td><span v-if="h.chainValid == null" class="tag">—</span><span v-else class="tag" :class="h.chainValid ? 'tag-green' : 'tag-rose'">{{ h.chainValid ? '完整' : '不完整' }}</span></td>
                <td><Pill :map="M.HTTP" :k="h.result === '—' ? '-' : h.result" :text="h.result === '—' ? '未检查' : undefined" /></td>
                <td class="col-lg"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ h.checkTime || '—' }}</span></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button class="btn btn-soft btn-xs" type="button" @click="recheck(h)"><CIcon name="refresh" />重新检查</button>
                    <button class="btn btn-ghost btn-xs" type="button" @click="router.push(`/cert/certificates/${h.certId}`)"><CIcon name="eye" /></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="globe"
          title="暂无已部署的证书"
          desc="证书部署后自动纳入 HTTPS 健康检查"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
