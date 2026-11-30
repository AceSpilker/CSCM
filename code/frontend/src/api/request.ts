import axios from 'axios'
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import router from '@/router'

/** 统一请求层（docs/api.html）：{code,msgCode,data}；401 静默刷新重放；业务错误按 msgCode 提示。 */
const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/', timeout: 30000 })

const REFRESH_SKIP = ['/api/v1/auth/login/', '/api/v1/auth/refresh/', '/api/v1/auth/captcha/']
let refreshing: Promise<string | null> | null = null

export function getToken(): string {
  return localStorage.getItem('cscm.token') || ''
}
export function getRefreshToken(): string {
  return localStorage.getItem('cscm.refresh') || ''
}

async function doRefresh(): Promise<string | null> {
  if (!getRefreshToken()) return null
  refreshing ??= axios
    .post('/api/v1/auth/refresh/', { refreshToken: getRefreshToken() })
    .then((res) => {
      if (res.data.code !== 0) return null
      localStorage.setItem('cscm.token', res.data.data.token)
      localStorage.setItem('cscm.refresh', res.data.data.refreshToken)
      return res.data.data.token
    })
    .catch(() => null)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  async (res) => {
    const body = res.data
    if (body?.code === undefined) return body
    if (body.code === 0) return body.data ?? body
    // 401：静默刷新后重放一次
    if (body.code === 401 && !REFRESH_SKIP.includes(res.config.url || '')) {
      const token = await doRefresh()
      if (token) {
        res.config.headers.Authorization = `Bearer ${token}`
        return http.request(res.config)
      }
      localStorage.removeItem('cscm.token')
      localStorage.removeItem('cscm.refresh')
      router.push('/login')
    }
    const msg = body.msg || defaultText(body.msgCode)
    ElMessage.error(msg)
    return Promise.reject(Object.assign(new Error(msg), { body }))
  },
  async (err) => {
    const body = err.response?.data
    if (body?.code === 401 && !REFRESH_SKIP.includes(err.config?.url || '')) {
      const token = await doRefresh()
      if (token) {
        err.config.headers.Authorization = `Bearer ${token}`
        return http.request(err.config)
      }
      localStorage.removeItem('cscm.token')
      localStorage.removeItem('cscm.refresh')
      router.push('/login')
    }
    const msg = body?.msg || defaultText(body?.msgCode) || err.message
    ElMessage.error(msg)
    return Promise.reject(Object.assign(err, { body }))
  },
)

function defaultText(msgCode?: string): string {
  const table: Record<string, string> = {
    'AUTH.TOKEN_EXPIRED': '登录已过期，请重新登录',
    'AUTH.PERMISSION_DENIED': '无权限执行该操作',
    'AUTH.LOGIN_FAILED': '用户名或密码错误',
    'AUTH.CAPTCHA_INVALID': '验证码错误或已过期',
    'AUTH.LOCKED': '连续失败次数过多，账号已临时锁定',
    'SYS.PARAM_INVALID': '参数校验失败',
    'SYS.NOT_FOUND': '资源不存在',
  }
  return table[msgCode || ''] || ''
}

/** 时间统一 YYYY-MM-DD HH:mm:ss（docs/modules.html 时间展示） */
export function fmtTime(v?: string | null): string {
  return v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '—'
}

export default http
