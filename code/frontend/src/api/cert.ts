import http from './request'

export const certApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/certificates/', { params }),
  detail: (id: number) => http.get(`/api/v1/certificates/${id}/`),
  precheck: (data: { domains: string[]; serverId: number; dnsProviderId: number; environment: string }) =>
    http.post('/api/v1/certificates/precheck/', data),
  apply: (data: Record<string, unknown>) => http.post('/api/v1/certificates/apply/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/certificates/${id}/`, data),
  archive: (id: number) => http.post(`/api/v1/certificates/${id}/archive/`, { confirm: true }),
  /** 逻辑删除：仅已归档证书（后端 3014 / 3006 兜底） */
  remove: (id: number) => http.delete(`/api/v1/certificates/${id}/`, { data: { confirm: true } }),
  renew: (id: number, force = false) => http.post(`/api/v1/certificates/${id}/renew/`, { force, confirm: force }),
  deploy: (id: number, extra: Record<string, unknown> = {}) => http.post(`/api/v1/certificates/${id}/deploy/`, { confirm: true, ...extra }),
  /** 只下载 fullchain.pem（私钥不提供任何下载 / 查看接口） */
  downloadUrl: (id: number) => `/api/v1/certificates/${id}/download/`,
  check: (id: number) => http.post(`/api/v1/certificates/${id}/check/`, {}),
  httpsCheck: (id: number) => http.post(`/api/v1/certificates/${id}/https_check/`, {}),
  related: (id: number) => http.get(`/api/v1/certificates/${id}/related/`),
}
