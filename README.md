# CSCM · 多服务器 SSL/TLS 证书集中管理平台

全新自研的证书集中管理平台：一台中央服务器统一完成 Let's Encrypt 证书申请（DNS-01）、自动续期、分发部署与监控告警；业务服务器只接收证书文件并运行 Nginx。后端 Django 5 + DRF + Celery、前端 Vue 3 + Element Plus，均为本项目原创代码（不依赖任何脚手架），实现遵循 docs/ 设计文档中心的约定（统一响应体、六基础字段、RBAC 权限串、三队列 Celery 等）。

当前仓库处于 **设计阶段**：包含详细系统设计文档与高保真前端原型，业务代码尚未落地（实施计划见文档中心《实施计划与待确认》）。

## 目录

```
CSCM/
├── docs/           # 设计文档中心（13 篇，doc-center 规范）
├── prototype/      # 高保真原型（纯静态，hash 路由，无构建步骤）
├── code/backend/   # 后端（Django 5 + DRF + Celery；开发端口 8010）
├── code/frontend/  # 前端（Vue 3 + Vite + Element Plus；开发端口 3007）
└── .gitignore
```

## 本地预览

在项目根目录启动一个静态服务器（任选端口，文档内链接以 8932 为例）：

```bash
python3 -m http.server 8932 --bind 127.0.0.1
```

- 设计文档中心：<http://127.0.0.1:8932/docs/>（建议按左侧顺序阅读）
- 高保真原型：<http://127.0.0.1:8932/prototype/>（演示账号任意输入即可进入；数据为虚构，时间固定在 2026-11-30）
- 系统前端（开发）：<http://127.0.0.1:3007/>（`cd code/frontend && npm run dev`；种子账号 admin / Basic@2026）
- 系统后端（开发）：<http://127.0.0.1:8010/readyz>（`cd code/backend && .venv/bin/python manage.py runserver 127.0.0.1:8010`）
- Celery（异步任务与 Beat 计划；开发可选，不启动时任务保持 QUEUED）：

  ```bash
  cd code/backend
  .venv/bin/celery -A config worker -Q default,heavy,io -l info
  .venv/bin/celery -A config beat -l info
  ```

- 凭证加密主密钥：`cd code/backend && .venv/bin/python manage.py generate_master_key`（0600，须离线备份）

## 设计文档一览

| 分节 | 文档 |
| --- | --- |
| 总体设计 | 项目概览与设计决策 · 总体架构 · 功能模块与页面设计 · 核心流程与状态机 |
| 详细设计 | 后端设计 · 数据库设计（规范与业务表 / 任务、监控、系统表）· API 接口 · 安全设计 · 前端设计 |
| 实施与运维 | 开发环境（NAS）· 部署方案 · 实施计划与待确认 |

## 开发 / 测试环境

数据库与 Redis 按要求连接局域网 NAS 上的共享实例，已认领的资源：

| 资源 | 取值 |
| --- | --- |
| MySQL | `192.168.5.88:3306` · 库 `cscm_dev` · 账号 `cscm`（另含测试库 `test_cscm_dev`） |
| Redis | `192.168.5.88:6379` · **DB 9** · 键前缀 `cscm:` |

凭据只保存在本机 `.env` 与 NAS 文档中心，不写入本仓库。认领记录见 NAS 文档中心的《MySQL 服务》《Redis 服务》《项目资源隔离规划》三页。

开始开发前：

```bash
cp .env.example .env     # 填入密码后即可接入 NAS
```

## 约定

- 遵循原方案 §22：按文档实现、不做纯静态假页面；MySQL 唯一数据库；异步任务用 Celery；接口做权限校验；敏感凭证加密存储。
- 遵循原方案 §22.3 安全红线（详见《安全设计》的红线对照表）：不擅自用真实业务域名签发证书、不关闭 SSH Host Key 校验、不在日志中输出敏感凭证、不在 Web API 中执行任意远程命令、失败任务不无限重试、生产操作须经授权。
- 开发阶段的 ACME 一律使用 Staging 环境。
- 所有表统一 `id` 自增主键 + 六个基础字段（`del_flag` 逻辑删除、`create_by`、`create_time`、`update_by`、`update_time`），业务编号与主键分离，业务数据一律逻辑删除（见《数据库设计》建表规范）。
- 前端布局遵循《前端设计 · 布局约束》：全站 CSS Grid，每个菜单页的主区铺满右侧空间、不出现整体垂直滚动，只在表格区 / 列表 / 日志 / 卡片体内局部滚动。原型已按此约束重构并通过 1440 / 1366 / 1280 三档宽度回归。
