import http from './request'

export const opsApi = {
  renewal: () => http.get('/api/v1/renewal/'),
  saveRenewal: (updates: { configId: number; value: string }[]) => http.post('/api/v1/renewal/save/', updates),
  schedules: () => http.get('/api/v1/schedules/'),
  createSchedule: (data: Record<string, unknown>) => http.post('/api/v1/schedules/', data),
  removeSchedule: (id: number) => http.delete(`/api/v1/schedules/${id}/`),
  toggleSchedule: (id: number) => http.post(`/api/v1/schedules/${id}/toggle/`, {}),
  runSchedule: (id: number) => http.post(`/api/v1/schedules/${id}/run/`, {}),
  runScheduleByTask: (task: string) => http.post('/api/v1/schedules/run_by_task/', { task }),
}
