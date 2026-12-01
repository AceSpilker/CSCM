#!/usr/bin/env python3
"""CSCM 部署冒烟测试（对 nginx 入口做真实登录与数据清点）。

用法（本机或 NAS 均可，需安装 redis 库：uv run --with redis python deploy/smoke-api.py）：
  CSCM_BASE=http://192.168.5.88:8090 \\
  CSCM_REDIS='redis://:***@192.168.5.88:6379/10' \\
  CSCM_ADMIN_USER=admin CSCM_ADMIN_PASSWORD='***' \\
  python deploy/smoke-api.py

验证码答案从部署环境的 Redis 读取（登录验证码答案存 cscm:auth:captcha:{key}，Django pickle 序列化），
因此不依赖图像识别；全新库应输出 SMOKE_OK（服务器 / 域名 / 证书 / 任务均为 0，管理员可登录）。
"""
import json
import os
import pickle
import sys
import urllib.request

import redis

BASE = os.environ.get("CSCM_BASE", "http://192.168.5.88:8090")
REDIS_URL = os.environ.get("CSCM_REDIS", "")
USER = os.environ.get("CSCM_ADMIN_USER", "admin")
PASSWORD = os.environ.get("CSCM_ADMIN_PASSWORD", "")
assert REDIS_URL and PASSWORD, "请设置 CSCM_REDIS 与 CSCM_ADMIN_PASSWORD"


def api(path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None, headers=headers)
    return json.load(urllib.request.urlopen(req, timeout=15))


cap = api("/api/v1/auth/captcha/")["data"]
key = cap["key"]
r = redis.Redis.from_url(REDIS_URL, socket_timeout=5)
keys = r.keys(f"*captcha:{key}")
code = pickle.loads(r.get(keys[0])) if keys else ""
assert code, "无法从 Redis 读取验证码答案（检查 CSCM_REDIS 指向部署所用 DB）"

resp = api("/api/v1/auth/login/", {"userName": USER, "password": PASSWORD, "captchaKey": key, "captchaCode": code, "remember": True})
assert resp["code"] == 0, f"登录失败：{resp}"
print("登录 OK：", resp["data"]["user"].get("nickname") or resp["data"]["user"].get("username"))
token = resp["data"]["token"]

dash = api("/api/v1/dashboard/", token=token)["data"]
tasks = api("/api/v1/tasks/?page_size=5", token=token)["data"]
me = api("/api/v1/auth/me/", token=token)["data"]
print(f"服务器 {dash['servers']['total']} · 域名 {dash['domains']} · 证书 {dash['certs']['total']} · "
      f"失败任务 {dash['failedTasks']} · 未处理告警 {dash['openAlerts']} · 任务总数 {tasks['total']} · "
      f"权限 {len(me.get('permissions', []))} · 菜单 {len(me.get('menus', []))}")
fresh = dash["servers"]["total"] == 0 and dash["domains"] == 0 and dash["certs"]["total"] == 0 and tasks["total"] == 0
print("SMOKE_OK" if fresh else "DATA_NOT_FRESH（库里已有业务数据）")
sys.exit(0 if fresh else 1)
