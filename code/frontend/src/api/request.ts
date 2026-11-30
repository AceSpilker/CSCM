import axios from 'axios'
import dayjs from 'dayjs'
import router from '@/router'
import { toast, toastLink } from '@/components/ui/feedback'

/** 统一请求层（docs/api.html）：{code,msgCode,data}；401 静默刷新重放；业务错误按 msgCode 提示。 */
const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/', timeout: 30000 })

declare module 'axios' {
  export interface AxiosRequestConfig {
    /** 静默请求：失败时不弹全局提示（轮询等由调用方自行呈现状态） */
    silent?: boolean
  }
}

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
    if (!res.config?.silent) bizToast(body, msg)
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
    if (!err.config?.silent) bizToast(body, msg)
    return Promise.reject(Object.assign(err, { body }))
  },
)

/** 业务码差异化提示（docs/frontend.html 状态与错误呈现）：
 *  3001 已有进行中的同类任务 → 提供"查看任务"链接；3008 Host Key 不匹配 → 严重样式常驻提示；
 *  3009 缺少二次确认 → 引导刷新后重试；3015 Redis 不可用 → 说明任务服务暂不可用，页面数据仍可查看 */
function bizToast(body: any, msg: string) {
  const code = body?.code
  if (code === 3001 && body?.data?.task_id) {
    const tid = body.data.task_id
    toastLink('warn', '已有进行中的同类任务', body.data.task_no ? `${body.data.task_no} 正在执行` : undefined, '查看任务', () => router.push(`/ops/tasks/${tid}`))
    return
  }
  if (code === 3008) {
    toast('error', 'Host Key 指纹不匹配，连接已被拒绝', '为防止中间人攻击已停止对该服务器的操作，请带外核实指纹后重新登记', 12000)
    return
  }
  if (code === 3015) {
    toast('warn', '任务服务暂不可用，请稍后重试', '页面数据仍可正常查看')
    return
  }
  if (code === 3009) {
    toast('warn', '该操作需要二次确认', '请刷新页面后重新操作并完成确认')
    return
  }
  toast.error(msg)
}

/** 后端错误文案：msg（缺省按 msgCode 取默认）+ 字段级错误明细（errors[].msg），让表单校验失败原因可见 */
function errText(body: any, fallback = ''): string {
  // axios 原生英文信息（Network Error / timeout）转成可读中文
  const NET: Record<string, string> = { 'Network Error': '网络连接失败，请检查网络后重试' }
  if (fallback && !body) {
    if (NET[fallback]) fallback = NET[fallback]
    else if (/timeout/i.test(fallback)) fallback = '请求超时，服务响应缓慢，请稍后重试'
  }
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
    'TASK.ALREADY_RUNNING': '已有进行中的同类任务',
    'TASK.NOT_RETRYABLE': '任务不可重试（仅失败 / 已取消的任务可重试）',
    'TASK.NOT_CANCELLABLE': '任务已开始执行，不能取消',
    'CERT.DOMAIN_ALREADY_COVERED': '域名已被另一张未归档证书覆盖',
    'CERT.HAS_ACTIVE_DEPLOYMENT': '证书存在生效中的部署，需先处理',
    'SERVER.HOST_KEY_MISMATCH': 'Host Key 指纹与登记值不一致，连接被拒绝',
    'COMMON.CONFIRM_REQUIRED': '该操作需要二次确认',
    'SERVER.HAS_RELATIONS': '对象仍存在关联资源，无法删除',
    'DNS.CREDENTIAL_INVALID': 'DNS 服务商凭证测试失败',
    'DNS.ZONE_NOT_MATCHED': '凭证账号下找不到该域名的解析 Zone',
    'DEPLOY.SERVER_OFFLINE': '目标服务器 SSH 不通，拒绝创建部署任务',
    'RESOURCE.STATUS_INVALID': '对象当前状态不允许该操作',
    'SYSTEM.REDIS_UNAVAILABLE': '任务服务暂不可用，请稍后重试',
    'SECURITY.SSRF_BLOCKED': '目标地址属于内网 / 回环，默认拒绝连接', 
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
