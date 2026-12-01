#!/usr/bin/env bash
# CSCM NAS 一键部署（在 NAS 上以有 docker 权限的用户执行）
# 前置：deploy/out/*.tar.gz 已拷到 NAS 的部署目录；deploy/ 整个目录已拷到 NAS。
# 用法：
#   sudo bash nas-install.sh --mysql-root-password 'xxxx'            # 用 root 建库
#   bash nas-install.sh                                              # 无 root 密码时，自动取 mysql 容器 env 里的 MYSQL_ROOT_PASSWORD
#   可选：--port 8090  --db cscm_test  --dir /vol1/1000/docker/cscm
set -euo pipefail
cd "$(dirname "$0")"

PORT=8090; DB=cscm_test; ROOT_PW=""
while [[ $# -gt 0 ]]; do case "$1" in
  --port) PORT="$2"; shift 2;;
  --db) DB="$2"; shift 2;;
  --mysql-root-password) ROOT_PW="$2"; shift 2;;
  *) echo "unknown arg $1"; exit 1;;
esac; done

echo "== 0. 前置检查 =="
docker ps >/dev/null
MYNET_NAME=$(docker ps --format '{{.Names}}' | grep -x 'mysql' || true)
[[ -n "$MYNET_NAME" ]] || { echo "未找到名为 mysql 的容器"; exit 1; }

echo "== 1. 创建独立数据库 $DB 并授权 cscm@% =="
if [[ -z "$ROOT_PW" ]]; then ROOT_PW=$(docker exec mysql printenv MYSQL_ROOT_PASSWORD 2>/dev/null || true); fi
[[ -n "$ROOT_PW" ]] || { echo "缺少 MySQL root 密码：请用 --mysql-root-password 传入"; exit 1; }
docker exec -i mysql mysql -uroot -p"$ROOT_PW" <<SQL
CREATE DATABASE IF NOT EXISTS \`$DB\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON \`$DB\`.* TO 'cscm'@'%';
FLUSH PRIVILEGES;
SQL
echo "数据库 $DB 就绪"

echo "== 2. 导入镜像 =="
ls out/*.tar.gz | while read -r t; do echo "load $t"; docker load < "$t"; done

echo "== 3. 生成 .env =="
MYSQL_PW="${CSCM_MYSQL_PASSWORD:?请先 export CSCM_MYSQL_PASSWORD=<cscm 账号密码>}"
SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))' 2>/dev/null || od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
cat > .env <<ENV
DJANGO_SETTINGS_MODULE=config.settings.prod
SECRET_KEY=$SECRET
DEBUG=false
ALLOWED_HOSTS=192.168.5.88,localhost,127.0.0.1
MYSQL_HOST=192.168.5.88
MYSQL_PORT=3306
MYSQL_DATABASE=$DB
MYSQL_USER=cscm
MYSQL_PASSWORD=$MYSQL_PW
REDIS_URL=redis://:$MYSQL_PW@192.168.5.88:6379/10
CSCM_REDIS_PREFIX=cscm:
CSCM_MASTER_KEY_FILE=/etc/cscm/keys/master.key
CSCM_BACKUP_DIR=/var/lib/cscm/backup
CSCM_CERTBOT_BIN=/opt/certbot/bin/certbot
CSCM_CERTBOT_CONFIG_DIR=/var/lib/cscm/letsencrypt/config
CSCM_CERTBOT_WORK_DIR=/var/lib/cscm/letsencrypt/work
CSCM_CERTBOT_LOGS_DIR=/var/lib/cscm/letsencrypt/logs
CSCM_HOOKS_DIR=/var/lib/cscm/letsencrypt/hooks
CSCM_ACME_ENV=staging
CSCM_ACME_EMAIL=admin@cscm.local
WS_ENABLED=false
CSCM_HTTP_PORT=$PORT
ENV
chmod 600 .env

echo "== 4. 启动 backend 并初始化 =="
docker compose up -d backend
for i in $(seq 1 60); do docker compose exec -T backend python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=2)" >/dev/null 2>&1 && break; sleep 2; done
docker compose exec -T backend python manage.py generate_master_key
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py init_data
docker compose exec -T backend python manage.py install_hooks

echo "== 5. 启动全部服务 =="
docker compose up -d
sleep 5
docker compose ps

echo "== 6. 验证 =="
docker compose exec -T backend python -c "import urllib.request,json;print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/readyz',timeout=10)))"
if command -v curl >/dev/null 2>&1; then
  curl -s -o /dev/null -w "http://192.168.5.88:$PORT -> %{http_code}\n" http://127.0.0.1:$PORT/
  curl -s http://127.0.0.1:$PORT/api/v1/auth/captcha/ -o /dev/null -w "captcha api -> %{http_code}\n" || true
else
  echo "(NAS 无 curl，跳过 HTTP 验证；可直接浏览器访问)"
fi

echo "== 完成：访问 http://192.168.5.88:$PORT  账号 admin / Basic@2026（首次登录后修改）=="
