"""列表页公共辅助（docs/modules.html 列表页模板）：标签页计数、CSV 导出。"""
import csv
import io

from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone



def tab_counts(qs, field: str, keys) -> dict:
    """标签页计数（原型 P.listPage liveRows：按状态分组计数，不受搜索与当前标签影响）。"""
    rows = qs.values(field).annotate(n=Count("id"))
    got = {r[field]: r["n"] for r in rows}
    out = {k: int(got.get(k, 0)) for k in keys}
    out["ALL"] = sum(out.values())
    return out


EXPORT_MAX_ROWS = 10000


def csv_response(filename: str, headers: list[str], rows) -> HttpResponse:
    """同步 CSV 导出（UTF-8 BOM，Excel 可直接打开）；上限 EXPORT_MAX_ROWS 行，超出截断并在首行注明。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(headers)
    n = 0
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
        n += 1
        if n >= EXPORT_MAX_ROWS:
            break
    if n >= EXPORT_MAX_ROWS:
        w.writerow([f"…结果超过 {EXPORT_MAX_ROWS} 行，已截断，请缩小筛选范围"])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    resp["Content-Disposition"] = f'attachment; filename="{filename}-{stamp}.csv"'
    return resp


def require_confirm(body) -> None:
    """高风险操作必须带 confirm:true（docs/api.html 3009 COMMON.CONFIRM_REQUIRED）。
    只影响"是否已弹确认框"，不替代权限校验；前端在二次确认弹窗通过后才携带该参数。"""
    from apps.cscm.errors import CONFIRM_REQUIRED, err

    if not (body or {}).get("confirm"):
        raise err(*CONFIRM_REQUIRED)
