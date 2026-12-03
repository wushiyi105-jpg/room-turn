from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

import room_turn.iface.web as web
from room_turn.adapters.db import RevisionConflict
from room_turn.app.review import ReviewError, build_context, execute_tool, review_markdown, run_review
from room_turn.domain.handover import build_report, seed_state
from room_turn.iface.web import app


def _fp() -> str:
    from room_turn.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})


class FakeClient:
    def plan_trace(self, context: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
        if context["counts"]["blocked"]:
            if len(history) == 1:
                return {"action": "blocked_rooms", "args": {}, "reason": "先看阻塞房间"}
            if len(history) == 2:
                return {"action": "room_context", "args": {"room_id": "R-102"}, "reason": "核对返工房"}
            if len(history) == 3:
                return {"action": "handover_basis", "args": {}, "reason": "再看交房规则"}
            return {"action": "finish", "args": {}, "reason": "资料足够"}
        return {"action": "finish", "args": {}, "reason": "今天没有阻塞"}

    def judge_trace(self, context: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
        counts = context["counts"]
        severity = "high" if counts["blocked"] else ("medium" if counts["due_soon"] else "none")
        categories = ["返工", "待检查"] if counts["blocked"] else ["已交房"]
        return {
            "severity": severity,
            "categories": categories,
            "rationale": (
                f"今天 {counts['rooms']} 间客房，{counts['blocked']} 间有阻塞，"
                f"{counts['ready']} 间可交房，{counts['handed']} 间已交房。"
            ),
            "citations": [
                {"source": "metric:返工", "label": "返工"},
                {"source": "room:R-102.blockers", "label": "102 阻塞"},
                {"source": "tool:2", "label": "阻塞清单"},
            ],
            "uncertainties": ["实际房间状态、客人是否到店和清洁质量未验证"],
        }

    def explain_trace(
        self,
        context: dict[str, Any],
        history: list[dict[str, Any]],
        judgment: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "summary": "先处理 102 返工和 105 重复签到，再按入住时间交房。",
            "points": ["102 上次验收未通过，先复验；105 先核对实际入住人。"],
            "citations": [{"source": "metric:临近入住", "label": "临期"}],
            "uncertainty": "实际房间和现场照片未验证",
        }

    def generate_memo(
        self,
        context: dict[str, Any],
        history: list[dict[str, Any]],
        judgment: dict[str, Any],
        explanation: dict[str, Any],
    ) -> dict[str, Any]:
        counts = context["counts"]
        return {
            "title": "今日交房处置备忘录（草稿）",
            "body": (
                f"今天 {counts['rooms']} 间客房，{counts['blocked']} 间有阻塞，"
                f"{counts['ready']} 间可交房，{counts['handed']} 间已交房。\n"
                "102 先复验，105 先核对重复签到。"
            ),
            "citations": [{"source": "metric:返工", "label": "返工"}],
        }

    def propose_fields(self, text: str) -> dict[str, Any]:
        return {"fields": {}, "missing": [], "notes": []}

    def test_connection(self) -> None:
        return None


class FakeSettings:
    def ai_config(self) -> dict[str, str]:
        return {"base_url": "http://stub/v1", "model": "stub-model", "api_key": "sk-test"}

    def ai_view(self) -> dict[str, Any]:
        return {"base_url": "http://stub/v1", "model": "stub-model", "configured": True, "verified": True}


class MemoryStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def save(self, kind: str, status: str, fields: dict[str, Any], result: dict[str, Any], record_id: str) -> str:
        self.rows[record_id] = {
            "id": record_id,
            "kind": kind,
            "status": status,
            "fields": copy.deepcopy(fields),
            "result": copy.deepcopy(result),
            "created_at": "2026-12-02T00:00:00+00:00",
            "updated_at": "2026-12-02T00:00:00+00:00",
        }
        return record_id

    def get(self, record_id: str) -> dict[str, Any] | None:
        row = self.rows.get(record_id)
        return copy.deepcopy(row) if row else None

    def update(
        self, record_id: str, expected_revision: int, status: str, fields: dict[str, Any], result: dict[str, Any]
    ) -> int:
        row = self.rows.get(record_id)
        if row is None:
            raise KeyError(record_id)
        current = int(row["fields"].get("revision", 0))
        if current != expected_revision:
            raise RevisionConflict(current)
        next_fields = copy.deepcopy(fields)
        next_fields["revision"] = current + 1
        row["fields"] = next_fields
        row["result"] = copy.deepcopy(result)
        return current + 1

    def list(self, kind: str, limit: int = 20) -> list[dict[str, Any]]:
        return []


def _record(clean: bool = False) -> dict[str, Any]:
    state = seed_state()
    if clean:
        for index, room in enumerate(state["rooms"], 1):
            room["status"] = "handed"
            room["handed_at"] = state["as_of"]
            room["handed_by"] = "本机前台"
            room["duplicate_checkin"] = False
            room["duplicate_resolved_at"] = ""
            for item in room["items"]:
                item["result"] = "pass"
                item["checked_at"] = state["as_of"]
            room["inspections"] = [
                {
                    "id": f"INSP-CLEAN-{index}",
                    "at": state["as_of"],
                    "by": "本机主管",
                    "result": "pass",
                    "note": "",
                    "photo": "",
                }
            ]
    return {"id": "rec-test", "fields": {"revision": 1, "state": state}}


def test_context_excludes_notes_and_rejects_arbitrary_rooms():
    context = build_context(_record())
    assert context["counts"]["rooms"] == 5
    assert context["counts"]["blocked"] == 4
    assert context["counts"]["ready"] == 1
    assert "镜面有水渍" not in str(context)
    assert context["counts"]["duplicate_open"] == 1
    blocked = execute_tool("blocked_rooms", {}, context)
    assert blocked["count"] == 4
    room = execute_tool("room_context", {"room_id": "R-102"}, context)
    assert "返工" in room["summary"]
    with pytest.raises(ReviewError):
        execute_tool("room_context", {"room_id": "/etc/passwd"}, context)
    with pytest.raises(ReviewError):
        execute_tool("day_context", {"path": "/etc/passwd"}, context)


def test_run_review_high_risk_and_export():
    review = run_review(_record(), FakeClient(), "stub-model")
    assert review["judgment"]["severity"] == "high"
    assert [item["tool"] for item in review["tool_trace"]] == [
        "day_context",
        "blocked_rooms",
        "room_context",
        "handover_basis",
        "finish",
    ]
    assert review["stop_reason"] == "finished"
    assert review["metrics"][0]["label"] == "今日客房"
    assert any("阻塞" in item for item in review["judgment"]["uncertainties"])
    assert "待处理" in review["memo"]["body"]
    assert "复核边界" in review["memo"]["body"]
    markdown = review_markdown(review)
    assert "## 工具轨迹" in markdown
    assert "room:R-102.blockers" in markdown
    assert "102" in markdown


def test_clean_day_finishes_after_context():
    review = run_review(_record(clean=True), FakeClient(), "stub-model")
    assert review["counts"]["blocked"] == 0
    assert review["counts"]["due_soon"] == 0
    assert review["judgment"]["severity"] == "none"
    assert [item["tool"] for item in review["tool_trace"]] == ["day_context", "finish"]
    assert review["memo"]["pending_notice"] == ""


def test_review_web_consent_save_conflict_and_markdown(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(web, "store", store)
    monkeypatch.setattr(web, "settings_store", FakeSettings())
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeClient())
    client = TestClient(app)

    state = seed_state()
    store.save("room-turn-session", "partial", {"revision": 1, "state": state}, build_report(state), "src1")

    consent = client.get("/app/sessions/src1/review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text
    assert "不会发送" in consent.text

    missing = client.post("/app/sessions/src1/review", data={"confirm_send": "", "base_revision": "1"})
    assert missing.status_code == 400

    started = client.post(
        "/app/sessions/src1/review",
        data={"confirm_send": "yes", "config_fingerprint": _fp(), "base_revision": "1"},
        follow_redirects=False,
    )
    assert started.status_code == 303
    review_url = started.headers["location"]
    review_id = review_url.rsplit("/", 1)[-1]

    page = client.get(review_url)
    assert page.status_code == 200
    assert "高风险" in page.text
    assert "工具轨迹" in page.text
    assert "保存备忘录" in page.text
    assert "metric:返工" in page.text

    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_title": "今日交房处置", "memo_body": "人工确认：先复验 102。", "expected_revision": "1"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert saved.headers["location"].endswith("?saved=1")
    saved_page = client.get(saved.headers["location"])
    assert "交房处置备忘录已保存" in saved_page.text
    assert "人工确认：先复验 102。" in saved_page.text

    conflict = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_title": "今日交房处置", "memo_body": "旧页面这次编辑不能丢。", "expected_revision": "1"},
    )
    assert conflict.status_code == 409
    assert "页面已更新" in conflict.text
    assert "旧页面这次编辑不能丢。" in conflict.text
    assert 'name="expected_revision" value="2"' in conflict.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_title": "今日交房处置", "memo_body": "旧页面这次编辑不能丢。", "expected_revision": "2"},
        follow_redirects=False,
    )
    assert recovered.status_code == 303

    exported = client.get(f"/app/reviews/{review_id}.md")
    assert exported.status_code == 200
    assert "旧页面这次编辑不能丢。" in exported.text
    assert "## 工具轨迹" in exported.text


class FeedbackClient(FakeClient):
    """同一条班次里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "day_context":
            return {"action": "blocked_rooms", "args": {}, "reason": "先读阻塞房间"}
        if last["tool"] == "blocked_rooms":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "阻塞清单读取失败，停止并请人工确认"}
            ids = last.get("result", {}).get("priority_room_ids") or []
            if ids:
                return {"action": "room_context", "args": {"room_id": ids[0]}, "reason": "读到阻塞，核对第一间"}
            return {"action": "finish", "args": {}, "reason": "工具返回无阻塞，结束"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import room_turn.app.review as review_mod

    record = _record()
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "blocked_rooms":
            if mode["value"] == "error":
                raise review_mod.ReviewError("阻塞清单暂时不可读")
            if mode["value"] == "clean":
                return {
                    "blocked": [],
                    "count": 0,
                    "priority_room_ids": [],
                    "summary": "今天没有阻塞房间。",
                    "limits": "",
                }
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackClient()

    dirty = run_review(record, model, "fake")
    assert dirty["tool_trace"][1]["tool"] == "blocked_rooms"
    assert dirty["tool_trace"][2]["tool"] == "room_context"
    assert dirty["tool_trace"][2]["args"]["room_id"] == dirty["tool_trace"][1]["result"]["priority_room_ids"][0]

    mode["value"] = "clean"
    clean = run_review(record, model, "fake")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "finish"

    mode["value"] = "error"
    failed = run_review(record, model, "fake")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
