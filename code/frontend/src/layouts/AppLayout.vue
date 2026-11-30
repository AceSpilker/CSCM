<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore, type MenuNode } from '@/stores/auth'
import CommandPalette from '@/components/CommandPalette.vue'

const store = useAuthStore()
const route = useRoute()
const router = useRouter()
const palette = ref<InstanceType<typeof CommandPalette> | null>(null)

/** EP 图标名 → 图标组件（菜单 icon 存的是 EP 图标名，由 init_data 种子下发） */
const ICONS: Record<string, any> = {
  Odometer: 'Odometer', Monitor: 'Monitor', Cpu: 'Cpu', Link: 'Link', Connection: 'Connection',
  Postcard: 'Postcard', Tickets: 'Tickets', EditPen: 'EditPen', Promotion: 'Promotion',
  Operation: 'Operation', List: 'List', RefreshRight: 'RefreshRight', Timer: 'Timer',
  DataLine: 'DataLine', AlarmClock: 'AlarmClock', CircleCheck: 'CircleCheck', Bell: 'Bell',
  Document: 'Document', Memo: 'Memo', Key: 'Key', DocumentChecked: 'DocumentChecked',
  Setting: 'Setting', User: 'User', Avatar: 'Avatar', Grid: 'Grid', Tools: 'Tools',
  ChatDotRound: 'ChatDotRound', Menu: 'Menu',
}

/** 侧栏分组：目录 → 组标签 + 页面项（原型 .menu-label/.mi，两层平铺） */
const groups = computed(() => {
  const out: { label: string; items: { node: MenuNode; path: string }[] }[] = []
  const walk = (nodes: MenuNode[], prefix: string) => {
    for (const n of nodes) {
      if (n.hidden || n.title === '个人中心') continue
      const full = n.path.startsWith('/') ? n.path : `${prefix}/${n.path}`
      if (n.children?.length) {
        out.push({ label: n.title, items: [] })
        walk(n.children, full)
      } else if (out.length) {
        out[out.length - 1].items.push({ node: n, path: full })
      }
    }
  }
  walk(store.menus, '')
  return out
})

const breadcrumbs = computed(() => {
  const find = (nodes: MenuNode[], trail: string[] = []): string[] => {
    for (const n of nodes) {
      const next = [...trail, n.title]
      if (route.path === resolvePath(n)) return next
      const hit = find(n.children || [], next)
      if (hit.length) return hit
    }
    return []
  }
  return find(store.menus)
})

function resolvePath(m: MenuNode): string {
  if (m.path.startsWith('/')) return m.path
  const find = (nodes: MenuNode[], prefix: string): string => {
    for (const n of nodes) {
      const p = n.path.startsWith('/') ? n.path : `${prefix}/${n.path}`
      if (n.id === m.parentId) return p
      const hit = find(n.children || [], p)
      if (hit) return hit
    }
    return ''
  }
  return find(store.menus, '') + '/' + m.path
}

async function onLogout() {
  await store.logout()
  router.push('/login')
}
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

      <div class="menu">
        <template v-for="(g, gi) in groups" :key="gi">
          <div class="menu-label">{{ g.label }}</div>
          <div
            v-for="it in g.items"
            :key="it.node.id"
            class="mi"
            :class="{ active: route.path === it.path }"
            @click="router.push(it.path)"
          >
            <el-icon class="ico" :size="18">
              <component :is="ICONS[it.node.icon] || 'Menu'" />
            </el-icon>
            <span>{{ it.node.title }}</span>
          </div>
        </template>
      </div>

      <div class="side-foot">
        <div class="side-status">
          <div class="ss-head">
            <span class="dot dot-green pulse" />
            调度服务正常
          </div>
          <div class="ss-row"><span>Celery 队列</span><b>3 / 3 在线</b></div>
          <div class="ss-row"><span>上次续期检查</span><b>今日 03:17</b></div>
          <div class="ss-row"><span>Certbot</span><b>v5.10.0</b></div>
        </div>
      </div>
    </aside>

    <header class="topbar">
      <el-button text class="icon-btn" style="width: 36px; height: 36px; padding: 0" @click="store.mini = !store.mini">
        <el-icon :size="18"><Expand v-if="store.mini" /><Fold v-else /></el-icon>
      </el-button>
      <div class="crumbs">
        <template v-for="(b, i) in breadcrumbs" :key="i">
          <span v-if="i" class="sep">/</span>
          <b v-if="i === breadcrumbs.length - 1">{{ b }}</b>
          <span v-else>{{ b }}</span>
        </template>
      </div>
      <div class="tb-right">
        <div class="search" @click="palette?.show()">
          <el-icon :size="15"><Search /></el-icon>
          <span>搜索服务器、域名、证书</span>
          <kbd>⌘K</kbd>
        </div>
        <button class="btn btn-primary" style="height: 34px; margin: 0 4px">
          <el-icon :size="14"><Plus /></el-icon> 新建
        </button>
        <button class="icon-btn">
          <el-icon :size="18"><Bell /></el-icon>
          <span class="dot-badge" />
        </button>
        <el-dropdown @command="(cmd: any) => (cmd === 'logout' ? onLogout() : router.push('/user-center'))">
          <div class="user">
            <div class="avatar">{{ (store.user?.nickname || store.user?.username || '?').slice(0, 1) }}</div>
            <div style="min-width: 0">
              <div class="user-name">{{ store.user?.nickname || store.user?.username }}</div>
              <div class="user-role">{{ (store.user?.roles || [])[0] || '—' }}</div>
            </div>
            <el-icon :size="12" style="color: var(--t3)"><ArrowDown /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">个人中心</el-dropdown-item>
              <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>

    <router-view />
    <CommandPalette ref="palette" />
  </div>
</template>
