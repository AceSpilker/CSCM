import http from './request'

export const monitorApi = {
  dashboard: () => http.get('/api/v1/dashboard/'),
  expiry: () => http.get('/api/v1/monitor/expiry/'),
  scanExpiry: () => http.post('/api/v1/monitor/expiry/scan/', {}),
  httpsList: (params?: Record<string, unknown>) => http.get('/api/v1/monitor/https/', { params }),
  httpsCheck: () => http.post('/api/v1/monitor/https/check/', {}),
  httpsCheckOne: (id: number) => http.post(`/api/v1/monitor/https/${id}/check/`, {}),
  servers: () => http.get('/api/v1/monitor/servers/'),
  serversCheck: () => http.post('/api/v1/monitor/servers/check/', {}),
  alerts: (params?: Record<string, unknown>) => http.get('/api/v1/alerts/', { params }),
  alertAck: (id: number, action = 'ack') => http.post(`/api/v1/alerts/${id}/ack/`, { action }),
  alertSilence: (id: number, minutes = 240) => http.post(`/api/v1/alerts/${id}/silence/`, { minutes }),
  alertAckAll: () => http.post('/api/v1/alerts/ack_all/', {}),
}
