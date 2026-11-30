/**
 * 状态映射（与 prototype P.M / P.TTYPE 完全一致）：[pill 色, 文案]。
 * 所有页面的状态胶囊、任务类型徽章统一从这里取，保证文案与配色和原型一致。
 */
export type MapEntry = readonly [string, string]
export type StatusMap = Record<string, MapEntry>

export const M = {
  SSH: { ONLINE: ['green', '在线'], OFFLINE: ['red', '离线'], UNKNOWN: ['gray', '未知'] },
  NGINX: { RUNNING: ['green', '运行中'], STOPPED: ['red', '已停止'], UNKNOWN: ['gray', '未知'] },
  SRV: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'], ERROR: ['red', '异常'] },
  LEVEL: { NORMAL: ['green', '正常'], REMIND: ['amber', '提醒'], WARN: ['orange', '警告'], CRITICAL: ['red', '严重警告'], EXPIRED: ['rose', '已过期'], ERROR: ['violet', '异常'], PENDING: ['blue', '申请中'], ISSUING: ['blue', '申请中'] },
  TASK: { PENDING: ['gray', '等待执行'], QUEUED: ['blue', '已入队'], RUNNING: ['blue', '执行中'], SUCCESS: ['green', '成功'], FAILED: ['red', '失败'], RETRYING: ['amber', '等待重试'], CANCELLED: ['gray', '已取消'], SKIPPED: ['gray', '已跳过'] },
  DEPLOY: { SUCCESS: ['green', '部署成功'], FAILED: ['red', '部署失败'], ROLLED_BACK: ['amber', '已回滚'], RUNNING: ['blue', '部署中'], PENDING: ['gray', '等待'] },
  CHK: { PASS: ['green', '通过'], FAIL: ['red', '失败'], FAIL_: ['red', '失败'], WARN: ['amber', '警告'], SKIPPED: ['gray', '—'], PENDING: ['gray', '—'], '-': ['gray', '—'] },
  DNS: { OK: ['green', '解析正常'], WARN: ['amber', '异常'], PENDING: ['blue', '检测中'], CNAME: ['cyan', 'CNAME'], FAIL: ['red', '解析失败'] },
  CRED: { VALID: ['green', '有效'], EXPIRED: ['red', '已过期'], UNKNOWN: ['gray', '未检测'] },
  PROV: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'], ERROR: ['red', '异常'], EXPIRED: ['red', '凭证过期'] },
  USER: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'] },
  ALERT: { OPEN: ['red', '未处理'], ACKNOWLEDGED: ['amber', '已确认'], ACK: ['amber', '已确认'], RESOLVED: ['green', '已恢复'] },
  SEV: { CRITICAL: ['red', '严重'], WARN: ['amber', '警告'], INFO: ['blue', '提示'] },
  RESULT: { SUCCESS: ['green', '成功'], FAILED: ['red', '失败'], CANCELLED: ['gray', '已取消'], WARN: ['amber', '部分异常'] },
  HTTP: { PASS: ['green', '正常'], WARN: ['amber', '警告'], FAIL: ['red', '失败'] },
  DIRPERM: { OK: ['green', '正常'], WARN: ['amber', '属主异常'], UNKNOWN: ['gray', '未知'] },
  ENV: { staging: ['blue', 'Staging'], production: ['rose', 'Production'] },
} as const

/** 任务类型 → [图标, 名称, 徽章底色]（prototype P.TTYPE） */
export const TTYPE: Record<string, readonly [string, string, string]> = {
  SERVER_CHECK: ['server', '服务器检测', 'blue'], DNS_CHECK: ['globe', 'DNS 解析检测', 'cyan'], CERT_ISSUE: ['award', '证书申请', 'violet'],
  CERT_RENEW: ['refresh', '证书续期', 'violet'], CERT_DEPLOY: ['send', '证书部署', 'green'], CERT_VERIFY: ['shield-check', '证书检测', 'blue'],
  NGINX_CHECK: ['layers', 'Nginx 检测', 'amber'], HTTPS_CHECK: ['gauge', 'HTTPS 检查', 'cyan'], CERT_ROLLBACK: ['rollback', '证书回滚', 'orange'], NOTIFICATION: ['message', '通知发送', 'pink'],
}
export const ttypeName = (t: string) => (TTYPE[t] || ['', t])[1]

/** 级别 / 状态取色（用于文字、进度条等非胶囊场景） */
export function tone(mapName: keyof typeof M, key: string): string {
  return (M[mapName] as Record<string, MapEntry>)[key]?.[0] || 'gray'
}
export const TONE_VAR: Record<string, string> = {
  green: 'var(--green)', red: 'var(--red)', amber: 'var(--amber)', orange: 'var(--orange)', rose: 'var(--rose)',
  violet: 'var(--violet)', blue: 'var(--p)', cyan: 'var(--cyan)', gray: 'var(--t4)', teal: 'var(--teal)', pink: 'var(--pink)',
}

/** DNS 服务商徽标（原型 D.providers：品牌色 / 缩写 / 名称 / 接入方式） */
export const PROVIDER_LOGO: Record<string, { color: string; short: string; label: string; plugin: string }> = {
  cloudflare: { color: '#f6821f', short: 'CF', label: 'Cloudflare', plugin: 'dns-cloudflare' },
  aliyun: { color: '#ff6a00', short: '阿里', label: '阿里云解析', plugin: 'Hook 模式' },
  dnspod: { color: '#1a6dff', short: 'DP', label: 'DNSPod / 腾讯云', plugin: 'Hook 模式' },
  huaweicloud: { color: '#c7000b', short: 'HW', label: '华为云 DNS', plugin: 'Hook 模式' },
  route53: { color: '#232f3e', short: 'R53', label: 'Amazon Route 53', plugin: 'dns-route53' },
  rfc2136: { color: '#5b6b7a', short: 'RFC', label: 'RFC 2136', plugin: 'dns-rfc2136' },
  google: { color: '#4285f4', short: 'GCP', label: 'Google Cloud DNS', plugin: 'dns-google' },
  digitalocean: { color: '#0080ff', short: 'DO', label: 'DigitalOcean', plugin: 'dns-digitalocean' },
  linode: { color: '#02b159', short: 'LI', label: 'Linode', plugin: 'dns-linode' },
}
export const providerLogoOf = (t: string) => PROVIDER_LOGO[t] || { color: '#596683', short: (t || 'DNS').slice(0, 2).toUpperCase(), label: t || 'DNS', plugin: '' }
