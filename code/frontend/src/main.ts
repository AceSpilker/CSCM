import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
// 样式顺序：EP 基础 → 原型移植层（组件） → EP 覆盖层
import 'element-plus/dist/index.css'
import './styles/tokens.css'
import './styles/cscm-ui.css'
import './styles/ep-overrides.css'
import App from './App.vue'
import { useAuthStore } from './stores/auth'
import { router } from './router'
import CIcon from './components/CIcon.vue'
import Pager from './components/Pager.vue'
import Pill from './components/Pill.vue'
import StepProgress from './components/StepProgress.vue'
import Ring from './components/Ring.vue'
import Modal from './components/ui/Modal.vue'
import Drawer from './components/ui/Drawer.vue'
import Popover from './components/ui/Popover.vue'
import sprite from './assets/icons.svg?raw'

// 原型图标雪碧图注入文档（与 prototype/index.html 一致：<use href="#i-xxx"/> 同文档引用）
if (!document.getElementById('i-dashboard')) {
  document.body.insertAdjacentHTML('afterbegin', sprite)
}

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}
app.component('CIcon', CIcon)
app.component('Pager', Pager)
app.component('Pill', Pill)
app.component('StepProgress', StepProgress)
app.component('Ring', Ring)
app.component('Modal', Modal)
app.component('Drawer', Drawer)
app.component('Popover', Popover)
/** 按钮级权限：模板中 v-if="$can('resource:server:create')"，权限串来自 /auth/me/（与后端 rbac_permissions 同一套） */
app.config.globalProperties.$can = (perm: string) => {
  const u = useAuthStore().user as any
  return !!u?.superuser || !!u?.permissions?.includes(perm)
}
app.mount('#app')
