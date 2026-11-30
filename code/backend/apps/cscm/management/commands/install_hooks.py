"""把 Hook 脚本发布到 CSCM_HOOKS_DIR 并设置 0700（docs/backend.html install_hooks，部署时执行一次）。

生成：deploy-hook.sh（调用 manage.py certbot_deploy_hook）、dns-auth.py / dns-cleanup.py（调用 dns_*_hook）。
脚本通过当前 Django venv 的解释器路径回调平台代码（docs：Certbot 独立 venv，不与 Django 依赖混装）。
"""
import os
import stat
from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "发布 Certbot Deploy / DNS Hook 脚本到 CSCM_HOOKS_DIR"

    def handle(self, *args, **options):
        import sys

        from django.conf import settings

        python = sys.executable
        manage = Path(settings.BASE_DIR) / "manage.py"
        hooks_dir = Path(os.environ.get("CSCM_HOOKS_DIR", "./var/hooks"))
        if not hooks_dir.is_absolute():
            hooks_dir = Path(settings.BASE_DIR) / hooks_dir
        hooks_dir.mkdir(parents=True, exist_ok=True)
        files = {
            "deploy-hook.sh": f"""#!/bin/sh
# 由 CSCM install_hooks 生成：Certbot --deploy-hook 回调平台（勿手改）
exec "{python}" "{manage}" certbot_deploy_hook --lineage "$RENEWED_LINEAGE"
""",
            "dns-auth.py": f"""#!{python}
# 由 CSCM install_hooks 生成：Certbot --manual-auth-hook（策略 B：内置适配器）
import sys
from pathlib import Path
sys.path.insert(0, r"{settings.BASE_DIR}")
import django  # noqa: E402
import os  # noqa: E402
os.environ.setdefault("DJANGO_SETTINGS_MODULE", r"{os.environ.get('DJANGO_SETTINGS_MODULE', 'config.settings.dev')}")
django.setup()
from django.core.management import call_command  # noqa: E402
call_command("dns_auth_hook")
""",
            "dns-cleanup.py": f"""#!{python}
# 由 CSCM install_hooks 生成：Certbot --manual-cleanup-hook（策略 B：内置适配器）
import sys
sys.path.insert(0, r"{settings.BASE_DIR}")
import django  # noqa: E402
import os  # noqa: E402
os.environ.setdefault("DJANGO_SETTINGS_MODULE", r"{os.environ.get('DJANGO_SETTINGS_MODULE', 'config.settings.dev')}")
django.setup()
from django.core.management import call_command  # noqa: E402
call_command("dns_cleanup_hook")
""",
        }
        for name, content in files.items():
            p = hooks_dir / name
            p.write_text(content, encoding="utf-8")
            p.chmod(stat.S_IRWXU)      # 0700
            self.stdout.write(self.style.SUCCESS(f"已发布 {p}"))
