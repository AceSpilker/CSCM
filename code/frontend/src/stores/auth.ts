import { defineStore } from 'pinia'
import { authApi } from '@/api/auth'
import { clearTokens, getRefreshToken, getToken, setTokens } from '@/api/request'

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
  email: string
  phone: string
  status: boolean
  lastLogin: string | null
  lastLoginIp: string | null
  createTime: string
  /** 角色名称（展示用） */
  roles: string[]
  /** 权限串（按钮级控制用） */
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
    async login(payload: { userName: string; password: string; captchaKey: string; captchaCode: string }, remember = true) {
      const data: any = await authApi.login(payload)
      setTokens(data.token, data.refreshToken, remember)
      this.token = data.token
      // 登录接口只返回 token + 用户；菜单树来自 /auth/me/（与刷新页面后的恢复路径一致）
      await this.fetchMe()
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
        clearTokens()
        this.$reset()
      }
    },
  },
})
