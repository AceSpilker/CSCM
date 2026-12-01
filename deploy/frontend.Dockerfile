# CSCM 前端（dist 由 nginx 托管，docs/deployment.html frontend 组件）
# 上下文 = 仓库根：docker build --platform linux/amd64 -f deploy/frontend.Dockerfile -t cscm-frontend:latest .
FROM --platform=$BUILDPLATFORM node:24-alpine AS build
WORKDIR /src
COPY code/frontend/package.json code/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY code/frontend/ .
RUN npm run build

FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 80
