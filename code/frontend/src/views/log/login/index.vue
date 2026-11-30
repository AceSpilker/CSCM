<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { logsApi } from '@/api/logs'

const route = useRoute()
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
const counts = reactive<Record<string, number>>({ ALL: 0, OK: 0, FAIL: 0 })
const tab = ref('ALL')
// 支持从用户管理「查看登录记录」跳转预置：?username=admin
const query = reactive({ page: 1, page_size: 20, search: String(route.query.username || '') })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'OK', label: '成功' }, { key: 'FAIL', label: '失败', cntClass: 'danger' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

/** 结果码 → 可读说明 */
const MSG: Record<string, string> = {
  'SYS.OK': '登录成功', 'AUTH.INVALID_CREDENTIALS': '用户名或密码错误', 'AUTH.CAPTCHA_INVALID': '验证码错误或已过期', 'AUTH.CAPTCHA_REQUIRED': '缺少验证码',
  'AUTH.INVALID_CREDENTIAL': '用户名或密码错误', 'AUTH.USER_LOCKED': '账号已锁定（连续失败）', 'AUTH.USER_DISABLED': '账号已禁用', 'AUTH.USER_NOT_FOUND': '用户不存在', 'AUTH.PASSWORD_EXPIRED': '密码已过期',
  'SYS.RATE_LIMITED': '请求过于频繁',
}
const msgText = (r: any) => (r.ok ? '登录成功' : MSG[r.msgCode] || r.msgCode || '登录失败')
const uaText = (ua: string) => {
  const m = /((?:Edg|Chrome|Firefox|Safari|Version)\/[\d.]+)/.exec(ua || '')
  const os = /Windows/.test(ua || '') ? 'Windows' : /Mac OS X/.test(ua || '') ? 'macOS' : /Linux/.test(ua || '') ? 'Linux' : ''
  return [m ? m[1].replace('Version/', 'Safari ') : '', os].filter(Boolean).join(' / ') || ua || '—'
}

async function load() {
  loading.value = true
  try {
    const data: any = await logsApi.login({ ...query, tab: tab.value })
    list.value = data.list
    total.value = data.total
    Object.assign(counts, data.counts || {})
  } finally {
    loading.value = false
  }
}
let timer: number | null = null
watch(() => query.search, () => {
  if (timer) clearTimeout(timer)
  timer = window.setTimeout(() => ((query.page = 1), load()), 180)
})
async function exportCsv() {
  await logsApi.exportLogin({ search: query.search || undefined, tab: tab.value === 'ALL' ? undefined : tab.value })
  toast.success('导出完成', `已导出 ${total.value} 条登录日志`)
}

onMounted(load)
</script>

<template>
  <PageShell title="登录日志" desc="登录成功 / 失败全量记录（含验证码错误与锁定事件）；连续失败 5 次锁定 15 分钟；保留 90 天">
    <template #actions>
      <button class="btn" type="button" @click="exportCsv"><CIcon name="file-text" />导出</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索用户名、IP" @keyup.esc="((query.search = ''), router.replace({ path: '/log/login' }), load())" />
        </div>
        <span v-if="route.query.username" class="tag tag-blue" style="height: 26px">用户：{{ route.query.username }}<CIcon name="x" style="cursor: pointer; margin-left: 4px" :size="12" @click="((query.search = ''), router.replace({ path: '/log/login' }), load())" /></span>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr><th>时间</th><th>登录名</th><th>结果</th><th>说明</th><th>IP</th><th class="col-lg">User-Agent</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in list" :key="r.id" :class="{ 'hl-red': !r.ok }">
                <td><span class="mono" style="font-size: 12px">{{ r.time }}</span></td>
                <td>
                  <div class="ncell">
                    <span class="ncell-ico" :class="r.ok ? 'bg-green' : 'bg-red'"><CIcon :name="r.ok ? 'check-circle' : 'x-circle'" /></span>
                    <div style="min-width: 0"><b>{{ r.username || '—' }}</b><span class="sub mono">{{ r.msgCode || '—' }}</span></div>
                  </div>
                </td>
                <td><Pill :map="M.RESULT" :k="r.ok ? 'SUCCESS' : 'FAILED'" :text="r.ok ? '成功' : '失败'" /></td>
                <td><span style="font-size: 12.5px">{{ msgText(r) }}</span></td>
                <td><span class="mono" style="font-size: 12.5px; color: var(--t2)">{{ r.ip || '—' }}</span></td>
                <td class="col-lg"><span class="muted ellipsis" style="font-size: 12px; display: block; max-width: 280px" :title="r.userAgent">{{ uaText(r.userAgent) }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="history"
          title="暂无登录记录"
          desc=""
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
