"""Local OpenAI-compatible test double for Room Turn AI review evidence.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Room Turn 交房复核规划器" in system:
        context = payload.get("context") or {}
        history = payload.get("history") or []
        counts = context.get("counts") or {}
        last = history[-1] if history else {}
        tool = last.get("tool")
        if tool == "day_context":
            action = "blocked_rooms" if counts.get("blocked") else "finish"
        elif tool == "blocked_rooms":
            action = "room_context" if counts.get("blocked") else "finish"
        elif tool == "room_context":
            action = "handover_basis"
        else:
            action = "finish"
        args: dict = {}
        if action == "room_context":
            blocked = context.get("rooms") or []
            first = next((room for room in blocked if room.get("blockers")), None)
            args = {"room_id": first["room_id"] if first else "R-102"}
        return {"action": action, "args": args, "reason": f"根据 {tool} 的真实返回继续"}
    if "Room Turn 交房风险判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        severity = "high" if counts.get("blocked") else ("medium" if counts.get("due_soon") else "none")
        categories = []
        if counts.get("blocked"):
            categories.extend(["返工", "待检查"])
        if counts.get("duplicate_open"):
            categories.append("重复签到")
        if counts.get("early_pending"):
            categories.append("早到")
        if not categories:
            categories.append("已交房")
        return {
            "severity": severity,
            "categories": categories,
            "rationale": (
                f"今天 {counts.get('rooms', 0)} 间客房，{counts.get('blocked', 0)} 间有阻塞，"
                f"{counts.get('ready', 0)} 间可交房，{counts.get('handed', 0)} 间已交房；"
                + ("不能按原计划直接交房。" if counts.get("blocked") else "交房前仍需核对现场。")
            ),
            "citations": [
                {"source": "metric:返工", "label": "返工"},
                {"source": "metric:临近入住", "label": "临近入住"},
                {"source": "room:R-102.blockers", "label": "102 阻塞"},
                {"source": "tool:2", "label": "阻塞清单"},
            ],
            "uncertainties": ["实际房间状态、客人是否到店和清洁质量未验证"],
        }
    if "Room Turn 交房结果解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        blocked = [room for room in context.get("rooms", []) if room.get("blockers")]
        names = "、".join(f"{room['room']}（{'；'.join(room['blockers'])}）" for room in blocked[:3])
        return {
            "summary": "先把返工、待检查、重复签到处理完，再按入住时间交房。",
            "points": [
                f"今天 {counts.get('rooms', 0)} 间客房，{counts.get('blocked', 0)} 间有阻塞，"
                f"{counts.get('ready', 0)} 间可交房，{counts.get('handed', 0)} 间已交房。",
                f"需要重点处理：{names if names else '没有阻塞，直接进入交房前核对'}。",
            ],
            "citations": [
                {"source": "metric:返工", "label": "返工"},
                {"source": "room:R-102.blockers", "label": "102 阻塞"},
            ],
            "uncertainty": "实际房间状态、现场照片和清洁质量未验证",
        }
    if "Room Turn 交房处置备忘录" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        blocked = [room for room in context.get("rooms", []) if room.get("blockers")]
        blocked_text = "；".join(
            f"{room['room']}：{'；'.join(room['blockers'])}" for room in blocked
        ) or "无阻塞"
        return {
            "title": "今日交房处置备忘录（草稿）",
            "body": (
                f"一、交房日期：{(context.get('source') or {}).get('turn_date') or context.get('turn_date')}，"
                f"记录 {context.get('record_id', '')}。\n"
                f"二、结果：{counts.get('rooms', 0)} 间客房，{counts.get('blocked', 0)} 间有阻塞，"
                f"{counts.get('ready', 0)} 间可交房，{counts.get('handed', 0)} 间已交房，"
                f"{counts.get('due_soon', 0)} 间临近入住。\n"
                f"三、阻塞：{blocked_text}。\n"
                "四、处置：102 先复验，105 先核对重复签到，103 先确认早到安排。\n"
                "五、待核实：实际房间状态、客人是否到店、现场照片和清洁质量。"
            ),
            "citations": [
                {"source": "metric:返工", "label": "返工"},
                {"source": "room:R-102.blockers", "label": "102 阻塞"},
            ],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "RoomTurnLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8812)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
