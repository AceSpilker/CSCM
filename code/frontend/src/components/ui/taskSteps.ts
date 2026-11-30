/* 任务步骤定义（prototype STEP_DEFS / P.DEPLOY_STEPS）：任务详情页、任务日志抽屉、部署抽屉共用 */

export type StepStatus = 'ok' | 'fail' | 'run' | 'wait'
export interface StepRow { label: string; status: StepStatus; meta: string; output?: string }

export const DEPLOY_STEPS = ['建立 SSH 连接', '上传临时证书文件', 'SHA-256 完整性校验', '证书与私钥匹配检查', '设置权限（644 / 600）', '创建新版本目录 releases/', '切换 current 软链', 'nginx -t 配置检查', 'nginx -s reload', 'HTTPS 健康检查']

export const STEP_DEFS: Record<string, string[]> = {
  CERT_DEPLOY: DEPLOY_STEPS,
  CERT_ISSUE: ['预检：域名 / 重复覆盖 / DNS 凭证 / ACME 账户', '创建 ACME 订单与密钥', '添加 _acme-challenge TXT 记录', '等待 DNS 传播并完成验证', "Let's Encrypt 签发证书", '解析证书元数据并入库', '创建证书部署任务'],
  CERT_RENEW: ['certbot renew 判断是否进入续期窗口', 'DNS-01 验证（TXT 记录）', '签发新证书', '触发 Deploy Hook', '创建证书部署任务'],
  SERVER_CHECK: ['建立 SSH 连接并校验 Host Key', '检测 Nginx 运行状态', '检查磁盘空间', '检查证书部署目录权限'],
  DNS_CHECK: ['读取域名列表', '查询 A / CNAME 解析记录', '比对解析地址与所属服务器', '检查 _acme-challenge 残留记录', '校验 DNS 服务商凭证'],
  CERT_VERIFY: ['读取 Certbot lineage', '解析证书（序列号 / 指纹 / 有效期）', '校验证书链', '证书与私钥匹配', '比对线上指纹'],
  HTTPS_CHECK: ['遍历已部署证书', 'TLS 握手（SNI）', '读取线上证书', '指纹比对', '记录检测结果'],
  NGINX_CHECK: ['建立 SSH 连接', 'nginx -t', '检查证书文件引用'],
  CERT_ROLLBACK: ['定位目标版本目录', '切换 current 软链', 'nginx -t', 'nginx -s reload', 'HTTPS 健康检查'],
  NOTIFICATION: ['渲染告警内容', '企业微信机器人', '邮件通知', '站内通知'],
}

/** 部署步骤记录 step_code → 展示名（与后端 services/deploy.py 的 11 步一致） */
export const STEP_LABEL: Record<string, string> = {
  CONNECT: '建立 SSH 连接', UPLOAD: '上传临时证书文件', VERIFY_CHECKSUM: 'SHA-256 完整性校验', CHECK_PAIR: '证书与私钥匹配检查',
  SET_PERMS: '设置权限（644 / 600）', CREATE_RELEASE: '创建新版本目录 releases/', SWITCH_CURRENT: '切换 current 软链',
  NGINX_TEST: 'nginx -t 配置检查', RELOAD: 'nginx -s reload', HEALTH_CHECK: 'HTTPS 健康检查', ROLLBACK: '回滚上一版本',
}

export const STEP_ICON: Record<StepStatus, string> = { ok: 'check-circle', fail: 'x-circle', run: 'refresh', wait: 'clock' }

/** 真实部署步骤记录（SUCCESS / FAILED / RUNNING / SKIPPED）→ 展示行 */
export function depStepsOf(rows: any[] | undefined | null): StepRow[] {
  return (rows || []).map((s) => ({
    label: STEP_LABEL[s.code] || s.code,
    status: s.status === 'SUCCESS' ? 'ok' : s.status === 'FAILED' ? 'fail' : s.status === 'RUNNING' ? 'run' : 'wait',
    meta: s.status === 'SUCCESS' ? `${s.durationMs ?? 0} ms` : s.status === 'FAILED' ? '失败' : s.status === 'RUNNING' ? '执行中…' : '未执行',
    output: s.output,
  }))
}

/** 非部署任务：按日志推进量推断；终态按任务结果标注 */
export function inferSteps(taskType: string, taskStatus: string, progress: number, logCount: number): StepRow[] {
  const labels = STEP_DEFS[taskType] || ['执行任务']
  const progressed = Math.min(Math.max(logCount - 1, 0), labels.length - 1)
  return labels.map((label, i) => {
    const status: StepStatus = taskStatus === 'SUCCESS' || taskStatus === 'SKIPPED' ? 'ok'
      : taskStatus === 'FAILED' ? (i < progressed ? 'ok' : i === progressed ? 'fail' : 'wait')
        : taskStatus === 'RUNNING' ? (i < progressed ? 'ok' : i === progressed ? 'run' : 'wait') : 'wait'
    return { label, status, meta: status === 'ok' ? '完成' : status === 'fail' ? '失败' : status === 'run' ? `执行中 · ${progress}%` : '未执行', output: '' }
  })
}

/** 进度弹窗失败步骤定位（StepProgress.failAt）：取任务日志中第一条 ERROR（其次为含失败字样的 WARN），
 *  有 step 码且提供了映射时按映射定位，否则按该条日志在全部日志中的位置比例推断，避免一律标在固定步骤上。 */
export function failIndexOf(steps: string[], logs: any[] | undefined | null, stepMap?: Record<string, number>): number {
  const n = steps.length
  if (!n) return 0
  if (!logs?.length) return 0
  const idx = logs.findIndex((l) => l.level === 'ERROR')
  const warnIdx = logs.findIndex((l) => l.level === 'WARN' && /失败|不一致|不匹配|异常|无法/.test(l.message || ''))
  const hit = idx >= 0 ? idx : warnIdx
  if (hit < 0) return n - 1
  const code = logs[hit].step
  if (stepMap && code && stepMap[code] != null) return Math.min(stepMap[code], n - 1)
  return Math.min(n - 1, Math.floor((hit / logs.length) * n))
}

/** 后端日志 step 码 → 检测流程展示步骤下标（与 jobs.py 中 append_log(step=...) 对应） */
export const VERIFY_STEP_INDEX: Record<string, number> = { LINEAGE: 0, PARSE: 0, FINGERPRINT: 1, VALIDITY: 2, PAIR: 3, REMOTE: 4, HTTPS: 5 }
export const DNS_STEP_INDEX: Record<string, number> = { PRECHECK: 0, RESOLVE: 1, CREDENTIAL: 4 }
