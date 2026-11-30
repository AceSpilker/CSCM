import http, { download } from './request'

export const logsApi = {
  operations: (params?: Record<string, unknown>) => http.get('/api/v1/logs/operations/', { params }),
  exportOperations: (params?: Record<string, unknown>) => download('/api/v1/logs/operations/export/', params),

  login: (params?: Record<string, unknown>) => http.get('/api/v1/logs/login/', { params }),
  exportLogin: (params?: Record<string, unknown>) => download('/api/v1/logs/login/export/', params),

  tasks: (params?: Record<string, unknown>) => http.get('/api/v1/logs/tasks/', { params }),
  taskLogs: (taskId: number) => http.get(`/api/v1/logs/tasks/${taskId}/logs/`),
  cleanTaskLogs: (days: number) => http.post('/api/v1/logs/tasks/clean/', { days }),

  deployments: (params?: Record<string, unknown>) => http.get('/api/v1/logs/deployments/', { params }),
  deploymentDetail: (id: number) => http.get(`/api/v1/logs/deployments/${id}/`),
  exportDeployments: (params?: Record<string, unknown>) => download('/api/v1/logs/deployments/export/', params),
}
