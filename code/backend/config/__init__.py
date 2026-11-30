"""包初始化：未装 mysqlclient 时自动回退 pymysql（dev 便利，行为一致）。"""
try:
    import MySQLdb  # noqa: F401  (mysqlclient)
except ImportError:
    try:
        import pymysql

        pymysql.install_as_MySQLdb()
    except ImportError:
        pass

from .celery import app as celery_app

__all__ = ("celery_app",)
