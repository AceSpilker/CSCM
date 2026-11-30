<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore, type MenuNode } from '@/stores/auth'
import { monitorApi } from '@/api/monitor'
import { taskApi } from '@/api/task'
import { systemApi } from '@/api/auth'
import CommandPalette from '@/components/CommandPalette.vue'
import { confirm, toast } from '@/components/ui/feedback'

const store = useAuthStore()
const route = useRoute()
const router = useRouter()

/** 隐藏的详情页 → 侧栏应高亮的菜单节点名（prototype 各详情路由的 menuKey） */
const ACTIVE_PARENT: Record<string, string> = {
  ServerDetail: 'Server', CertificateDetail: 'Certificate', TaskDetail: 'Task', UserCenter: '',
}

/** 侧栏分组：目录 → 组标签 + 页面项（原型 .menu-label/.mi，两层平铺）；无目录的顶级页面归入「概览」 */
const groups = computed(() => {
  const out: { label: string; items: { node: MenuNode; path: string }[] }[] = []
  const overview: { label: string; items: { node: MenuNode; path: string }[] } = { label: '概览', items: [] }
  const abs = (n: MenuNode, prefix: string) => (n.path.startsWith('/') ? n.path : `${prefix}/${n.path}`)
  const walk = (nodes: MenuNode[], prefix: string) => {
    for (const n of nodes) {
      if (n.hidden) continue
      const full = abs(n, prefix)
      if (n.children?.length) {
        out.push({ label: n.title, items: [] })
        walk(n.children, full)
      } else if (prefix) {
        out[out.length - 1]?.items.push({ node: n, path: full })
      } else {
        overview.items.push({ node: n, path: full })
      }
    }
  }
  walk(store.menus, '')
  // 目录下没有可见页面时不显示空分组（如只读角色的「系统管理」）
  const visible = out.filter((g) => g.items.length)
  return overview.items.length ? [overview, ...visible] : visible
})

/** 当前路由对应的侧栏项（详情页回落到所属列表项） */
const activeItem = computed(() => {
  const name = String(route.name || '')
  const target = ACTIVE_PARENT[name] ?? name
  let hit: { label: string; path: string; title: string } | null = null
  for (const g of groups.value) {
    for (const it of g.items) {
      if (it.node.name === target) hit = { label: g.label, path: it.path, title: it.node.title }
      else if (!hit && route.path.startsWith(it.path + '/')) hit = { label: g.label, path: it.path, title: it.node.title }
    }
  }
  return hit
})

const breadcrumbs = computed(() => {
  const title = (route.meta.title as string) || activeItem.value?.title || ''
  const group = activeItem.value?.label
  return group ? [group, title] : [title].filter(Boolean)
})

/* -------------------------------------------------- 顶栏弹层 */
const createBtn = ref<HTMLElement | null>(null)
const bellBtn = ref<HTMLElement | null>(null)
const userBtn = ref<HTMLElement | null>(null)
const searchEl = ref<HTMLElement | null>(null)
const palette = ref<InstanceType<typeof CommandPalette> | null>(null)
const createOpen = ref(false)
const bellOpen = ref(false)
const userOpen = ref(false)
const searchOpen = ref(false)
const aboutOpen = ref(false)

/** 顶栏弹层互斥（原型共用一个 #pop：打开任一即关闭其余），同一时刻只保留一个 */
function closePops(except?: 'create' | 'bell' | 'user' | 'search') {
  if (except !== 'create') createOpen.value = false
  if (except !== 'bell') bellOpen.value = false
  if (except !== 'user') userOpen.value = false
  if (except !== 'search') searchOpen.value = false
}
function togglePop(name: 'create' | 'bell' | 'user') {
  const was = { create: createOpen, bell: bellOpen, user: userOpen }[name].value
  closePops(name)
  ;({ create: createOpen, bell: bellOpen, user: userOpen } as const)[name].value = !was
}
/** ⌘K 或点击搜索框唤起全局搜索时，收起其余弹层 */
watch(searchOpen, (v) => { if (v) closePops('search') })

const hasPerm = (p: string) => (store.user?.permissions || []).includes(p)
/** 「新建」入口按权限串过滤（只读角色不显示无权限的创建项；超级管理员由后端返回全量权限） */
const CREATE_ITEMS = computed(() =>
  ([
    { icon: 'server', text: '服务器', path: '/resource/servers?new=1', perm: 'resource:server:create' },
    { icon: 'globe', text: '域名', path: '/resource/domains?new=1', perm: 'resource:domain:create' },
    { icon: 'cloud', text: 'DNS 服务商', path: '/resource/dns-providers?new=1', perm: 'resource:dnsProvider:create' },
    { icon: 'award', text: '申请证书', path: '/cert/certificates/apply', perm: 'cert:certificate:issue' },
  ] as const).filter((it) => hasPerm(it.perm)),
)
const canCreate = computed(() => CREATE_ITEMS.value.length > 0)

const canViewAlerts = computed(() => (store.user?.permissions || []).includes('monitor:alert:view'))
const openAlerts = ref<any[]>([])
const openAlertTotal = ref(0)
const failedTasks = ref(0)
/** 调度服务状态（真实探测：Redis / worker / Beat / Certbot），每 60s 刷新 */
const sys = ref<any>(null)
async function loadStatus() {
  if (!store.logged) return
  try { sys.value = await systemApi.status() } catch { /* 状态探测失败不打扰主流程 */ }
}
const sysOk = computed(() => !!sys.value?.mysql && !!sys.value?.redis && !!sys.value?.broker && (sys.value?.workers || 0) > 0)
let statusTimer: number | null = null

/** 侧栏「失败任务」徽标 + 铃铛红点：路由切换时刷新（失败任务数、未处理告警数） */
async function loadBadges() {
  if (!store.logged) return
  try {
    const [t, a]: any[] = await Promise.all([
      taskApi.list({ task_status: 'FAILED', page: 1, page_size: 1 }),
      canViewAlerts.value ? monitorApi.alerts({ status: 'OPEN', page: 1, page_size: 5 }) : Promise.resolve({ list: [], total: 0 }),
    ])
    failedTasks.value = t?.total || 0
    openAlertTotal.value = a?.total || 0
    openAlerts.value = a?.list || []
  } catch {
    /* 徽标属辅助信息，失败不打扰主流程 */
  }
}

async function ackAll() {
  const ok = await confirm({ title: '全部标为已读', text: `将 ${openAlertTotal.value} 条未处理告警全部标记为已确认？`, okText: '全部确认' })
  if (!ok) return
  await monitorApi.alertAckAll()
  toast.success('已全部标为已读')
  bellOpen.value = false
  await loadBadges()
}

async function onLogout() {
  const ok = await confirm({ title: '退出登录', text: '确定要退出当前账号吗？', danger: true, icon: 'logout', okText: '退出' })
  if (!ok) return
  userOpen.value = false
  await store.logout()
  router.push('/login')
}

watch(() => route.fullPath, loadBadges)
onMounted(() => {
  loadBadges()
  loadStatus()
  statusTimer = window.setInterval(loadStatus, 60000)
})
onBeforeUnmount(() => statusTimer && clearInterval(statusTimer))
</script>

<template>
  <div class="app" :class="{ mini: store.mini }">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-logo">CS</div>
        <div class="brand-text" style="min-width: 0">
          <div class="brand-name">CSCM</div>
          <div class="brand-sub">证书集中管理平台 · V2.0</div>
        </div>
      </div>

      <nav class="menu" aria-label="主导航">
        <template v-for="(g, gi) in groups" :key="gi">
          <div class="menu-label">{{ g.label }}</div>
          <a
            v-for="it in g.items"
            :key="it.node.id"
            class="mi"
            :class="{ active: activeItem?.path === it.path }"
            :href="'#' + it.path"
            :title="it.node.title"
            @click.prevent="router.push(it.path)"
          >
            <CIcon :name="it.node.icon || 'more'" />
            <span>{{ it.node.title }}</span>
            <span v-if="it.node.name === 'OpsFailedTask' && failedTasks" class="mi-badge">{{ failedTasks }}</span>
          </a>
        </template>
      </nav>

      <div class="side-foot">
        <div class="side-status">
          <div class="ss-head">
            <span class="dot pulse" :class="sysOk ? 'dot-green' : 'dot-red'" />
            {{ !sys ? '调度服务探测中…' : sysOk ? '调度服务正常' : '调度服务异常' }}
          </div>
          <div class="ss-row"><span>Celery 队列</span><b :style="sys && !(sys.broker && sys.workers) ? 'color: var(--red-text)' : ''">{{ sys ? (sys.workers ? `${sys.workers} 个 worker 在线` : '无 worker 在线') : '—' }}</b></div>
          <div class="ss-row"><span>Beat 最近调度</span><b>{{ sys?.beatLastRun ? sys.beatLastRun.slice(5, 16) : '—' }}</b></div>
          <div class="ss-row"><span>MySQL</span><b :style="sys && !sys.mysql ? 'color: var(--red-text)' : ''">{{ sys ? (sys.mysql ? (sys.mysqlVersion ? `已连接 · ${sys.mysqlVersion}` : '已连接') : '不可用') : '—' }}</b></div>
          <div class="ss-row"><span>Redis</span><b :style="sys && !sys.redis ? 'color: var(--red-text)' : ''">{{ sys ? (sys.redis ? '已连接' : '不可用') : '—' }}</b></div>
          <div class="ss-row"><span>Certbot</span><b :style="sys && !sys.certbotVersion ? 'color: var(--amber-text)' : ''">{{ sys ? (sys.certbotVersion ? 'v' + sys.certbotVersion : '未安装') : '—' }}</b></div>
        </div>
      </div>
    </aside>

    <header class="topbar">
      <button class="icon-btn" type="button" title="收起 / 展开侧栏" @click="store.mini = !store.mini"><CIcon name="panel-left" /></button>
      <div class="crumbs">
        <template v-for="(b, i) in breadcrumbs" :key="i">
          <span v-if="i" class="sep">/</span>
          <b v-if="i === breadcrumbs.length - 1">{{ b }}</b>
          <span v-else>{{ b }}</span>
        </template>
      </div>
      <div class="tb-right">
        <div ref="searchEl" class="search" :class="{ open: searchOpen }" @click="searchOpen = true">
          <CIcon name="search" />
          <span>搜索服务器、域名、证书</span>
          <kbd>⌘K</kbd>
        </div>
        <button v-if="canCreate" ref="createBtn" class="btn btn-primary" type="button" :class="{ active: createOpen }" style="height: 34px; margin: 0 4px" @click="togglePop('create')">
          <CIcon name="plus" />新建
        </button>
        <button ref="bellBtn" class="icon-btn" type="button" title="告警通知" :class="{ active: bellOpen }" @click="togglePop('bell')">
          <CIcon name="bell" />
          <span v-if="openAlertTotal" class="dot-badge" />
        </button>
        <button class="icon-btn" type="button" title="关于 CSCM" @click="aboutOpen = true"><CIcon name="help" /></button>
        <div ref="userBtn" class="user" :class="{ active: userOpen }" @click="togglePop('user')">
          <div class="avatar">{{ (store.user?.nickname || store.user?.username || '?').slice(0, 1) }}</div>
          <div class="user-text" style="min-width: 0">
            <div class="user-name">{{ store.user?.nickname || store.user?.username }}</div>
            <div class="user-role">{{ (store.user?.roles || [])[0] || '—' }}</div>
          </div>
          <CIcon name="chevron-down" :size="14" style="color: var(--t3)" />
        </div>
      </div>
    </header>

    <router-view />

    <CommandPalette ref="palette" v-model="searchOpen" :anchor="searchEl" />

    <!-- 新建 -->
    <Popover v-model="createOpen" :anchor="createBtn">
      <div class="pop-head">新建</div>
      <a v-for="it in CREATE_ITEMS" :key="it.path" class="pop-item" @click="(createOpen = false), router.push(it.path)">
        <CIcon :name="it.icon" />{{ it.text }}
      </a>
    </Popover>

    <!-- 告警通知 -->
    <Popover v-model="bellOpen" :anchor="bellBtn" width="w-xl">
      <div class="pop-head">
        <span>告警通知 <span class="tag tag-rose">{{ openAlertTotal }} 条未处理</span></span>
        <a class="link" style="font-weight: 600; font-size: 12px" @click="(bellOpen = false), router.push('/monitor/alerts')">查看全部</a>
      </div>
      <a v-for="a in openAlerts" :key="a.id" class="pop-item" style="align-items: flex-start" @click="(bellOpen = false), router.push('/monitor/alerts')">
        <span class="ticon" :class="'bg-' + (a.level === 'CRITICAL' ? 'red' : 'amber')"><CIcon name="alert-triangle" /></span>
        <span style="flex: 1; min-width: 0">
          <span class="ellipsis" style="display: block; font-weight: 600">{{ a.title }}</span>
          <span style="font-size: 11.5px; color: var(--t3)">{{ a.lastSeen }} · {{ a.objectType }}</span>
        </span>
      </a>
      <div v-if="!openAlerts.length" style="padding: 22px; text-align: center; color: var(--t3); font-size: 12.5px">暂无未处理告警</div>
      <div class="pop-sep" />
      <a class="pop-item" :style="{ opacity: openAlertTotal ? 1 : 0.5 }" @click="openAlertTotal && ackAll()">
        <CIcon name="check-circle" />全部标为已读
      </a>
    </Popover>

    <!-- 用户菜单 -->
    <Popover v-model="userOpen" :anchor="userBtn">
      <div style="padding: 10px 11px 8px; display: flex; gap: 10px; align-items: center; border-bottom: 1px solid var(--border); margin-bottom: 5px">
        <div class="avatar">{{ (store.user?.nickname || store.user?.username || '?').slice(0, 1) }}</div>
        <div style="min-width: 0">
          <div style="font-weight: 700; font-size: 13.5px">{{ store.user?.nickname || store.user?.username }}</div>
          <div class="ellipsis" style="font-size: 12px; color: var(--t3)">{{ (store.user?.roles || [])[0] || '—' }} · {{ store.user?.email || store.user?.username }}</div>
        </div>
      </div>
      <div class="pop-item" @click="(userOpen = false), router.push('/user-center')"><CIcon name="users" />个人中心</div>
      <div class="pop-item" @click="(userOpen = false), router.push({ path: '/user-center', query: { tab: 'password' } })"><CIcon name="key" />修改密码</div>
      <div class="pop-item danger" @click="onLogout"><CIcon name="logout" />退出登录</div>
    </Popover>

    <!-- 关于 -->
    <Modal v-model="aboutOpen" title="关于 CSCM" width="w-sm">
      <div style="display: flex; gap: 14px; align-items: center; margin-bottom: 14px">
        <div class="brand-logo" style="width: 48px; height: 48px; font-size: 15px">CS</div>
        <div>
          <div style="font-weight: 750; font-size: 16px">CSCM 证书集中管理平台 V2.0</div>
          <div class="muted" style="font-size: 12.5px">多服务器 SSL/TLS 证书集中管理平台</div>
        </div>
      </div>
      <div class="notice info"><CIcon name="info" /><div><b>说明</b><div>证书申请（Let's Encrypt DNS-01）、自动续期、多服务器部署与回滚、到期与 HTTPS 监控、告警通知。设计与使用说明见 <b>docs/</b> 文档中心。</div></div></div>
      <div style="margin-top: 14px; font-size: 12.5px; color: var(--t2); line-height: 1.8">· 开发环境一律使用 ACME Staging，Production 签发需授权确认<br />· 私钥仅保存在中央服务器，不提供查看与下载<br />· 部署采用版本目录 + 原子切换，检查失败自动回滚</div>
      <template #foot><button class="btn btn-primary" type="button" @click="aboutOpen = false">知道了</button></template>
    </Modal>
  </div>
</template>
