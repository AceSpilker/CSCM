import http from './request'

export const monitorApi = {
  dashboard: () => http.get('/api/v1/dashboard/'),
  expiry: () => http.get('/api/v1/monitor/expiry/'),
  scanExpiry: () => http.post('/api/v1/monitor/expiry/scan/', {}),
  httpsList: (params?: Record<string, unknown>) => http.get('/api/v1/monitor/https/', { params }),
  httpsCheck: () => http.post('/api/v1/monitor/https/check/', {}),
  alerts: (params?: Record<string, unknown>) => http.get('/api/v1/alerts/', { params }),
  alertAck: (id: number, action = 'ack') => http.post(`/api/v1/alerts/${id}/ack/`, { action }),
  alertSilence: (id: number, minutes = 240) => http.post(`/api/v1/alerts/${id}/silence/`, { minutes }),
}
