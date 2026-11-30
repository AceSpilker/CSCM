import http from './request'

export const serverApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/servers/', { params }),
  detail: (id: number) => http.get(`/api/v1/servers/${id}/`),
  create: (data: Record<string, unknown>) => http.post('/api/v1/servers/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/servers/${id}/`, data),
  remove: (id: number) => http.delete(`/api/v1/servers/${id}/`, { data: { confirm: true } }),
  test: (id: number) => http.post(`/api/v1/servers/${id}/test/`, {}),
  check: (id: number) => http.post(`/api/v1/servers/${id}/check/`, {}),
  nginxCheck: (id: number) => http.post(`/api/v1/servers/${id}/nginx_check/`, {}),
  toggle: (id: number) => http.post(`/api/v1/servers/${id}/toggle/`, { confirm: true }),
  related: (id: number) => http.get(`/api/v1/servers/${id}/related/`),
  fetchHostKey: (host: string, sshPort: number) => http.post('/api/v1/servers/fetch_host_key/', { host, sshPort }),
}

export const credentialApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/credentials/', { params }),
  create: (data: Record<string, unknown>) => http.post('/api/v1/credentials/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/credentials/${id}/`, data),
  remove: (id: number) => http.delete(`/api/v1/credentials/${id}/`),
}

export const domainApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/domains/', { params }),
  create: (data: Record<string, unknown>) => http.post('/api/v1/domains/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/domains/${id}/`, data),
  remove: (id: number) => http.delete(`/api/v1/domains/${id}/`),
  check: (id: number) => http.post(`/api/v1/domains/${id}/check/`, {}),
}

export const providerApi = {
  list: (params?: Record<string, unknown>) => http.get('/api/v1/dns-providers/', { params }),
  create: (data: Record<string, unknown>) => http.post('/api/v1/dns-providers/', data),
  update: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/dns-providers/${id}/`, data),
  remove: (id: number) => http.delete(`/api/v1/dns-providers/${id}/`, { data: { confirm: true } }),
  types: () => http.get('/api/v1/dns-providers/types/'),
  testDomain: (id: number, domain: string) => http.post(`/api/v1/dns-providers/${id}/test-domain/`, { domain }),
  test: (id: number) => http.post(`/api/v1/dns-providers/${id}/test/`, {}),
  rotate: (id: number, credential: Record<string, unknown>, credentialExpiresAt?: string | null) => http.post(`/api/v1/dns-providers/${id}/rotate/`, { credential, credentialExpiresAt: credentialExpiresAt ?? undefined, confirm: true }),
}

/** 202 受理提示（docs：立即提示任务已创建，可跳转任务详情） */
export function notifyTask(res: any) {
  return res
}
