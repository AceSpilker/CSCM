<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore, type MenuNode } from '@/stores/auth'

const store = useAuthStore()
const route = useRoute()
const router = useRouter()

/** 侧栏树（隐藏节点不进侧栏，如任务详情 / 证书详情 / 失败任务）。 */
const sidebarMenus = computed(() => store.menus.filter((m) => !m.hidden && m.title !== '个人中心'))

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

function onMenuSelect(path: string) {
  router.push(path.startsWith('/') ? path : '/' + path)
}

async function onLogout() {
  await store.logout()
  router.push('/login')
}
</script>

<template>
  <div class="app" :class="{ mini: store.mini }">
    <aside class="sidebar">
      <div style="display: flex; align-items: center; gap: 10px; padding: 0 16px; border-bottom: 1px solid var(--border)">
        <div
          style="width: 34px; height: 34px; border-radius: 10px; background: var(--p-grad); color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 14px; box-shadow: var(--sh-p)"
        >
          CS
        </div>
        <div v-if="!store.mini" style="min-width: 0">
          <div style="font-weight: 750; font-size: 15px; color: var(--t1)">CSCM</div>
          <div style="font-size: 11px; color: var(--t3); white-space: nowrap">证书集中管理平台 · V2.0</div>
        </div>
      </div>

      <div class="menu-scroll">
        <el-menu
          :collapse="store.mini"
          :default-active="route.path"
          :collapse-transition="false"
          style="border-right: 0; background: transparent"
          @select="onMenuSelect"
        >
          <template v-for="m in sidebarMenus" :key="m.id">
            <el-sub-menu v-if="m.children?.length" :index="m.path">
              <template #title>
                <el-icon><component :is="m.icon || 'Menu'" /></el-icon>
                <span>{{ m.title }}</span>
              </template>
              <template v-for="c in m.children" :key="c.id">
                <el-menu-item v-if="!c.hidden" :index="resolvePath(c)">{{ c.title }}</el-menu-item>
              </template>
            </el-sub-menu>
            <el-menu-item v-else-if="!m.hidden" :index="resolvePath(m)">
              <el-icon><component :is="m.icon || 'Menu'" /></el-icon>
              <template #title>{{ m.title }}</template>
            </el-menu-item>
          </template>
        </el-menu>
      </div>

      <div class="side-foot">
        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 8px">
          <span class="dot" style="width: 8px; height: 8px; border-radius: 50%; background: var(--green)" />
          <span>调度服务正常</span>
        </div>
        <div v-if="!store.mini" style="display: grid; gap: 4px; color: var(--t3)">
          <div style="display: flex; justify-content: space-between"><span>Celery 队列</span><b style="color: var(--t2)">3 / 3 在线</b></div>
          <div style="display: flex; justify-content: space-between"><span>Certbot</span><b style="color: var(--t2)">v5.10.0</b></div>
        </div>
      </div>
    </aside>

    <header class="topbar">
      <el-button text @click="store.mini = !store.mini" style="padding: 6px">
        <el-icon :size="18"><Expand v-if="store.mini" /><Fold v-else /></el-icon>
      </el-button>
      <div style="display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--t3); min-width: 0; overflow: hidden">
        <template v-for="(b, i) in breadcrumbs" :key="i">
          <span v-if="i" style="color: var(--t4)">/</span>
          <span :style="i === breadcrumbs.length - 1 ? 'color: var(--t2); font-weight: 600' : ''">{{ b }}</span>
        </template>
      </div>
      <div style="display: flex; align-items: center; gap: 14px">
        <el-tag type="primary" effect="light" round style="border: 0">
          <el-icon style="vertical-align: -2px"><Plus /></el-icon> 新建
        </el-tag>
        <el-badge :value="0" :hidden="true">
          <el-icon :size="17" style="color: var(--t2)"><Bell /></el-icon>
        </el-badge>
        <el-dropdown @command="(cmd: string) => (cmd === 'logout' ? onLogout() : router.push('/user-center'))">
          <span style="display: flex; align-items: center; gap: 8px; cursor: pointer">
            <el-avatar :size="30" style="background: var(--p-grad); font-size: 13px">
              {{ (store.user?.nickname || store.user?.username || '?').slice(0, 1) }}
            </el-avatar>
            <span style="font-size: 13px; color: var(--t1); font-weight: 600">{{ store.user?.nickname || store.user?.username }}</span>
            <el-icon :size="12" style="color: var(--t3)"><ArrowDown /></el-icon>
          </span>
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
  </div>
</template>

<style scoped>
.dot {
  box-shadow: 0 0 0 3px var(--green-weak);
}
.el-menu-item.is-active {
  background: var(--p-weak);
  color: var(--p-strong);
  border-radius: 10px;
}
:deep(.el-menu) {
  background: transparent;
}
:deep(.el-menu-item),
:deep(.el-sub-menu__title) {
  border-radius: 10px;
  height: 42px;
  line-height: 42px;
  margin-bottom: 2px;
}
</style>
