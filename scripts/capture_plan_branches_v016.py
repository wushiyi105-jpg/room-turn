"""Generate deterministic tool-branch evidence for Room Turn v0.1.6.

This script does not call a language model. It drives the real review loop with
a local deterministic decision class so the two planner branches are reproducible.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from room_turn.app.review import review_markdown, run_review
from room_turn.domain.handover import seed_state

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "assets" / "evidence"


class DecisionClient:
    """A deterministic stand-in for the model port; not a language model."""

    def plan_trace(self, context: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
        counts = context["counts"]
        last = history[-1]["tool"]
        if last == "day_context":
            if counts["blocked"]:
                return {"action": "blocked_rooms", "args": {}, "reason": "先读阻塞房间"}
            return {"action": "finish", "args": {}, "reason": "没有阻塞，资料足够"}
        if last == "blocked_rooms":
            if counts["blocked"]:
                first = next((room for room in context["rooms"] if room["blockers"]), None)
                return {
                    "action": "room_context",
                    "args": {"room_id": first["room_id"] if first else "R-102"},
                    "reason": "核对一间阻塞房",
                }
            return {"action": "finish", "args": {}, "reason": "没有阻塞，资料足够"}
        if last == "room_context":
            return {"action": "handover_basis", "args": {}, "reason": "再看交房规则"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
        counts = context["counts"]
        if counts["blocked"]:
            return {
                "severity": "high",
                "categories": ["返工", "待检查", "重复签到"],
                "rationale": f"{counts['rooms']} 间客房，{counts['blocked']} 间有阻塞；不能直接交房。",
                "citations": [
                    {"source": "metric:返工", "label": "返工"},
                    {"source": "room:R-102.blockers", "label": "102 阻塞"},
                    {"source": "tool:2", "label": "阻塞清单"},
                ],
                "uncertainties": ["实际房间状态、客人是否到店和清洁质量未验证"],
            }
        return {
            "severity": "none",
            "categories": ["已交房"],
            "rationale": "今天所有房间已交房，没有阻塞。",
            "citations": [{"source": "metric:今日客房", "label": "今日客房"}],
            "uncertainties": ["实际房间状态未验证"],
        }

    def explain_trace(
        self, context: dict[str, Any], history: list[dict[str, Any]], judgment: dict[str, Any],
    ) -> dict[str, Any]:
        counts = context["counts"]
        if counts["blocked"]:
            return {
                "summary": "先处理返工、待检查和重复签到，再按入住时间交房。",
                "points": ["102 先复验；105 先核对重复签到。"],
                "citations": [{"source": "room:R-102.blockers", "label": "102 阻塞"}],
                "uncertainty": "实际房间和现场照片未验证",
            }
        return {
            "summary": "所有房间已交房，保留记录等待下一班次。",
            "points": ["没有阻塞。"],
            "citations": [{"source": "metric:今日客房", "label": "今日客房"}],
            "uncertainty": "实际房间状态未验证",
        }

    def generate_memo(
        self, context: dict[str, Any], history: list[dict[str, Any]],
        judgment: dict[str, Any], explanation: dict[str, Any],
    ) -> dict[str, Any]:
        counts = context["counts"]
        if counts["blocked"]:
            body = (
                f"今天 {counts['rooms']} 间客房，{counts['blocked']} 间有阻塞，"
                f"{counts['ready']} 间可交房，{counts['handed']} 间已交房。\n"
                "102 先复验，105 先核对重复签到。"
            )
        else:
            body = "今天所有房间已交房，没有阻塞；保留记录，等待下一班次。"
        return {
            "title": "交房处置备忘录（分支证据）",
            "body": body,
            "citations": [{"source": "metric:今日客房", "label": "今日客房"}],
        }

    def propose_fields(self, text: str) -> dict[str, Any]:
        return {"fields": {}, "missing": [], "notes": []}

    def test_connection(self) -> None:
        return None


def _record(clean: bool) -> dict[str, Any]:
    state = seed_state()
    if clean:
        for index, room in enumerate(state["rooms"], 1):
            room["status"] = "handed"
            room["handed_at"] = state["as_of"]
            room["handed_by"] = "本机前台"
            room["duplicate_checkin"] = False
            for item in room["items"]:
                item["result"] = "pass"
                item["checked_at"] = state["as_of"]
            room["inspections"] = [{
                "id": f"INSP-CLEAN-{index}", "at": state["as_of"], "by": "本机主管",
                "result": "pass", "note": "", "photo": "",
            }]
    return {"id": "branch-clean" if clean else "branch-problem", "fields": {"revision": 1, "state": state}}


def _case(name: str, clean: bool) -> dict[str, Any]:
    review = run_review(_record(clean), DecisionClient(), "deterministic decisions")
    return {
        "name": name,
        "record_id": review["source_record_id"],
        "counts": review["counts"],
        "severity": review["judgment"]["severity"],
        "severity_label": review["severity_label"],
        "tools": [item["tool"] for item in review["tool_trace"]],
        "stop_reason": review["stop_reason"],
        "tool_step_count": len(review["tool_trace"]),
        "memo_has_pending": "待处理" in review["memo"]["body"] or "待核实" in review["memo"]["body"],
        "memo_excerpt": review["memo"]["body"][:260],
        "markdown_bytes": len(review_markdown(review).encode("utf-8")),
    }


def main() -> dict:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    result = {
        "version": "v0.1.6",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision_source": "local deterministic decision class; not a language model",
        "cases": [
            _case("有返工/待检查/重复签到", False),
            _case("全部已交房", True),
        ],
    }
    path = EVIDENCE / "room-turn-v0.1.6-plan-branches.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["evidence_file"] = str(path.relative_to(ROOT)).replace("\\", "/")
    result["evidence_bytes"] = path.stat().st_size
    result["evidence_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


if __name__ == "__main__":
    output = main()
    print(json.dumps(output, ensure_ascii=False, indent=2))
