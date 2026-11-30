"""Redis 分布式锁 / 信号量（docs/workflows 并发控制与幂等）。键前缀取 CSCM_REDIS_PREFIX（默认 cscm:）。

- Lock：单实例互斥（cscm:lock:cert:{id} 证书级、cscm:lock:certbot 全局串行）；
- Semaphore：计数信号量（cscm:sem:deploy 全局部署并发、cscm:lock:server-deploy:{id} 单服务器并发）。
锁键带 TTL（默认 30 分钟，兜底 Worker 崩溃后的自动释放）。Redis 不可用时退化为"不拦截"并记录警告：
任务投递阶段已校验 broker 连通（docs：3015 SYSTEM.REDIS_UNAVAILABLE 不产生孤儿任务）。
"""
import logging
import os
import time

logger = logging.getLogger("apps.common.locks")

PREFIX = os.environ.get("CSCM_REDIS_PREFIX", "cscm:")


class LockBusy(Exception):
    """拿不到锁：调用方应稍后重试而不是失败。"""

    def __init__(self, name: str, ttl: int = 30):
        super().__init__(f"lock busy: {name}")
        self.name, self.ttl = name, ttl


def _redis():
    try:
        from django_redis import get_redis_connection

        return get_redis_connection("default")
    except Exception:  # noqa: BLE001
        return None


def _cfg_int(key: str, default: int) -> int:
    try:
        from apps.system.models import Config

        v = Config.objects.filter(key=key).values_list("value", flat=True).first()
        return int(v) if v not in (None, "") else default
    except Exception:  # noqa: BLE001
        return default


class Lock:
    """SET NX EX 实现的互斥锁；token 防止释放他人的锁。"""

    def __init__(self, name: str, ttl: int = 1800):
        self.key, self.ttl, self.token = PREFIX + "lock:" + name, ttl, None
        self.r = _redis()

    def __enter__(self):
        if self.r is None:
            logger.warning("redis unavailable, lock %s degraded to no-op", self.key)
            return self
        token = f"{os.getpid()}-{time.time_ns()}"
        if not self.r.set(self.key, token, nx=True, ex=self.ttl):
            raise LockBusy(self.key, self.ttl)
        self.token = token
        return self

    def __exit__(self, *exc):
        if self.r is not None and self.token:
            try:
                # 仅释放自己的锁（Lua 保证原子）
                self.r.eval("if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
                            1, self.key, self.token)
            except Exception:  # noqa: BLE001
                pass
        return False


class Semaphore:
    """INCR / DECR 计数信号量；首次获取时设置 TTL，超限立即回退。"""

    def __init__(self, name: str, limit: int, ttl: int = 1800):
        self.key, self.limit, self.ttl = PREFIX + "sem:" + name, max(1, int(limit)), ttl
        self.r = _redis()
        self.acquired = False

    def __enter__(self):
        if self.r is None or self.limit <= 0:
            logger.warning("redis unavailable or limit=0, semaphore %s degraded to no-op", self.key)
            return self
        n = self.r.incr(self.key)
        if n == 1:
            self.r.expire(self.key, self.ttl)
        if n > self.limit:
            self.r.decr(self.key)
            raise LockBusy(self.key, self.ttl)
        self.acquired = True
        return self

    def __exit__(self, *exc):
        if self.r is not None and self.acquired:
            try:
                if self.r.decr(self.key) <= 0:
                    self.r.delete(self.key)
            except Exception:  # noqa: BLE001
                pass
        return False


def deploy_locks(cert_id: int, server_id: int):
    """部署任务的三层并发控制（docs/workflows 并发控制与幂等）：返回 (证书锁, 服务器信号量, 全局信号量)。"""
    return (Lock(f"cert:{cert_id}"),
            Semaphore(f"server-deploy:{server_id}", _cfg_int("cert.deploy.per_server", 1)),
            Semaphore("deploy", _cfg_int("cert.deploy.max_concurrent", 3)))


def certbot_lock():
    return Lock("certbot", ttl=3600)
