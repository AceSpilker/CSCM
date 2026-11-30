import { createRouter, createWebHashHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

/** hash 路由（docs/frontend.html）；动态菜单按 sys_menu 下发的 component 懒加载注册。 */
const viewModules = import.meta.glob('../views/**/*.vue')

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/login/index.vue'), meta: { public: true } },
    {
      path: '/',
      name: 'root',
      component: () => import('@/layouts/AppLayout.vue'),
      children: [
        { path: '', redirect: '/dashboard' },
        { path: 'user-center', name: 'UserCenter', component: () => import('@/views/user-center/index.vue'), meta: { title: '个人中心' } },
        // 未注册的地址（无权限菜单 / 地址错误）→ 友好提示页，避免空白
        { path: ':pathMatch(.*)*', name: 'NotFound', component: () => import('@/views/notfound/index.vue'), meta: { title: '页面不存在' } },
      ],
    },
  ],
})

/** 把后端菜单树转成路由（component 与 views 目录一一对应；缺失组件回退到占位页）。 */
export function addMenuRoutes(nodes: any[], prefix = '') {
  for (const m of nodes || []) {
    const full = m.path?.startsWith('/') ? m.path : (prefix ? prefix + '/' + (m.path || '') : '')
    if (m.component && !m.children?.length && m.path && !router.hasRoute(m.name)) {
      const loader = viewModules[`../views/${m.component}.vue`]
      router.addRoute('root', {
        path: full,
        name: m.name,
        component: loader ? (loader as any) : () => import('@/views/placeholder/index.vue'),
        meta: { title: m.title, menu: m },
      })
    }
    addMenuRoutes(m.children || [], full || prefix)
  }
}

router.beforeEach(async (to) => {
  const store = useAuthStore()
  if (to.meta.public) return true
  if (!store.logged) return { path: '/login', query: { redirect: to.fullPath } }
  if (!store.user) {
    await store.fetchMe()
    addMenuRoutes(store.menus)
    return to.fullPath
  }
  return true
})

export default router

// 调试用：浏览器控制台可查路由表
if (import.meta.env.DEV) (window as any).__router = router
