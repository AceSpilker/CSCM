import http from './request'

export const certApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/certificates/', { params }),
  detail: (id: number) => http.get(`/api/v1/certificates/${id}/`),
  precheck: (data: { domains: string[]; serverId: number; dnsProviderId: number; environment: string }) =>
    http.post('/api/v1/certificates/precheck/', data),
  apply: (data: Record<string, unknown>) => http.post('/api/v1/certificates/apply/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/certificates/${id}/`, data),
  archive: (id: number) => http.post(`/api/v1/certificates/${id}/archive/`, {}),
  renew: (id: number, force = false) => http.post(`/api/v1/certificates/${id}/renew/`, { force }),
  deploy: (id: number) => http.post(`/api/v1/certificates/${id}/deploy/`, {}),
  check: (id: number) => http.post(`/api/v1/certificates/${id}/check/`, {}),
  httpsCheck: (id: number) => http.post(`/api/v1/certificates/${id}/https_check/`, {}),
  related: (id: number) => http.get(`/api/v1/certificates/${id}/related/`),
}
