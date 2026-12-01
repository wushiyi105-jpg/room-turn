"""客房交房领域模型：退房、入住、清洁清单、检查、返工与交房。

只做纯计算，不依赖 Web、数据库或模型。页面、CLI、测试和导出共用同一份报告。
"""
from __future__ import annotations

import copy
import csv
import io
from datetime import date, datetime
from typing import Any

from ._base import DomainError, rows

STATUS_LABELS = {
    "pending": "待清洁",
    "cleaning": "清洁中",
    "ready": "待交房",
    "rework": "返工中",
    "handed": "已交房",
}

RESULT_LABELS = {"pending": "待检查", "pass": "通过", "fail": "未通过"}
ITEM_GROUPS = ("布草", "清洁", "耗材", "设备")
DEFAULT_ITEMS = ("床品", "台面", "垃圾", "耗材")


def _text(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise DomainError(f"{label}为空")
    return text


def _optional(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"yes", "y", "true", "1", "on", "是", "重复"}


def _date(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise DomainError(f"{label}为空")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise DomainError(f"{label}必须是 YYYY-MM-DD：{text}") from exc


def _datetime(value: Any, label: str, *, required: bool = True) -> str:
    text = str(value or "").strip()
    if not text:
        if required:
            raise DomainError(f"{label}为空")
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DomainError(f"{label}必须是 ISO 时间：{text}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed.isoformat(timespec="minutes")


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _int(value: Any, label: str, *, minimum: int = 0) -> int:
    try:
        number = int(str(value).strip())
    except ValueError as exc:
        raise DomainError(f"{label}必须是整数：{value}") from exc
    if number < minimum:
        raise DomainError(f"{label}不能小于 {minimum}")
    return number


def _ids(items: list[dict[str, Any]], label: str) -> set[str]:
    seen: set[str] = set()
    for item in items:
        item_id = _optional(item.get("id"))
        if not item_id:
            raise DomainError(f"{label}存在空 ID")
        if item_id in seen:
            raise DomainError(f"{label} ID 重复：{item_id}")
        seen.add(item_id)
    return seen


def _item(prefix: str, label: str, result: str, group: str, note: str = "") -> dict[str, Any]:
    return {
        "id": prefix,
        "label": label,
        "group": group,
        "required": True,
        "result": result,
        "note": note,
        "checked_at": "",
    }


def _inspection(inspection_id: str, at: str, by: str, result: str, note: str = "", photo: str = "") -> dict[str, Any]:
    return {"id": inspection_id, "at": at, "by": by, "result": result, "note": note, "photo": photo}


def empty_state(turn_date: str = "") -> dict[str, Any]:
    day = _date(turn_date or date.today().isoformat(), "交房日期")
    return {
        "turn_date": day,
        "property": "青屿小筑",
        "as_of": f"{day}T12:00:00+08:00",
        "rooms": [],
    }


def seed_state(turn_date: str = "2026-11-30") -> dict[str, Any]:
    """五间客房：一间早到、一间验收失败、一间重复签到。"""
    day = _date(turn_date, "交房日期")
    base = day
    at_1310 = f"{base}T13:10:00+08:00"
    at_1320 = f"{base}T13:20:00+08:00"
    state: dict[str, Any] = {
        "turn_date": day,
        "property": "青屿小筑",
        "as_of": f"{base}T13:50:00+08:00",
        "rooms": [
            {
                "id": "R-101",
                "room": "101",
                "name": "山景大床",
                "floor": "1F",
                "checkout_at": f"{base}T10:30:00+08:00",
                "checkin_at": f"{base}T15:30:00+08:00",
                "assignee": "阿青",
                "status": "ready",
                "ready_at": at_1310,
                "note": "三项必要项均已通过",
                "early_checkin": False,
                "duplicate_checkin": False,
                "duplicate_note": "",
                "duplicate_resolved_at": "",
                "duplicate_resolved_by": "",
                "handed_at": "",
                "handed_by": "",
                "rework_count": 0,
                "items": [
                    _item("I-101-01", "床品", "pass", "布草"),
                    _item("I-101-02", "台面", "pass", "清洁"),
                    _item("I-101-03", "垃圾", "pass", "清洁"),
                ],
                "inspections": [_inspection("INSP-101-01", at_1310, "阿青", "pass", "三项必要项均已通过")],
            },
            {
                "id": "R-102",
                "room": "102",
                "name": "庭院双床",
                "floor": "1F",
                "checkout_at": f"{base}T11:00:00+08:00",
                "checkin_at": f"{base}T16:00:00+08:00",
                "assignee": "小满",
                "status": "rework",
                "ready_at": "",
                "note": "镜面有水渍，台面边缘未擦干",
                "early_checkin": False,
                "duplicate_checkin": False,
                "duplicate_note": "",
                "duplicate_resolved_at": "",
                "duplicate_resolved_by": "",
                "handed_at": "",
                "handed_by": "",
                "rework_count": 1,
                "items": [
                    _item("I-102-01", "床品", "pass", "布草"),
                    _item("I-102-02", "台面", "pass", "清洁"),
                    _item("I-102-03", "耗材", "pass", "耗材"),
                ],
                "inspections": [
                    _inspection("INSP-102-01", at_1320, "小满", "fail", "镜面有水渍，台面边缘未擦干"),
                ],
            },
            {
                "id": "R-103",
                "room": "103",
                "name": "临溪套房",
                "floor": "2F",
                "checkout_at": f"{base}T11:20:00+08:00",
                "checkin_at": f"{base}T14:40:00+08:00",
                "assignee": "阿青",
                "status": "cleaning",
                "ready_at": "",
                "note": "客人提前到店，14:40 到前台",
                "early_checkin": True,
                "duplicate_checkin": False,
                "duplicate_note": "",
                "duplicate_resolved_at": "",
                "duplicate_resolved_by": "",
                "handed_at": "",
                "handed_by": "",
                "rework_count": 0,
                "items": [
                    _item("I-103-01", "床品", "pass", "布草"),
                    _item("I-103-02", "台面", "pending", "清洁"),
                    _item("I-103-03", "垃圾", "pending", "清洁"),
                ],
                "inspections": [],
            },
            {
                "id": "R-104",
                "room": "104",
                "name": "竹影家庭房",
                "floor": "2F",
                "checkout_at": f"{base}T12:00:00+08:00",
                "checkin_at": "2026-12-01T10:00:00+08:00",
                "assignee": "小禾",
                "status": "pending",
                "ready_at": "",
                "note": "长住客换房，次日入住",
                "early_checkin": False,
                "duplicate_checkin": False,
                "duplicate_note": "",
                "duplicate_resolved_at": "",
                "duplicate_resolved_by": "",
                "handed_at": "",
                "handed_by": "",
                "rework_count": 0,
                "items": [
                    _item("I-104-01", "床品", "pending", "布草"),
                    _item("I-104-02", "台面", "pending", "清洁"),
                    _item("I-104-03", "耗材", "pending", "耗材"),
                ],
                "inspections": [],
            },
            {
                "id": "R-105",
                "room": "105",
                "name": "露台景观房",
                "floor": "3F",
                "checkout_at": f"{base}T12:10:00+08:00",
                "checkin_at": f"{base}T17:00:00+08:00",
                "assignee": "小满",
                "status": "pending",
                "ready_at": "",
                "note": "前台有两条同名入住记录",
                "early_checkin": False,
                "duplicate_checkin": True,
                "duplicate_note": "12:04 与 12:09 各登记一次，待核对实际入住人",
                "duplicate_resolved_at": "",
                "duplicate_resolved_by": "",
                "handed_at": "",
                "handed_by": "",
                "rework_count": 0,
                "items": [
                    _item("I-105-01", "床品", "pending", "布草"),
                    _item("I-105-02", "台面", "pending", "清洁"),
                    _item("I-105-03", "垃圾", "pending", "清洁"),
                ],
                "inspections": [],
            },
        ],
    }
    # 104 是次日入住；日期跟随交房日，不写死。
    next_day = date.fromordinal(date.fromisoformat(day).toordinal() + 1).isoformat()
    state["rooms"][3]["checkin_at"] = f"{next_day}T10:00:00+08:00"
    return validate_state(state)


def validate_state(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise DomainError("客房台账格式不正确")
    state = copy.deepcopy(payload)
    if not isinstance(state.get("rooms"), list):
        raise DomainError("rooms 必须是列表")
    state["turn_date"] = _date(state.get("turn_date"), "交房日期")
    state["property"] = _text(state.get("property") or "青屿小筑", "门店名")
    state["as_of"] = _datetime(state.get("as_of"), "计算时间")
    _ids(state["rooms"], "房间")

    for room in state["rooms"]:
        room["room"] = _text(room.get("room"), f"房间 {room['id']} 的房号")
        room["name"] = _text(room.get("name") or room["room"], f"房间 {room['room']} 的名称")
        room["floor"] = _optional(room.get("floor")) or "—"
        room["checkout_at"] = _datetime(room.get("checkout_at"), f"房间 {room['room']} 的退房时间")
        room["checkin_at"] = _datetime(room.get("checkin_at"), f"房间 {room['room']} 的入住时间")
        if _dt(room["checkin_at"]) < _dt(room["checkout_at"]):
            raise DomainError(f"房间 {room['room']} 的入住时间早于退房时间")
        room["assignee"] = _optional(room.get("assignee")) or "未分配"
        status = _optional(room.get("status")) or "pending"
        if status not in STATUS_LABELS:
            raise DomainError(f"房间 {room['room']} 的状态不认识：{status}")
        room["status"] = status
        room["ready_at"] = _datetime(room.get("ready_at"), f"房间 {room['room']} 的待交房时间", required=False)
        room["started_at"] = _datetime(room.get("started_at"), f"房间 {room['room']} 的开始清洁时间", required=False)
        room["early_checkin"] = _bool(room.get("early_checkin"))
        room["duplicate_checkin"] = _bool(room.get("duplicate_checkin"))
        room["duplicate_note"] = _optional(room.get("duplicate_note"))
        room["duplicate_resolved_at"] = _datetime(
            room.get("duplicate_resolved_at"), f"房间 {room['room']} 的重复签到核对时间", required=False
        )
        room["duplicate_resolved_by"] = _optional(room.get("duplicate_resolved_by"))
        room["handed_at"] = _datetime(room.get("handed_at"), f"房间 {room['room']} 的交房时间", required=False)
        room["handed_by"] = _optional(room.get("handed_by"))
        room["rework_count"] = _int(room.get("rework_count", 0), f"房间 {room['room']} 的返工次数")

        items = room.get("items")
        if not isinstance(items, list) or not items:
            raise DomainError(f"房间 {room['room']} 没有清洁项")
        _ids(items, f"房间 {room['room']} 的清洁项")
        for item in items:
            item["label"] = _text(item.get("label"), f"房间 {room['room']} 的清洁项名称")
            item["group"] = _optional(item.get("group")) or "清洁"
            if item["group"] not in ITEM_GROUPS:
                item["group"] = "清洁"
            item["required"] = _bool(item.get("required"))
            item["result"] = _optional(item.get("result")) or "pending"
            if item["result"] not in RESULT_LABELS:
                raise DomainError(f"房间 {room['room']} 的 {item['label']} 结果不认识：{item['result']}")
            item["note"] = _optional(item.get("note"))
            item["checked_at"] = _datetime(
                item.get("checked_at"), f"房间 {room['room']} 的 {item['label']} 检查时间", required=False
            )

        inspections = room.get("inspections")
        if not isinstance(inspections, list):
            raise DomainError(f"房间 {room['room']} 的检查记录必须是列表")
        _ids(inspections, f"房间 {room['room']} 的检查记录")
        for inspection in inspections:
            inspection["at"] = _datetime(inspection.get("at"), f"房间 {room['room']} 的检查时间")
            inspection["by"] = _text(inspection.get("by"), f"房间 {room['room']} 的检查人")
            inspection["result"] = _optional(inspection.get("result"))
            if inspection["result"] not in {"pass", "fail"}:
                raise DomainError(f"房间 {room['room']} 的检查结果必须是 pass 或 fail")
            inspection["note"] = _optional(inspection.get("note"))
            inspection["photo"] = _optional(inspection.get("photo"))

        required = [item for item in items if item["required"]]
        if status == "handed":
            if not room["handed_at"] or not room["handed_by"]:
                raise DomainError(f"房间 {room['room']} 已交房但缺少交房人或时间")
            if not required or any(item["result"] != "pass" for item in required):
                raise DomainError(f"房间 {room['room']} 还有必要项未通过，不能标记已交房")
            if not any(inspection["result"] == "pass" for inspection in inspections):
                raise DomainError(f"房间 {room['room']} 没有通过验收记录，不能标记已交房")
        else:
            room["handed_at"] = ""
            room["handed_by"] = ""
        if room["duplicate_checkin"] and room["duplicate_resolved_at"] and not room["duplicate_resolved_by"]:
            raise DomainError(f"房间 {room['room']} 的重复签到缺少核对人")
    return state


def _minutes_to(checkin: str, as_of: str) -> int:
    return int((_dt(checkin) - _dt(as_of)).total_seconds() // 60)


def fmt_minutes(minutes: int) -> str:
    if minutes < 0:
        minutes = abs(minutes)
        return f"已到入住 {minutes} 分钟"
    if minutes < 60:
        return f"剩余 {minutes} 分钟"
    hours, rest = divmod(minutes, 60)
    return f"剩余 {hours} 小时 {rest} 分钟" if rest else f"剩余 {hours} 小时"


def _room_status(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def _blockers(room: dict[str, Any]) -> list[str]:
    required = [item for item in room["items"] if item["required"]]
    failed = [item["label"] for item in required if item["result"] == "fail"]
    pending = [item["label"] for item in required if item["result"] == "pending"]
    blockers: list[str] = []
    if failed:
        blockers.append(f"必要项未通过：{'、'.join(failed)}")
    if pending:
        blockers.append(f"还有 {len(pending)} 项未检查")
    if room["duplicate_checkin"] and not room["duplicate_resolved_at"]:
        blockers.append("重复签到待核对")
    if not failed and not pending and room["status"] == "rework":
        blockers.append("上次验收未通过，需重新验收")
    return blockers


def build_report(state: dict[str, Any]) -> dict[str, Any]:
    state = validate_state(state)
    rooms: list[dict[str, Any]] = []
    for room in state["rooms"]:
        required = [item for item in room["items"] if item["required"]]
        passed = sum(1 for item in required if item["result"] == "pass")
        failed = [item["label"] for item in required if item["result"] == "fail"]
        pending = [item["label"] for item in required if item["result"] == "pending"]
        minutes = _minutes_to(room["checkin_at"], state["as_of"])
        blockers = _blockers(room)
        can_handover = room["status"] == "ready" and not blockers
        can_inspect = room["status"] != "handed"
        room_view = {
            **room,
            "status_label": _room_status(room["status"]),
            "status_tone": {
                "ready": "good", "handed": "muted", "rework": "bad", "cleaning": "warn",
            }.get(room["status"], ""),
            "minutes": minutes,
            "remaining": fmt_minutes(minutes),
            "urgency": "urgent" if 0 <= minutes <= 60 else ("soon" if minutes <= 180 else ""),
            "progress": round(passed * 100 / len(required)) if required else 100,
            "passed": passed,
            "required_count": len(required),
            "failed": failed,
            "pending": pending,
            "blockers": blockers,
            "can_handover": can_handover,
            "can_inspect": can_inspect,
            "last_inspection": room["inspections"][-1] if room["inspections"] else None,
            "inspection_count": len(room["inspections"]),
            "duplicate_open": room["duplicate_checkin"] and not room["duplicate_resolved_at"],
            "checkout_label": room["checkout_at"][11:16],
            "checkin_label": room["checkin_at"][11:16],
        }
        rooms.append(room_view)
    rooms.sort(key=lambda room: (room["checkin_at"], room["room"]))
    due_soon = sum(1 for room in rooms if room["status"] != "handed" and 0 <= room["minutes"] <= 120)
    handed = sum(1 for room in rooms if room["status"] == "handed")
    ready = sum(1 for room in rooms if room["can_handover"])
    rework = sum(1 for room in rooms if room["status"] == "rework")
    duplicate_open = sum(1 for room in rooms if room["duplicate_open"])
    blocked_count = sum(1 for room in rooms if room["blockers"])
    if not rooms:
        status = "empty"
        summary = "今天还没有客房；先建空白日或导入退房与入住时间。"
    elif rework or blocked_count:
        status = "partial"
        parts = [f"{due_soon} 间临近入住"]
        if rework:
            parts.append(f"{rework} 间返工")
        parts.append(f"{ready} 间可交房")
        if handed:
            parts.append(f"{handed} 间已交房")
        if duplicate_open:
            parts.append(f"{duplicate_open} 间重复签到待核对")
        summary = f"{len(rooms)} 间客房：" + "，".join(parts) + "。"
    else:
        status = "ok"
        summary = f"{len(rooms)} 间客房：{due_soon} 间临近入住，{ready} 间可交房，{handed} 间已交房。"
    metrics = [
        {"label": "今日客房", "value": str(len(rooms))},
        {"label": "临近入住", "value": str(due_soon), "tone": "warn" if due_soon else ""},
        {"label": "返工", "value": str(rework), "tone": "bad" if rework else "good"},
        {"label": "可交房", "value": str(ready), "tone": "good" if ready else ""},
    ]
    return {
        "status": status,
        "status_label": "今日有阻塞" if status == "partial" else ("空白日" if status == "empty" else "可交房"),
        "title": f"今日客房 · {state['turn_date']}",
        "summary": summary,
        "metrics": metrics,
        "turn_date": state["turn_date"],
        "property": state["property"],
        "as_of": state["as_of"],
        "as_of_label": state["as_of"][11:16],
        "rooms": rooms,
        "due_soon": due_soon,
        "ready": ready,
        "rework": rework,
        "handed": handed,
        "duplicate_open": duplicate_open,
        "blockers": blocked_count,
        "room_count": len(rooms),
    }


def _find_room(state: dict[str, Any], room_id: str) -> dict[str, Any]:
    room = next((item for item in state["rooms"] if item["id"] == room_id), None)
    if room is None:
        raise DomainError(f"房间不存在：{room_id}")
    return room


def _assert_editable(room: dict[str, Any]) -> None:
    if room["status"] == "handed":
        raise DomainError(f"房间 {room['room']} 已交房；如需返工，请新建一张日单")


def start_cleaning(state: dict[str, Any], room_id: str, actor: str, at: str) -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    if room["status"] == "ready":
        raise DomainError(f"房间 {room['room']} 已待交房，不能重新开始清洁")
    room["status"] = "cleaning"
    room["assignee"] = _text(actor, "清洁人")
    room["started_at"] = _datetime(at, "开始时间")
    return validate_state(next_state)


def check_item(state: dict[str, Any], room_id: str, item_id: str, result: str, actor: str, at: str, note: str = "") -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    item = next((entry for entry in room["items"] if entry["id"] == item_id), None)
    if item is None:
        raise DomainError(f"房间 {room['room']} 没有清洁项：{item_id}")
    if result not in {"pass", "fail"}:
        raise DomainError("检查结果必须是 pass 或 fail")
    item["result"] = result
    item["note"] = _optional(note)
    item["checked_at"] = _datetime(at, "检查时间")
    if room["status"] == "pending":
        room["status"] = "cleaning"
    if result == "fail":
        room["status"] = "rework"
        room["ready_at"] = ""
    return validate_state(next_state)


def inspect_room(
    state: dict[str, Any], room_id: str, result: str, actor: str, at: str, note: str = "", photo: str = ""
) -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    if result not in {"pass", "fail"}:
        raise DomainError("验收结果必须是 pass 或 fail")
    required = [item for item in room["items"] if item["required"]]
    pending = [item["label"] for item in required if item["result"] != "pass"]
    if result == "pass" and pending:
        raise DomainError(f"还有必要项未通过：{'、'.join(pending)}；先完成清洁再提交验收")
    by = _text(actor, "验收人")
    inspection = _inspection(f"INSP-{room['room']}-{len(room['inspections']) + 1:02d}", at, by, result, note, photo)
    room["inspections"].append(inspection)
    if result == "fail":
        room["status"] = "rework"
        room["ready_at"] = ""
        room["rework_count"] += 1
    else:
        room["status"] = "ready"
        room["ready_at"] = _datetime(at, "待交房时间")
    return validate_state(next_state)


def resolve_duplicate(state: dict[str, Any], room_id: str, actor: str, at: str, note: str = "") -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    if not room["duplicate_checkin"]:
        raise DomainError(f"房间 {room['room']} 没有重复签到记录")
    room["duplicate_resolved_at"] = _datetime(at, "核对时间")
    room["duplicate_resolved_by"] = _text(actor, "核对人")
    if note:
        room["duplicate_note"] = _optional(note)
    return validate_state(next_state)


def handover(state: dict[str, Any], room_id: str, actor: str, at: str) -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    if room["status"] != "ready":
        raise DomainError(f"房间 {room['room']} 当前是「{_room_status(room['status'])}」，还不能交房")
    if any(item["required"] and item["result"] != "pass" for item in room["items"]):
        raise DomainError(f"房间 {room['room']} 还有必要项未通过")
    if room["duplicate_checkin"] and not room["duplicate_resolved_at"]:
        raise DomainError(f"房间 {room['room']} 还有重复签到未核对")
    if not any(inspection["result"] == "pass" for inspection in room["inspections"]):
        raise DomainError(f"房间 {room['room']} 还没有通过验收")
    room["status"] = "handed"
    room["handed_at"] = _datetime(at, "交房时间")
    room["handed_by"] = _text(actor, "交房人")
    return validate_state(next_state)


def reopen(state: dict[str, Any], room_id: str, actor: str, at: str, note: str = "") -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room = _find_room(next_state, room_id)
    _assert_editable(room)
    if room["status"] != "ready":
        raise DomainError(f"房间 {room['room']} 不是「待交房」，不能退回")
    reason = _text(note, "退回原因")
    by = _text(actor, "退回人")
    room["inspections"].append(
        _inspection(f"INSP-{room['room']}-{len(room['inspections']) + 1:02d}", at, by, "fail", f"主管退回：{reason}")
    )
    room["status"] = "rework"
    room["ready_at"] = ""
    room["rework_count"] += 1
    return validate_state(next_state)


def add_room(state: dict[str, Any], fields: dict[str, Any], at: str = "") -> dict[str, Any]:
    next_state = copy.deepcopy(validate_state(state))
    room_no = _text(fields.get("room"), "房号")
    next_id = _optional(fields.get("room_id")) or f"R-{room_no}"
    if next_id in {room["id"] for room in next_state["rooms"]}:
        raise DomainError(f"房间 ID 重复：{next_id}")
    labels = [label.strip() for label in str(fields.get("items") or "床品;台面;垃圾").replace("；", ";").split(";") if label.strip()]
    items = [_item(f"I-{room_no}-{index:02d}", label, "pending", _group_for(label)) for index, label in enumerate(labels, 1)]
    next_state["rooms"].append({
        "id": next_id,
        "room": room_no,
        "name": _optional(fields.get("name")) or f"{room_no} 客房",
        "floor": _optional(fields.get("floor")) or "—",
        "checkout_at": _datetime(fields.get("checkout_at"), "退房时间"),
        "checkin_at": _datetime(fields.get("checkin_at"), "入住时间"),
        "assignee": _optional(fields.get("assignee")) or "未分配",
        "status": "pending",
        "ready_at": "",
        "started_at": "",
        "note": _optional(fields.get("note")),
        "early_checkin": _bool(fields.get("early_checkin")),
        "duplicate_checkin": _bool(fields.get("duplicate_checkin")),
        "duplicate_note": _optional(fields.get("duplicate_note")),
        "duplicate_resolved_at": "",
        "duplicate_resolved_by": "",
        "handed_at": "",
        "handed_by": "",
        "rework_count": 0,
        "items": items,
        "inspections": [],
    })
    return validate_state(next_state)


def _group_for(label: str) -> str:
    if any(token in label for token in ("床", "被", "枕", "巾", "布")):
        return "布草"
    if any(token in label for token in ("耗材", "纸", "水", "茶", "咖啡")):
        return "耗材"
    if any(token in label for token in ("空调", "电视", "灯", "设备")):
        return "设备"
    return "清洁"


def state_from_csv(fields: dict[str, Any], turn_date: str = "") -> dict[str, Any]:
    """兼容 old CSV：rooms / checks / now。"""
    rooms_text = str(fields.get("rooms", ""))
    checks_text = str(fields.get("checks", ""))
    now_text = str(fields.get("now", "")).strip()
    room_rows = rows(rooms_text, ("room", "checkout", "checkin", "items"), "房间")
    checks = rows(checks_text, ("room", "item", "result"), "检查") if checks_text.strip() else []
    try:
        now = datetime.strptime(now_text, "%Y-%m-%d %H:%M") if now_text else datetime.fromisoformat(f"{turn_date or date.today()}T12:00:00")
    except ValueError as exc:
        raise DomainError("当前时间格式应为 YYYY-MM-DD HH:MM") from exc
    if now.tzinfo is None:
        now = now.astimezone()
    day = _date(turn_date or now.date().isoformat(), "交房日期")
    check_map = {(row["room"], row["item"]): row["result"].lower() for row in checks}
    state: dict[str, Any] = {"turn_date": day, "property": "青屿小筑", "as_of": now.isoformat(timespec="minutes"), "rooms": []}
    for index, row in enumerate(room_rows, 1):
        labels = [label.strip() for label in row["items"].replace("；", ";").split(";") if label.strip()]
        items = [
            _item(f"I-{row['room']}-{i:02d}", label, check_map.get((row["room"], label), "pending"), _group_for(label))
            for i, label in enumerate(labels, 1)
        ]
        status = "pending"
        if any(item["result"] == "fail" for item in items):
            status = "rework"
        elif items and all(item["result"] == "pass" for item in items):
            status = "ready"
        state["rooms"].append({
            "id": _optional(row.get("room_id")) or f"R-{row['room']}-{index}",
            "room": row["room"],
            "name": _optional(row.get("name")) or f"{row['room']} 客房",
            "floor": _optional(row.get("floor")) or "—",
            "checkout_at": _datetime(row["checkout"], f"房间 {row['room']} 的退房时间"),
            "checkin_at": _datetime(row["checkin"], f"房间 {row['room']} 的入住时间"),
            "assignee": _optional(row.get("assignee")) or "未分配",
            "status": status,
            "ready_at": "",
            "started_at": "",
            "note": _optional(row.get("note")),
            "early_checkin": _bool(row.get("early")),
            "duplicate_checkin": _bool(row.get("duplicate")),
            "duplicate_note": _optional(row.get("duplicate_note")),
            "duplicate_resolved_at": "",
            "duplicate_resolved_by": "",
            "handed_at": "",
            "handed_by": "",
            "rework_count": 1 if status == "rework" else 0,
            "items": items,
            "inspections": [],
        })
    return validate_state(state)


def export_rooms_csv(report: dict[str, Any]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["room_id", "room", "name", "checkin_at", "status", "items_pass", "items_total",
                     "inspections", "duplicate", "blockers", "handed_by", "handed_at"])
    for room in report["rooms"]:
        writer.writerow([
            room["id"], room["room"], room["name"], room["checkin_at"], room["status_label"],
            room["passed"], room["required_count"], room["inspection_count"],
            "是" if room["duplicate_checkin"] else "否", "；".join(room["blockers"]),
            room["handed_by"], room["handed_at"],
        ])
    return out.getvalue()


def export_markdown(report: dict[str, Any]) -> str:
    lines = [f"# {report['title']}", "", report["summary"], "",
             f"- 门店：{report['property']}", f"- 计算时间：{report['as_of'].replace('T', ' ')[:16]}", ""]
    for metric in report["metrics"]:
        lines.append(f"- **{metric['label']}**：{metric['value']}")
    lines += ["", "## 交房顺序", "",
              "| 房号 | 房名 | 入住 | 状态 | 进度 | 阻塞 | 交房人 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for room in report["rooms"]:
        lines.append(
            f"| {room['room']} | {room['name']} | {room['checkin_label']} | {room['status_label']} | "
            f"{room['passed']}/{room['required_count']} | {'；'.join(room['blockers']) or '无'} | {room['handed_by'] or '—'} |"
        )
    lines += ["", "## 检查记录", ""]
    any_record = False
    for room in report["rooms"]:
        if room["inspections"]:
            any_record = True
            lines.append(f"### {room['room']} {room['name']}")
            for inspection in room["inspections"]:
                lines.append(
                    f"- {inspection['at'].replace('T', ' ')[:16]} · {inspection['by']} · "
                    f"{RESULT_LABELS.get(inspection['result'], inspection['result'])} · {inspection['note'] or '无备注'}"
                )
    if not any_record:
        lines.append("- 今天还没有验收记录。")
    lines += ["", "## 交房", ""]
    if report["handed"]:
        for room in report["rooms"]:
            if room["status"] == "handed":
                lines.append(f"- {room['room']} {room['name']}：{room['handed_by']} · {room['handed_at'].replace('T', ' ')[:16]}")
    else:
        lines.append("- 还没有已交房记录。")
    return "\n".join(lines) + "\n"


__all__ = [
    "DomainError", "empty_state", "seed_state", "validate_state", "build_report", "state_from_csv",
    "start_cleaning", "check_item", "inspect_room", "resolve_duplicate", "handover", "reopen", "add_room",
    "export_rooms_csv", "export_markdown", "fmt_minutes",
]
