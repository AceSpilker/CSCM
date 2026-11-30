import http from './request'

export const taskApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/tasks/', { params }),
  detail: (id: number, logsAfter = -1) => http.get(`/api/v1/tasks/${id}/`, { params: { logs_after: logsAfter } }),
  retry: (id: number) => http.post(`/api/v1/tasks/${id}/retry/`, {}),
  cancel: (id: number) => http.post(`/api/v1/tasks/${id}/cancel/`, {}),
  retryAll: () => http.post('/api/v1/tasks/retry_all/', {}),
}

export const deploymentApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/deployments/', { params }),
  detail: (id: number) => http.get(`/api/v1/deployments/${id}/`),
  rollback: (id: number) => http.post(`/api/v1/deployments/${id}/rollback/`, {}),
  deploy: (certId: number) => http.post(`/api/v1/certificates/${certId}/deploy/`, {}),
}

export const taskTypeName: Record<string, string> = {
  SERVER_CHECK: '服务器检测', NGINX_CHECK: 'Nginx 检测', DNS_CHECK: 'DNS 解析检测',
  CERT_ISSUE: '证书申请', CERT_RENEW: '证书续期', CERT_DEPLOY: '证书部署',
  CERT_ROLLBACK: '证书回滚', CERT_VERIFY: '证书有效性检测', HTTPS_CHECK: 'HTTPS 健康检查',
  NOTIFICATION: '通知发送',
}
export const taskStatusPill: Record<string, string> = {
  SUCCESS: 'pill-green', FAILED: 'pill-red', RUNNING: 'pill-blue', QUEUED: 'pill-blue',
  PENDING: 'pill-gray', RETRYING: 'pill-amber', CANCELLED: 'pill-gray', SKIPPED: 'pill-gray',
}
export const taskStatusText: Record<string, string> = {
  SUCCESS: '成功', FAILED: '失败', RUNNING: '执行中', QUEUED: '等待执行', PENDING: '等待中',
  RETRYING: '重试中', CANCELLED: '已取消', SKIPPED: '跳过',
}
export const deployStatusPill: Record<string, string> = {
  SUCCESS: 'pill-green', FAILED: 'pill-red', ROLLED_BACK: 'pill-amber', RUNNING: 'pill-blue', PENDING: 'pill-gray',
}
export const deployStatusText: Record<string, string> = {
  SUCCESS: '部署成功', FAILED: '部署失败', ROLLED_BACK: '已回滚', RUNNING: '部署中', PENDING: '等待中',
}
