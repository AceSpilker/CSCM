import axios from 'axios'
import dayjs from 'dayjs'
import router from '@/router'
import { toast } from '@/components/ui/feedback'

/** 统一请求层（docs/api.html）：{code,msgCode,data}；401 静默刷新重放；业务错误按 msgCode 提示。 */
const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/', timeout: 30000 })

const REFRESH_SKIP = ['/api/v1/auth/login/', '/api/v1/auth/refresh/', '/api/v1/auth/captcha/']
let refreshing: Promise<string | null> | null = null

export function getToken(): string {
  return localStorage.getItem('cscm.token') || sessionStorage.getItem('cscm.token') || ''
}
export function getRefreshToken(): string {
  return localStorage.getItem('cscm.refresh') || sessionStorage.getItem('cscm.refresh') || ''
}
/** 「记住我」→ localStorage（长期）；否则 sessionStorage（关闭标签页即失效） */
export function setTokens(token: string, refresh: string, remember = true) {
  clearTokens()
  const s = remember ? localStorage : sessionStorage
  s.setItem('cscm.token', token)
  s.setItem('cscm.refresh', refresh)
}
export function clearTokens() {
  for (const s of [localStorage, sessionStorage]) {
    s.removeItem('cscm.token')
    s.removeItem('cscm.refresh')
  }
}
function saveRefreshed(token: string, refresh: string) {
  const s = sessionStorage.getItem('cscm.refresh') ? sessionStorage : localStorage
  s.setItem('cscm.token', token)
  s.setItem('cscm.refresh', refresh)
}

async function doRefresh(): Promise<string | null> {
  if (!getRefreshToken()) return null
  refreshing ??= axios
    .post('/api/v1/auth/refresh/', { refreshToken: getRefreshToken() })
    .then((res) => {
      if (res.data.code !== 0) return null
      saveRefreshed(res.data.data.token, res.data.data.refreshToken)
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
      clearTokens()
      router.push('/login')
    }
    const msg = errText(body)
    toast.error(msg)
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
      clearTokens()
      router.push('/login')
    }
    const msg = errText(body, err.message)
    toast.error(msg)
    return Promise.reject(Object.assign(err, { body }))
  },
)

/** 后端错误文案：msg（缺省按 msgCode 取默认）+ 字段级错误明细（errors[].msg），让表单校验失败原因可见 */
function errText(body: any, fallback = ''): string {
  const base = body?.msg || defaultText(body?.msgCode) || fallback
  const details = (Array.isArray(body?.errors) ? body.errors : []).map((e: any) => e?.msg).filter(Boolean)
  return details.length ? `${base}：${[...new Set(details)].join('；')}` : base
}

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

/** 文件下载（导出 CSV 等）：带鉴权头请求二进制，按响应头文件名保存。
 *  不经过 http 拦截器（拦截器会把响应解包为 data，丢失 headers），失败时解析 blob 中的 JSON 错误体并提示。 */
export async function download(url: string, params?: Record<string, unknown>): Promise<void> {
  let res
  try {
    res = await axios.get(url, { baseURL: http.defaults.baseURL, params, responseType: 'blob', headers: { Authorization: `Bearer ${getToken()}` } })
  } catch (err: any) {
    let msg = err?.message || '导出失败'
    try { msg = JSON.parse(await err?.response?.data?.text())?.msg || msg } catch { /* 非 JSON 错误体 */ }
    toast.error(msg)
    throw err
  }
  const cd = res.headers?.['content-disposition'] || ''
  const m = /filename="?([^";]+)"?/i.exec(cd)
  const name = m?.[1] ? decodeURIComponent(m[1]) : 'export.csv'
  const href = URL.createObjectURL(res.data as Blob)
  const a = document.createElement('a')
  a.href = href
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}

export default http
