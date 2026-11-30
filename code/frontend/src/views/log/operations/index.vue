<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRoute } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Drawer from '@/components/ui/Drawer.vue'
import { toast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { logsApi } from '@/api/logs'

const route = useRoute()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.module || query.result || query.search))
function clearFilter() {
  query.search = ''
  query.module = ''
  query.result = ''
  query.page = 1
  load()
}
const total = ref(0)
const modules = ref<{ value: string; label: string }[]>([])
// 支持从用户管理「查看操作记录」跳转预置：?user=admin / ?module=certificates
const query = reactive({ page: 1, page_size: 20, search: '', module: String(route.query.module || ''), result: String(route.query.result || '') })
const drawer = reactive({ visible: false, row: null as any })

async function load() {
  loading.value = true
  try {
    const data: any = await logsApi.operations({ ...query, user: String(route.query.user || '') || undefined, module: query.module || undefined, result: query.result || undefined })
    list.value = data.list
    total.value = data.total
    modules.value = data.modules || []
  } finally {
    loading.value = false
  }
}
let timer: number | null = null
watch(() => query.search, () => {
  if (timer) clearTimeout(timer)
  timer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

const objectText = (r: any) => (r.objectId ? `#${r.objectId}` : r.params && r.params !== '{}' ? r.params : '—')
const prettyParams = (p: string) => {
  try { return JSON.stringify(JSON.parse(p), null, 2) } catch { return p || '—' }
}
async function exportCsv() {
  await logsApi.exportOperations({ search: query.search || undefined, module: query.module || undefined, result: query.result || undefined })
  toast.success('导出完成', `已导出 ${total.value} 条操作日志`)
}

onMounted(load)
</script>

<template>
  <PageShell title="系统操作日志" desc="记录登录、资源管理、证书申请 / 续期 / 部署、删除与系统配置变更；保留 90 天">
    <template #actions>
      <button class="btn" type="button" @click="exportCsv"><CIcon name="file-text" />导出</button>
    </template>
    <section class="card list-card">
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索操作人、路径、参数" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.module" class="fselect" style="width: 150px" @change="((query.page = 1), load())">
          <option value="">全部模块</option>
          <option v-for="m in modules" :key="m.value" :value="m.value">{{ m.label }}</option>
        </select>
        <span v-if="route.query.user" class="tag tag-blue" style="height: 26px">操作人：{{ route.query.user }}<CIcon name="x" style="cursor: pointer; margin-left: 4px" :size="12" @click="(($router.replace({ path: '/log/operations' })), load())" /></span>
        <select v-model="query.result" class="fselect" style="width: 130px" @change="((query.page = 1), load())">
          <option value="">全部结果</option>
          <option value="SUCCESS">成功</option>
          <option value="FAILED">失败</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>时间</th><th>操作人</th><th>模块</th><th class="nw">操作</th><th>对象</th><th>IP</th><th>结果</th><th class="r"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in list" :key="r.id" class="clickable" :class="{ 'hl-red': r.result === 'FAILED' }" @click="((drawer.row = r), (drawer.visible = true))">
                <td class="nw"><span class="mono" style="font-size: 12px">{{ r.time }}</span></td>
                <td>
                  <span v-if="r.user === '系统'" class="tag">系统</span>
                  <div v-else class="ncell"><span class="avatar sm" style="background: linear-gradient(135deg, #3d63f5, #7b61ff); margin-right: 0">{{ (r.user || '?').charAt(0).toUpperCase() }}</span><b>{{ r.user }}</b></div>
                </td>
                <td class="nw"><span class="tag tag-blue">{{ r.moduleName }}</span></td>
                <td class="nw"><b style="font-weight: 600">{{ r.action }}</b></td>
                <td><div style="max-width: 300px; min-width: 0"><div class="ellipsis" style="font-weight: 500" :title="objectText(r)">{{ objectText(r) }}</div><div class="sub ellipsis">{{ r.method }} {{ r.path }}</div></div></td>
                <td class="nw"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ r.ip || '—' }}</span></td>
                <td><Pill :map="M.RESULT" :k="r.result" /></td>
                <td class="r" @click.stop><div class="actions"><button class="btn btn-ghost btn-xs" type="button" title="查看" @click="((drawer.row = r), (drawer.visible = true))"><CIcon name="eye" /></button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="file-text"
          title="暂无操作日志"
          desc=""
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Drawer v-model="drawer.visible" width="w-lg" title="操作日志详情" :sub="drawer.row ? `#${String(drawer.row.id).padStart(6, '0')} · ${drawer.row.time}` : ''">
      <template v-if="drawer.row">
        <div class="kv">
          <div class="kv-item"><span>操作人</span><b>{{ drawer.row.user }}</b></div>
          <div class="kv-item"><span>模块</span><b>{{ drawer.row.moduleName }}</b></div>
          <div class="kv-item"><span>操作</span><b>{{ drawer.row.action }}</b></div>
          <div class="kv-item"><span>对象</span><b>{{ objectText(drawer.row) }}</b></div>
          <div class="kv-item"><span>结果</span><b><Pill :map="M.RESULT" :k="drawer.row.result" /></b></div>
          <div class="kv-item"><span>IP 地址</span><b class="mono">{{ drawer.row.ip || '—' }}</b></div>
          <div class="kv-item"><span>请求方法</span><b class="mono">{{ drawer.row.method }}</b></div>
          <div class="kv-item"><span>请求路径</span><b class="mono">{{ drawer.row.path }}</b></div>
          <div class="kv-item"><span>HTTP 状态 / 业务码</span><b class="mono">{{ drawer.row.code }} / {{ drawer.row.bizCode || '0' }}</b></div>
          <div class="kv-item"><span>耗时</span><b>{{ drawer.row.costMs }} ms</b></div>
          <div class="kv-item"><span>Trace ID</span><b class="mono">{{ drawer.row.traceId || '—' }}</b></div>
        </div>
        <div class="mt">
          <div class="setting-title" style="font-size: 13px; margin-bottom: 10px"><CIcon name="key" />请求参数（敏感字段已脱敏）</div>
          <div class="code">{{ prettyParams(drawer.row.params) }}</div>
        </div>
        <div class="mt notice info"><CIcon name="info" /><div><b>审计说明</b><div>所有写操作（POST / PUT / PATCH / DELETE）自动记录；密码、Token 等敏感字段以 *** 保存，日志保留 90 天。</div></div></div>
      </template>
      <template #foot><button class="btn" type="button" @click="drawer.visible = false">关闭</button></template>
    </Drawer>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
