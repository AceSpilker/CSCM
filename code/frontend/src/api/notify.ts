import http from './request'

export const notifyApi = {
  channels: () => http.get('/api/v1/channels/'),
  createChannel: (data: Record<string, unknown>) => http.post('/api/v1/channels/', data),
  updateChannel: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/channels/${id}/`, data),
  removeChannel: (id: number) => http.delete(`/api/v1/channels/${id}/`),
  testChannel: (id: number) => http.post(`/api/v1/channels/${id}/test/`, {}),
  toggleChannel: (id: number, enabled: boolean) => http.put(`/api/v1/channels/${id}/`, { enabled }),
/** 发送每日告警汇总（NOTIFICATION 异步任务） */
  digest: () => http.post('/api/v1/channels/digest/', {}),
  /** 告警路由规则（docs/api.html GET|PUT /channels/routing/）：{CRITICAL|WARN|INFO: [渠道类型]}，整体保存 */
  routing: () => http.get('/api/v1/channels/routing/'),
  saveRouting: (rules: Record<string, string[]>) => http.put('/api/v1/channels/routing/', { rules }),
}
