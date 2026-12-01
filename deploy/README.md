# CSCM NAS 测试环境部署（192.168.5.88）

按 `docs/deployment.html` 的中央服务器拓扑部署到 NAS：nginx + backend(gunicorn) + worker-heavy/io/default + beat；
MySQL / Redis 直接使用 NAS 共享实例（不新增容器）。全新数据库 `cscm_test` + Redis DB 10（已确认空闲），初始化只含
`init_data` 基础数据与一个管理员账号 `admin`。

## 环境约定

| 项 | 值 |
|---|---|
| 访问地址 | http://192.168.5.88:8090 |
| 管理员 | `admin` / `Basic@2026`（`sys.user.initPassword`，首次登录后修改） |
| 数据库 | NAS MySQL `cscm_test`（与开发库 `cscm_dev` 分离，账号 `cscm` 由 root 授权） |
| Redis | NAS Redis **DB 10**（DB 9 为开发环境认领；DB 10 建库时已确认 0 键） |
| ACME | `staging`（测试环境一律 Staging，勿用真实业务域名） |
| 端口 | 宿主 8090 → nginx:80（8080 已被其它项目占用） |
| 卷 | `cscm_keys`（主密钥）、`cscm_certbot`（lineage/hooks）、`cscm_backup`（每日备份） |

## 流程

```
Mac（本机）                         NAS（192.168.5.88）
bash deploy/build-images.sh    →   scp deploy/ → NAS
                                   scp deploy/out/*.tar.gz → NAS:<dir>/out/
                                   cd <dir>/deploy
                                   export CSCM_MYSQL_PASSWORD='***'
                                   sudo bash nas-install.sh --mysql-root-password '***'
```

`nas-install.sh` 依次完成：建库授权 → docker load → 生成 `.env`（0600，SECRET_KEY 随机）→ 起 backend →
`generate_master_key` → `migrate` → `init_data` → `install_hooks` → 起全部服务 → `readyz` / 首页 / 验证码接口验证。

## 常用运维（NAS 上 deploy/ 目录内）

```bash
docker compose ps                       # 服务状态
docker compose logs -f backend          # 日志
docker compose exec backend python manage.py check_secrets   # 主密钥与密文自检
docker compose restart backend          # 修改 .env 后重启（beat 最后重启）
docker compose down                     # 停止（数据卷保留）
```

## 说明与边界

- 镜像按 `linux/amd64` 构建（buildx qemu）；`config/__init__.py` 未装 mysqlclient 时自动回退 pymysql（纯 Python，测试环境够用；正式生产建议切 mysqlclient）。
- `cscm_test` 与 `cscm_dev` 互不影响；删除测试环境 = `docker compose down -v` + `DROP DATABASE cscm_test;`（不影响开发库）。
- Redis DB 10 与开发 DB 9 通过 DB 编号隔离，前缀同为 `cscm:`；Redis `maxmemory allkeys-lru` 的丢消息风险由 `tasks.reconcile` 补偿（docs/dev-environment.html）。
- 主密钥生成后请离线备份一份（`docker compose cp backend:/etc/cscm/keys/master.key ./master.key.bak`，妥善保管）。
