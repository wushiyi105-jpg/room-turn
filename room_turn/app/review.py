"""AI 交房复核：判断、解释、处置备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的今日客房摘要、阻塞房间和单房状态。房态、必要项、
验收和重复签到结论由领域层计算；工具不接受任意文件路径、SQL 或未登记房间。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from room_turn.domain.handover import build_report, validate_state
from room_turn.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = "只依据本机今日客房台账和领域层校验结果，不验证实际房间状态、客人是否到店、现场照片或清洁质量。"
ALLOWED_TOOLS = {
    "day_context": "读取今日客房状态、阻塞/可交房/已交房/临近入住数量和摘要；无参数。",
    "blocked_rooms": "读取今天所有有阻塞的房间、阻塞原因和入住顺序；无参数。",
    "room_context": "读取一间房的房态、必要项、验收、重复签到和阻塞；参数只能是今日台账里的 room_id。",
    "handover_basis": "读取交房规则、优先顺序和处置依据；无参数。",
    "finish": "资料足够时结束规划；无参数。",
}
ROOM_FIELDS = {
    "status",
    "status_label",
    "blockers",
    "remaining",
    "minutes",
    "passed",
    "required_count",
    "rework_count",
    "early_checkin",
    "duplicate_checkin",
    "duplicate_open",
    "checkin_label",
    "handed_by",
    "handed_at",
    "inspection_count",
    "can_handover",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原日单并给重试入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _label_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item)[:160] for item in value]


def _room_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for room in report.get("rooms", []):
        rows.append(
            {
                "room_id": _text(room.get("id"), 40),
                "room": _text(room.get("room"), 20),
                "name": _text(room.get("name"), 80),
                "floor": _text(room.get("floor"), 20),
                "status": _text(room.get("status"), 20),
                "status_label": _text(room.get("status_label"), 40),
                "checkin_at": _text(room.get("checkin_at"), 40),
                "checkin_label": _text(room.get("checkin_label"), 20),
                "minutes": int(room.get("minutes") or 0),
                "remaining": _text(room.get("remaining"), 40),
                "passed": int(room.get("passed") or 0),
                "required_count": int(room.get("required_count") or 0),
                "failed": _label_list(room.get("failed")),
                "pending": _label_list(room.get("pending")),
                "blockers": _label_list(room.get("blockers")),
                "can_handover": bool(room.get("can_handover")),
                "rework_count": int(room.get("rework_count") or 0),
                "early_checkin": bool(room.get("early_checkin")),
                "duplicate_checkin": bool(room.get("duplicate_checkin")),
                "duplicate_open": bool(room.get("duplicate_open")),
                "handed_by": _text(room.get("handed_by"), 40),
                "handed_at": _text(room.get("handed_at"), 40),
                "inspection_count": int(room.get("inspection_count") or 0),
                "last_inspection_result": _text((room.get("last_inspection") or {}).get("result"), 20),
            }
        )
    return rows


def build_context(record: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的客房字段；备注原文、照片、联系方式和 Key 不进模型。"""
    fields = record.get("fields") or {}
    try:
        state = validate_state(fields.get("state") or {})
    except ValueError as exc:
        raise ReviewError(f"今日客房数据不完整，先回日单修复：{exc}") from exc
    report = build_report(state)
    rooms = _room_rows(report)
    counts = {
        "rooms": int(report.get("room_count") or 0),
        "due_soon": int(report.get("due_soon") or 0),
        "ready": int(report.get("ready") or 0),
        "rework": int(report.get("rework") or 0),
        "handed": int(report.get("handed") or 0),
        "blocked": sum(1 for room in rooms if room["blockers"]),
        "duplicate_open": int(report.get("duplicate_open") or 0),
        "early_pending": sum(1 for room in rooms if room["early_checkin"] and room["status"] != "handed"),
    }
    metrics = [
        {
            "label": _text(item.get("label"), 40),
            "value": _text(item.get("value"), 80),
            "tone": _text(item.get("tone"), 20),
        }
        for item in report.get("metrics", [])
    ]
    return {
        "record_id": _text(record.get("id"), 40),
        "title": _text(report.get("title", "今日客房"), 160),
        "turn_date": _text(report.get("turn_date"), 40),
        "property": _text(report.get("property"), 80),
        "status": _text(report.get("status"), 20),
        "status_label": _text(report.get("status_label"), 40),
        "summary": _text(report.get("summary"), 2000),
        "as_of": _text(report.get("as_of"), 80),
        "as_of_label": _text(report.get("as_of_label"), 20),
        "source": {
            "turn_date": _text(report.get("turn_date"), 40),
            "record_id": _text(record.get("id"), 40),
            "revision": int(fields.get("revision", 1) or 1),
        },
        "rooms": rooms,
        "metrics": metrics,
        "counts": counts,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_day_context(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    return {
        "title": context["title"],
        "turn_date": context["turn_date"],
        "property": context["property"],
        "status": context["status"],
        "status_label": context["status_label"],
        "summary": context["summary"],
        "as_of_label": context["as_of_label"],
        "metrics": context["metrics"],
        "counts": counts,
        "blocked_room_ids": [room["room_id"] for room in context["rooms"] if room["blockers"]],
        "due_soon_room_ids": [
            room["room_id"]
            for room in context["rooms"]
            if room["minutes"] >= 0 and room["minutes"] <= 120 and room["status"] != "handed"
        ],
        "quick_summary": (
            f"{counts['rooms']} 间客房，{counts['blocked']} 间有阻塞，"
            f"{counts['ready']} 间可交房，{counts['handed']} 间已交房，"
            f"{counts['due_soon']} 间临近入住。"
        ),
    }


def _tool_blocked_rooms(context: dict[str, Any]) -> dict[str, Any]:
    blocked = [room for room in context["rooms"] if room["blockers"]]
    priority = sorted(blocked, key=lambda room: (room["checkin_at"], room["room"]))
    return {
        "blocked": priority,
        "count": len(priority),
        "priority_room_ids": [room["room_id"] for room in priority],
        "summary": (
            f"{len(priority)} 间房有阻塞；优先处理 "
            + "、".join(room["room"] for room in priority[:3])
            + (f" 等 {len(priority)} 间" if len(priority) > 3 else "")
            if priority
            else "今天没有阻塞房间。"
        ),
        "limits": LIMITS,
    }


def _tool_room_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"room_id"}:
        raise ReviewError("room_context 只接受 room_id 参数")
    room_id = _text(args.get("room_id"), 40).strip()
    if not room_id:
        raise ReviewError("room_context 需要今日台账里的 room_id")
    room = next((row for row in context["rooms"] if row["room_id"] == room_id), None)
    if room is None:
        raise ReviewError("房间不在今日台账中，不能读取任意记录")
    if room["status"] == "handed":
        summary = f"{room['room']} {room['name']}：已交房，清单已锁定"
    elif room["blockers"]:
        summary = f"{room['room']} {room['name']}：{room['status_label']}；" + "；".join(room["blockers"])
    elif room["can_handover"]:
        summary = f"{room['room']} {room['name']}：待交房，必要项和验收均已通过"
    else:
        summary = f"{room['room']} {room['name']}：{room['status_label']}"
    return {
        **room,
        "summary": summary,
        "meaning": "这是今日台账中的一间房；房态和阻塞来自领域层校验，不是模型判断。",
    }


def _tool_handover_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    blocked = [room for room in context["rooms"] if room["blockers"]]
    ready = [room for room in context["rooms"] if room["can_handover"]]
    priority = sorted(
        [room for room in context["rooms"] if room["status"] != "handed"],
        key=lambda room: (room["checkin_at"], room["room"]),
    )
    actions: list[str] = []
    if blocked:
        actions.append("先处理阻塞：必要项未通过、验收未通过或重复签到未核对。")
    if ready:
        actions.append("可交房房间按入住时间优先交付，并在交房后锁定清单。")
    if counts["early_pending"]:
        actions.append("早到房间先确认现场状态，再决定是否提前交付。")
    if counts["due_soon"]:
        actions.append("临近入住房间优先排返工和复验，避免卡在入住前。")
    if not blocked and not ready and counts["handed"] == counts["rooms"] and counts["rooms"]:
        actions.append("今天所有房间已交房，保留记录并等待下一班次。")
    if not actions:
        actions.append("没有阻塞或待交房房间；先核对台账和现场状态。")
    all_safe = (
        bool(context["rooms"])
        and all(room["status"] == "handed" or room["can_handover"] for room in context["rooms"])
        and not blocked
    )
    return {
        "counts": counts,
        "blocked": blocked,
        "ready_room_ids": [room["room_id"] for room in ready],
        "priority": priority,
        "rules": "必要项全部通过、至少一次验收通过、重复签到已核对、状态为待交房，才能交房。",
        "safe_to_handover_all": all_safe,
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"{len(blocked)} 间有阻塞，{len(ready)} 间可交房；按入住时间优先处理。"
            if blocked
            else f"没有阻塞；{len(ready)} 间可交房，按入住时间安排交付。"
        ),
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name == "finish":
        return {"summary": "规划结束", "finished": True}
    if name != "room_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "day_context":
        return _tool_day_context(context)
    if name == "blocked_rooms":
        return _tool_blocked_rooms(context)
    if name == "room_context":
        return _tool_room_context(context, args)
    if name == "handover_basis":
        return _tool_handover_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _as_text(value: Any) -> str:
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, list):
        return "；".join(str(item) for item in value)
    return str(value)


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "今日摘要", context["summary"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("room:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        room_id, field = rest.rsplit(".", 1)
        room = next((item for item in context["rooms"] if item["room_id"] == room_id), None)
        if room is None or field not in ROOM_FIELDS:
            return None
        return f"房间 · {room_id} · {field}", _as_text(room[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = "high" if counts["blocked"] else ("medium" if counts["due_soon"] else "none")
    if floor == "none" and counts["early_pending"]:
        floor = "low"
    severity: str = judgment.severity
    if SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
        severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["blocked"]:
        note = f"本次仍有 {counts['blocked']} 间房有阻塞，不能直接交房"
        if not any("阻塞" in item or "不能直接交房" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("实际房间" in item or "现场照片" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：{counts['rooms']} 间客房，{counts['blocked']} 间有阻塞，"
        f"{counts['ready']} 间可交房，{counts['handed']} 间已交房，"
        f"{counts['due_soon']} 间临近入住；重复签到 {counts['duplicate_open']} 间，"
        f"早到 {counts['early_pending']} 间。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的交房处置备忘录")
    counts = context["counts"]
    blocked = [room for room in context["rooms"] if room["blockers"]]
    pending_notice = ""
    if blocked:
        names = "、".join(room["room"] for room in blocked[:4])
        pending_notice = (
            f"待处理：今天仍有 {len(blocked)} 间房不能交（{names}）；先完成必要项、验收或重复签到核对，"
            "未处理前不要交房。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    elif counts["due_soon"]:
        pending_notice = f"待核实：今天有 {counts['due_soon']} 间房临近入住，交房前确认现场状态和前台安排。"
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"复核边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    record: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(record)
    first = tool_call("day_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "day_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "max_steps"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    return {
        "mode": "room-review",
        "source_record_id": context["record_id"],
        "source_revision": context["source"]["revision"],
        "source": context["source"],
        "title": f"交房复核 · {context['turn_date']}",
        "status": context["status"],
        "status_label": context["status_label"],
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "日单 ID、交房日期、客房数/阻塞/可交房/已交房/临近入住指标、逐房房态与阻塞、工具返回",
            "excluded": "客人联系方式、备注原文、验收照片、模型 Key、设置文件、原始上传表单和服务器路径",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "metrics": context["metrics"],
        "counts": context["counts"],
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    memo = review.get("memo") or {}
    judgment = review.get("judgment") or {}
    explanation = review.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '交房处置备忘录')}",
        "",
        f"- 源日单：{review.get('source_record_id', '')}",
        f"- 交房日期：{(review.get('source') or {}).get('turn_date', '')}",
        f"- 判断：{review.get('severity_label', '')}",
        f"- 客房状态：{review.get('status_label', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in review.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 交房处置备忘录", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
