/** 全局组件类型声明（main.ts 中 app.component 注册）。 */
declare module 'vue' {
  export interface GlobalComponents {
    CIcon: typeof import('./components/CIcon.vue')['default']
    Pager: typeof import('./components/Pager.vue')['default']
    Pill: typeof import('./components/Pill.vue')['default']
    StepProgress: typeof import('./components/StepProgress.vue')['default']
    Ring: typeof import('./components/Ring.vue')['default']
    Modal: typeof import('./components/ui/Modal.vue')['default']
    Drawer: typeof import('./components/ui/Drawer.vue')['default']
    Popover: typeof import('./components/ui/Popover.vue')['default']
  }
  export interface ComponentCustomProperties {
    /** 按钮级权限判断（main.ts 注册） */
    $can: (perm: string) => boolean
  }
}
export {}
