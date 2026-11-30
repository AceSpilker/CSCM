/** 原型图标名全集（与 assets/icons.svg 一一对应）；菜单图标选择器与校验共用。 */
export const ICON_NAMES = [
  'dashboard', 'server', 'globe', 'cloud', 'shield', 'shield-check', 'lock', 'key', 'list-checks', 'activity',
  'file-text', 'terminal', 'settings', 'users', 'id-card', 'sitemap', 'bell', 'message', 'search', 'plus',
  'refresh', 'chevron-down', 'chevron-right', 'chevron-left', 'arrow-right', 'arrow-left', 'x', 'check',
  'x-circle', 'check-circle', 'alert-triangle', 'alert-circle', 'info', 'clock', 'send', 'layers', 'hard-drive',
  'box', 'zap', 'calendar', 'mail', 'link', 'external', 'more', 'edit', 'trash', 'play', 'pause', 'rollback',
  'eye', 'copy', 'logout', 'panel-left', 'hash', 'trending-up', 'trending-down', 'filter', 'sliders', 'plug',
  'gauge', 'award', 'history', 'database', 'help', 'target', 'inbox', 'upload', 'download', 'log-out',
] as const

export type IconName = (typeof ICON_NAMES)[number]

/** 菜单图标候选（权限管理页图标选择器按此分组展示）。 */
export const MENU_ICONS: { group: string; names: string[] }[] = [
  { group: '概览', names: ['dashboard', 'activity', 'gauge', 'list-checks', 'layers'] },
  { group: '资源', names: ['server', 'globe', 'cloud', 'plug', 'link', 'box', 'hard-drive'] },
  { group: '证书', names: ['shield', 'shield-check', 'award', 'lock', 'key', 'upload', 'download', 'refresh', 'calendar'] },
  { group: '监控', names: ['bell', 'clock', 'alert-triangle', 'check-circle', 'zap', 'target'] },
  { group: '日志', names: ['file-text', 'terminal', 'history', 'database', 'mail'] },
  { group: '系统', names: ['settings', 'users', 'id-card', 'sitemap', 'message', 'sliders'] },
]
