#!/usr/bin/env bash
# 本机构建镜像并导出 tar（x86_64，供 NAS docker load）
# 用法：cd /Users/mrlin/ZCodeProject/CSCM && bash deploy/build-images.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PLATFORM=linux/amd64
OUT=deploy/out
mkdir -p "$OUT"

echo "== build backend (amd64, 含 certbot venv) =="
docker build --platform $PLATFORM -f deploy/backend.Dockerfile -t cscm-backend:latest code/backend

echo "== build frontend (amd64) =="
docker build --platform $PLATFORM -f deploy/frontend.Dockerfile -t cscm-frontend:latest .

echo "== save tars =="
docker save cscm-backend:latest | gzip > "$OUT/cscm-backend-amd64.tar.gz"
docker save cscm-frontend:latest | gzip > "$OUT/cscm-frontend-amd64.tar.gz"
ls -lh "$OUT"
echo "== done =="
