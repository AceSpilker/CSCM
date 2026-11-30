import http from './request'

export const notifyApi = {
  channels: () => http.get('/api/v1/notification-channels/'),
  createChannel: (data: Record<string, unknown>) => http.post('/api/v1/notification-channels/', data),
  updateChannel: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/notification-channels/${id}/`, data),
  removeChannel: (id: number) => http.delete(`/api/v1/notification-channels/${id}/`),
  testChannel: (id: number) => http.post(`/api/v1/notification-channels/${id}/test/`, {}),
  toggleChannel: (id: number, enabled: boolean) => http.put(`/api/v1/notification-channels/${id}/`, { enabled }),
  /** 发送每日告警汇总（NOTIFICATION 异步任务） */
  digest: () => http.post('/api/v1/notification-channels/digest/', {}),
}
