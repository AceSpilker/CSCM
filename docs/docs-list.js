// ============================================================
// 文档清单：左侧一级菜单按此数组顺序展示
//   file    : 与本文件同目录的 html 文件名（可含子目录，如 archive/x.html）
//   title   : 菜单显示名（选填，默认取文件名去掉扩展名）
//   section : 分节标题（选填，遇到即开启一个新分组区）
// ============================================================
window.DOCS = [
  { section: '总体设计' },
  { file: 'overview.html',         title: '项目概览与设计决策' },
  { file: 'architecture.html',     title: '总体架构' },
  { file: 'modules.html',          title: '功能模块与页面设计' },
  { file: 'workflows.html',        title: '核心流程与状态机' },

  { section: '详细设计' },
  { file: 'backend.html',          title: '后端设计' },
  { file: 'database.html',         title: '数据库设计 · 规范与业务表' },
  { file: 'database-ops.html',     title: '数据库设计 · 任务 / 监控 / 系统表' },
  { file: 'api.html',              title: 'API 接口' },
  { file: 'security.html',         title: '安全设计' },
  { file: 'frontend.html',         title: '前端设计' },

  { section: '实施与运维' },
  { file: 'dev-environment.html',  title: '开发环境（NAS）' },
  { file: 'deployment.html',       title: '部署方案' },
  { file: 'plan.html',             title: '实施计划与待确认' },
];
