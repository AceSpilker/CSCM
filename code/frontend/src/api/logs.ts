import http from './request'

export const logsApi = {
  operations: (params?: Record<string, unknown>) => http.get('/api/v1/logs/operations/', { params }),
  login: (params?: Record<string, unknown>) => http.get('/api/v1/logs/login/', { params }),
  tasks: (params?: Record<string, unknown>) => http.get('/api/v1/logs/tasks/', { params }),
  taskLogs: (taskId: number) => http.get(`/api/v1/logs/tasks/${taskId}/logs/`),
  deployments: (params?: Record<string, unknown>) => http.get('/api/v1/deployments/', { params }),
  deploymentDetail: (id: number) => http.get(`/api/v1/deployments/${id}/`),
}
