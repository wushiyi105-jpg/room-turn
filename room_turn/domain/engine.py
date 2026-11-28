"""客房交房状态：必要项、返工和入住紧迫度。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section

FMT = "%Y-%m-%d %H:%M"


def run(fields: dict[str, Any]) -> dict[str, Any]:
    rooms = rows(str(fields.get("rooms", "")), ("room", "checkout", "checkin", "items"), "房间")
    checks = rows(str(fields.get("checks", "")), ("room", "item", "result"), "检查")
    try:
        now = datetime.strptime(str(fields.get("now", "")).strip(), FMT)
    except ValueError:
        raise DomainError("当前时间格式应为 YYYY-MM-DD HH:MM")
    latest: dict[tuple[str, str], str] = {}
    for c in checks:
        latest[(c["room"], c["item"])] = c["result"].lower()
    out, blocked = [], []
    for r in rooms:
        try:
            checkin = datetime.strptime(r["checkin"], FMT)
        except ValueError:
            raise DomainError(f"入住时间格式错误：{r['room']}")
        items = [x.strip() for x in r["items"].split(";") if x.strip()]
        failed = [x for x in items if latest.get((r["room"], x)) != "pass"]
        minutes = int((checkin - now).total_seconds() // 60)
        can = not failed
        if failed:
            blocked.append(f"{r['room']}：{'、'.join(failed)} 未通过")
        out.append([r["room"], f"{minutes} 分钟", "可交房" if can else "不可交房", "、".join(failed) or "全部通过"])
    status = "partial" if blocked else "ok"
    summary = f"{len(blocked)} 间不可交房，{len(rooms) - len(blocked)} 间可交。"
    sections = [table_section("交房顺序", ["房间", "距入住", "结论", "未通过项"], out),
                list_section("返工", blocked or ["没有阻塞项。"])]
    return finish(status, f"客房交接 · {len(rooms)} 间", summary,
                  [{"label": "可交房", "value": str(len(rooms) - len(blocked))},
                   {"label": "不可交房", "value": str(len(blocked)), "tone": "bad" if blocked else "good"}],
                  sections, "交房记录.csv", ["room", "minutes", "status", "failed"], out)
