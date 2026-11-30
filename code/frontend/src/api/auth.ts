import http from './request'

export const authApi = {
  captcha: () => http.get('/api/v1/auth/captcha/'),
  login: (data: { userName: string; password: string; captchaKey: string; captchaCode: string }) =>
    http.post('/api/v1/auth/login/', data),
  logout: (refreshToken: string) => http.post('/api/v1/auth/logout/', { refreshToken }),
  me: () => http.get('/api/v1/auth/me/'),
  changePassword: (data: { oldPassword: string; newPassword: string }) =>
    http.put('/api/v1/auth/password/', data),
  /** 个人资料更新（昵称 / 邮箱 / 手机） */
  updateProfile: (data: Record<string, unknown>) => http.put('/api/v1/auth/profile/', data),
}

export const systemApi = {
  users: (params?: Record<string, unknown>) => http.get('/api/v1/system/users/', { params }),
  createUser: (data: Record<string, unknown>) => http.post('/api/v1/system/users/', data),
  updateUser: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/system/users/${id}/`, data),
  deleteUser: (id: number) => http.delete(`/api/v1/system/users/${id}/`),
  resetPassword: (id: number, data?: Record<string, unknown>) => http.post(`/api/v1/system/users/${id}/reset_password/`, data ?? {}),
  roles: () => http.get('/api/v1/system/roles/'),
  createRole: (data: Record<string, unknown>) => http.post('/api/v1/system/roles/', data),
  updateRole: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/system/roles/${id}/`, data),
  deleteRole: (id: number) => http.delete(`/api/v1/system/roles/${id}/`),
  menus: () => http.get('/api/v1/system/menus/'),
  createMenu: (data: Record<string, unknown>) => http.post('/api/v1/system/menus/', data),
  updateMenu: (id: number, data: Record<string, unknown>) => http.put(`/api/v1/system/menus/${id}/`, data),
  deleteMenu: (id: number) => http.delete(`/api/v1/system/menus/${id}/`),
  configs: () => http.get('/api/v1/system/configs/'),
  updateConfig: (id: number, value: string) => http.put(`/api/v1/system/configs/${id}/`, { value }),
  /** 从代码同步：扫描后端 rbac_permissions，返回未登记的权限串 */
  syncPermissions: () => http.get('/api/v1/system/menus/sync/'),
  /** 运行状态：Redis / Broker / worker / Beat / Certbot（侧边栏与仪表盘共用，60s 缓存） */
  status: () => http.get('/api/v1/system/status'),
}
