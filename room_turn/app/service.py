"""应用用例：今日客房、单房清单、验收、返工和交房。"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from room_turn.domain.handover import (
    DomainError,
    add_room,
    build_report,
    check_item,
    empty_state,
    handover,
    inspect_room,
    reopen,
    resolve_duplicate,
    seed_state,
    start_cleaning,
    state_from_csv,
    validate_state,
)
from room_turn.domain.reconcile import run as legacy_run


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def _state_from_record(record: dict[str, Any]) -> dict[str, Any]:
    fields = record.get("fields") or {}
    return validate_state(fields.get("state") or empty_state())


def make_session(state: dict[str, Any], record_id: str = "") -> dict[str, Any]:
    state = validate_state(state)
    result = build_report(state)
    return {
        "id": record_id or uuid4().hex[:12],
        "kind": "room-turn-session",
        "status": result["status"],
        "created_at": _now(),
        "fields": {"state": state, "revision": 1},
        "result": result,
        "summary": result["summary"],
    }


def create_week(mode: str, turn_date: str = "", record_id: str = "") -> dict[str, Any]:
    if mode == "sample":
        return make_session(seed_state(turn_date or "2026-11-30"), record_id)
    if mode == "blank":
        return make_session(empty_state(turn_date), record_id)
    raise DomainError(f"未知建档方式：{mode}")


def create_from_csv(fields: dict[str, Any], turn_date: str = "", record_id: str = "") -> dict[str, Any]:
    return make_session(state_from_csv(fields, turn_date), record_id)


def state_for(record: dict[str, Any]) -> dict[str, Any]:
    return _state_from_record(record)


def result_for(state: dict[str, Any]) -> dict[str, Any]:
    return build_report(validate_state(state))


def apply_action(state: dict[str, Any], action: str, fields: dict[str, Any], actor: str = "") -> dict[str, Any]:
    room_id = str(fields.get("room_id") or "").strip()
    at = str(fields.get("at") or "").strip() or _now()
    if action == "start":
        return start_cleaning(state, room_id, actor or "本机清洁员", at)
    if action == "check":
        return check_item(
            state, room_id, str(fields.get("item_id") or ""), str(fields.get("result") or ""),
            actor or "本机清洁员", at, str(fields.get("note") or ""),
        )
    if action == "inspect":
        return inspect_room(
            state, room_id, str(fields.get("result") or ""), actor or "本机主管",
            at, str(fields.get("note") or ""), str(fields.get("photo") or ""),
        )
    if action == "duplicate":
        return resolve_duplicate(state, room_id, actor or "本机前台", at, str(fields.get("note") or ""))
    if action == "handover":
        return handover(state, room_id, actor or "本机前台", at)
    if action == "reopen":
        return reopen(state, room_id, actor or "本机主管", at, str(fields.get("note") or ""))
    if action == "room":
        return add_room(state, fields, at)
    raise DomainError(f"未知写入动作：{action}")


def execute(fields: dict[str, Any]) -> dict[str, Any]:
    """v0.1.1 的 CSV 入口；保留兼容旧客户端和记录页。"""
    result = legacy_run(fields)
    return {
        "id": uuid4().hex[:12],
        "kind": "room-turn",
        "status": result.get("status", "ok"),
        "created_at": _now(),
        "fields": fields,
        "result": result,
        "summary": result.get("summary", ""),
    }


__all__ = [
    "execute", "create_week", "create_from_csv", "state_for", "result_for", "apply_action",
    "make_session", "DomainError",
]
