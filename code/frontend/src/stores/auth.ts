import { defineStore } from 'pinia'
import { authApi } from '@/api/auth'
import { getRefreshToken, getToken } from '@/api/request'

export interface MenuNode {
  id: number
  name: string
  title: string
  type: string
  icon: string
  path: string
  component: string
  permission: string
  hidden: boolean
  order: number
  parentId: number | null
  children?: MenuNode[]
}

interface UserInfo {
  id: number
  username: string
  nickname: string
  avatar: string
  roles: string[]
  permissions: string[]
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: getToken(),
    menus: [] as MenuNode[],
    user: null as UserInfo | null,
    mini: false,
  }),
  getters: {
    logged: (s) => !!s.token,
    flatMenus: (s): MenuNode[] => {
      const out: MenuNode[] = []
      const walk = (nodes: MenuNode[]) => nodes.forEach((n) => (out.push(n), walk(n.children || [])))
      walk(s.menus)
      return out
    },
  },
  actions: {
    async login(payload: { userName: string; password: string; captchaKey: string; captchaCode: string }) {
      const data: any = await authApi.login(payload)
      localStorage.setItem('cscm.token', data.token)
      localStorage.setItem('cscm.refresh', data.refreshToken)
      this.token = data.token
      this.user = data.user
      this.menus = data.menus || []
    },
    async fetchMe() {
      const data: any = await authApi.me()
      this.user = data
      this.menus = data.menus || []
    },
    async logout() {
      try {
        await authApi.logout(getRefreshToken())
      } finally {
        localStorage.removeItem('cscm.token')
        localStorage.removeItem('cscm.refresh')
        this.$reset()
      }
    },
  },
})
