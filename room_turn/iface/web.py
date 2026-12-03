"""FastAPI + Jinja 页面装配：今日客房、单房清单、验收和交房。"""
from __future__ import annotations

import csv
import io
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from room_turn.adapters.db import RevisionConflict, init_db, store
from room_turn.adapters.model_api import OpenAICompatibleClient
from room_turn.app import review_task
from room_turn.app.assistant import generate_draft
from room_turn.app.review import ReviewError, review_markdown
from room_turn.app.service import (
    apply_action,
    create_from_csv,
    create_week,
    execute,
    result_for,
    state_for,
)
from room_turn.domain.handover import (
    DomainError,
    build_report,
    export_markdown,
    export_rooms_csv,
    seed_state,
)
from room_turn.iface.config import PRODUCT
from room_turn.iface.settings_store import SettingsError, SettingsStore
from room_turn.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("ROOM_TURN_SETTINGS", str(ROOT / "data" / "settings.json")))
PHOTOS_DIR = ROOT / "data" / "photos"
SLUG = PRODUCT.get("slug") or "room-turn"
settings_store = SettingsStore(SETTINGS_PATH)
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass


def _local_dt(value: Any) -> str:
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(value or "")


TEMPLATES.env.filters["localdt"] = _local_dt

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def save_settings(display_name: str, unit: str) -> None:
    settings_store.save_profile(display_name, unit)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def _save_draft(text: str) -> dict[str, Any]:
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    draft_id = uuid4().hex[:12]
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    draft["draft_id"] = draft_id
    return draft


def _load_session(record_id: str) -> dict[str, Any] | None:
    record = store.get(record_id)
    if record is None or record["kind"] != "room-turn-session":
        return None
    return record


def _session_context(record: dict[str, Any], *, error: str = "", notice: str = "") -> dict[str, Any]:
    state = state_for(record)
    report = result_for(state)
    return {
        "rec": record, "state": state, "report": report,
        "revision": int((record.get("fields") or {}).get("revision", 1)),
        "error": error, "notice": notice,
    }


MAX_MEMO_TEXT = 6000


def _load_review(review_id: str) -> dict[str, Any] | None:
    record = store.get(review_id)
    if record is None or record["kind"] != "room-turn-review":
        return None
    return record


def _review_context(
    record: dict[str, Any], *, fields: dict[str, Any] | None = None, error: str = "",
    notice: str = "", saved: bool = False, conflict: bool = False,
) -> dict[str, Any]:
    values = dict(fields or record.get("fields") or {})
    return {
        "rec": record,
        "review": values,
        "revision": int(values.get("revision", 1)),
        "error": error,
        "notice": notice,
        "saved": saved,
        "conflict": conflict,
    }



def _room_context(record: dict[str, Any], room_id: str, *, error: str = "", notice: str = "") -> dict[str, Any]:
    state = state_for(record)
    report = result_for(state)
    room = next((item for item in report["rooms"] if item["id"] == room_id), None)
    if room is None:
        raise KeyError(room_id)
    return {
        "rec": record, "state": state, "report": report, "room": room,
        "revision": int((record.get("fields") or {}).get("revision", 1)),
        "error": error, "notice": notice,
    }


def _not_found(request: Request, message: str = "记录不存在"):
    return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": message}, status_code=404)


def _workbench_context(*, values: dict[str, Any] | None = None, error: str = "", draft: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "values": values or {},
        "draft": draft,
        "records": store.list("room-turn-session", 6),
        "sample": build_report(seed_state("2026-11-30")),
        "sample_fields": PRODUCT["sample"],
        "today": date.today().isoformat(),
        "error": error,
    }


def _save_photo(upload: UploadFile, record_id: str, room_id: str) -> str:
    filename = getattr(upload, "filename", "") or ""
    if not filename:
        return ""
    suffix = Path(filename).suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise DomainError("照片只支持 PNG、JPG 或 WebP")
    data = upload.file.read(6 * 1024 * 1024 + 1)
    if len(data) > 6 * 1024 * 1024:
        raise DomainError("照片不能超过 5 MB")
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff") or
            (data.startswith(b"RIFF") and data[8:12] == b"WEBP")):
        raise DomainError("照片内容不是有效的 PNG/JPG/WebP")
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{record_id}-{room_id}-{uuid4().hex[:8]}{suffix}"
    (PHOTOS_DIR / name).write_bytes(data)
    return name


async def _mutate(request: Request, record_id: str, action: str, room_id: str = "", extra: dict[str, Any] | None = None):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    form = await request.form()
    fields = {key: str(value) for key, value in form.items() if not hasattr(value, "filename")}
    fields.update(extra or {})
    if room_id:
        fields["room_id"] = room_id
    actor = str(form.get("actor") or "").strip()
    try:
        expected = int(fields.get("base_revision", "0") or 0)
        current = int((record.get("fields") or {}).get("revision", 0))
        if current != expected:
            message = f"页面已更新（{current}），请刷新后再提交。"
            context = _room_context(record, room_id, error=message) if room_id else _session_context(record, error=message)
            template = "room.html" if room_id else "session.html"
            return TEMPLATES.TemplateResponse(request, template, context, status_code=409)
        state = apply_action(state_for(record), action, fields, actor)
        result = result_for(state)
        store.update(record_id, expected, result["status"], {"state": state}, result)
    except RevisionConflict as exc:
        fresh = _load_session(record_id)
        if fresh is None:
            return _not_found(request)
        message = f"页面已更新（{exc.current}），请刷新后再提交。"
        context = _room_context(fresh, room_id, error=message) if room_id else _session_context(fresh, error=message)
        template = "room.html" if room_id else "session.html"
        return TEMPLATES.TemplateResponse(request, template, context, status_code=409)
    except Exception as exc:
        fresh = _load_session(record_id)
        if fresh is None:
            return _not_found(request)
        message = str(exc) if isinstance(exc, ValueError) else "保存失败，请刷新后重试。"
        context = _room_context(fresh, room_id, error=message) if room_id else _session_context(fresh, error=message)
        template = "room.html" if room_id else "session.html"
        return TEMPLATES.TemplateResponse(request, template, context, status_code=400)
    notice = ACTION_NOTICES.get(action, "已保存")
    if room_id:
        return RedirectResponse(f"/app/sessions/{record_id}/rooms/{room_id}?notice={quote(notice)}", status_code=303)
    return RedirectResponse(f"/app/sessions/{record_id}?notice={quote(notice)}", status_code=303)


ACTION_NOTICES = {
    "start": "清洁已开始",
    "check": "清洁项已记录",
    "inspect": "验收结果已记录",
    "duplicate": "重复签到已核对",
    "handover": "客房已交房",
    "reopen": "已退回返工",
    "room": "房间已加入",
}


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    sample = build_report(seed_state("2026-11-30"))
    return TEMPLATES.TemplateResponse(request, "landing.html", {"sample": sample})


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    draft = None
    vals: dict[str, Any] = {}
    draft_id = request.query_params.get("draft")
    if draft_id:
        rec = store.get(draft_id)
        if rec and rec["kind"] == "assistant-draft":
            draft = rec
            vals = rec["fields"]
    return TEMPLATES.TemplateResponse(request, "workbench.html", _workbench_context(values=vals, draft=draft))


@app.post("/app/sessions/sample")
async def create_sample(request: Request, turn_date: str = Form("")):
    try:
        data = create_week("sample", turn_date)
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(request, "workbench.html",
                                          _workbench_context(values={"turn_date": turn_date}, error=str(exc)), status_code=400)
    store.save("room-turn-session", data["status"], data["fields"], data["result"], data["id"])
    return RedirectResponse(f"/app/sessions/{data['id']}", status_code=303)


@app.post("/app/sessions/blank")
async def create_blank(request: Request, turn_date: str = Form("")):
    try:
        data = create_week("blank", turn_date)
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(request, "workbench.html",
                                          _workbench_context(values={"turn_date": turn_date}, error=str(exc)), status_code=400)
    store.save("room-turn-session", data["status"], data["fields"], data["result"], data["id"])
    return RedirectResponse(f"/app/sessions/{data['id']}", status_code=303)


@app.post("/app/sessions/import")
async def create_import(
    request: Request,
    rooms: str = Form(""),
    checks: str = Form(""),
    now: str = Form(""),
    turn_date: str = Form(""),
):
    values = {"rooms": rooms, "checks": checks, "now": now, "turn_date": turn_date}
    try:
        data = create_from_csv(values, turn_date)
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(request, "workbench.html",
                                          _workbench_context(values=values, error=str(exc)), status_code=400)
    store.save("room-turn-session", data["status"], data["fields"], data["result"], data["id"])
    return RedirectResponse(f"/app/sessions/{data['id']}", status_code=303)


@app.get("/app/sessions/{record_id}", response_class=HTMLResponse)
def session_page(request: Request, record_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    return TEMPLATES.TemplateResponse(request, "session.html", _session_context(
        record, notice=request.query_params.get("notice", ""), error=request.query_params.get("error", ""),
    ))


def _session_token(record: dict[str, Any]) -> str:
    return str(int((record.get("fields") or {}).get("revision", 1)))


def _drive_task(state: dict[str, Any], record: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    state = review_task.drive(state, record, build_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review["revision"] = 1
    review_id = f"review-{state['task_id']}"
    store.save(
        "room-turn-review", "reviewed", review,
        {"status": "reviewed", "summary": review["summary"], "severity_label": review["severity_label"]},
        review_id,
    )
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/sessions/{record_id}/review", response_class=HTMLResponse)
def review_consent(request: Request, record_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    revision = int((record.get("fields") or {}).get("revision", 1))
    return TEMPLATES.TemplateResponse(
        request, "review_consent.html",
        {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": request.query_params.get("error", "")},
    )


@app.post("/app/sessions/{record_id}/review")
async def review_start(request: Request, record_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    form = await request.form()
    revision = int((record.get("fields") or {}).get("revision", 1))
    if str(form.get("confirm_send") or "") not in {"yes", "on", "1"}:
        return TEMPLATES.TemplateResponse(
            request, "review_consent.html",
            {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": "请先勾选发送范围确认，再开始 AI 复核。"},
            status_code=400,
        )
    try:
        expected = int(str(form.get("base_revision") or "0") or 0)
    except ValueError:
        return TEMPLATES.TemplateResponse(
            request, "review_consent.html",
            {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": "页面 revision 无效，请刷新后重试。"},
            status_code=400,
        )
    if expected != revision:
        return TEMPLATES.TemplateResponse(
            request, "session.html",
            _session_context(record, error=f"页面已更新（{revision}），请刷新后再发起复核。"),
            status_code=409,
        )
    try:
        config = settings_store.ai_config()
        if config is None or str(form.get("config_fingerprint") or "") != review_task.config_fingerprint(config):
            return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(
            request, "review_consent.html",
            {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": str(exc)},
            status_code=400,
        )
    if config is None:
        return TEMPLATES.TemplateResponse(
            request, "review_consent.html",
            {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": "尚未保存完整的 Base URL、模型名和 Key；先到模型设置完成配置。"},
            status_code=400,
        )
    try:
        token = _session_token(record)
        state = review_task.new_task(record, config, f"review:{record_id}:{token}", token)
        state, _created = review_task.create_task(state)
        if state["status"] == "done":
            return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
        state = await run_in_threadpool(_drive_task, state, record, config)
        if state["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    except (ModelError, ReviewError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return TEMPLATES.TemplateResponse(
            request, "review_consent.html",
            {"rec": record, "revision": revision, "ai": settings_store.ai_view(), "error": message},
            status_code=400,
        )


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return _not_found(request)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/sessions", status_code=303)
    record = _load_session(str(state["run_id"]))
    config = settings_store.ai_config()
    if record is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state

    try:
        state = _drive_task(state, record, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/sessions", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_md(review_id: str):
    record = _load_review(review_id)
    if record is None:
        return PlainTextResponse("复核记录不存在", status_code=404)
    return PlainTextResponse(
        review_markdown(record["fields"]), media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="room-turn-review-{review_id}.md"'},
    )


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_page(request: Request, review_id: str):
    record = _load_review(review_id)
    if record is None:
        return _not_found(request, "复核记录不存在")
    return TEMPLATES.TemplateResponse(
        request, "review.html",
        _review_context(
            record,
            notice="交房处置备忘录已保存" if request.query_params.get("saved") == "1" else "",
            saved=request.query_params.get("saved") == "1",
        ),
    )


@app.post("/app/reviews/{review_id}/memo")
async def review_save_memo(request: Request, review_id: str):
    record = _load_review(review_id)
    if record is None:
        return _not_found(request, "复核记录不存在")
    form = await request.form()
    title = str(form.get("memo_title") or "").strip()[:160]
    body = str(form.get("memo_body") or "").strip()
    try:
        expected = int(str(form.get("expected_revision") or "0") or 0)
    except ValueError:
        return TEMPLATES.TemplateResponse(
            request, "review.html",
            _review_context(record, error="页面 revision 无效，请刷新后重试。"),
            status_code=400,
        )
    if not title or not body:
        return TEMPLATES.TemplateResponse(
            request, "review.html",
            _review_context(record, error="备忘录标题和正文都不能为空。"),
            status_code=400,
        )
    fields = dict(record.get("fields") or {})
    memo = dict(fields.get("memo") or {})
    memo["title"] = title
    memo["body"] = body[:MAX_MEMO_TEXT]
    memo["edited_at"] = datetime.now().astimezone().isoformat()
    fields["memo"] = memo
    result = dict(record.get("result") or {})
    try:
        store.update(review_id, expected, "reviewed", fields, result)
    except RevisionConflict as exc:
        fresh = _load_review(review_id)
        if fresh is None:
            return _not_found(request, "复核记录不存在")
        fresh_fields = dict(fresh.get("fields") or {})
        fresh_memo = dict(fresh_fields.get("memo") or {})
        fresh_memo["title"] = title
        fresh_memo["body"] = body[:MAX_MEMO_TEXT]
        fresh_fields["memo"] = fresh_memo
        return TEMPLATES.TemplateResponse(
            request, "review.html",
            _review_context(
                fresh, fields=fresh_fields,
                error=f"页面已更新（{exc.current}），本次编辑已保留；可直接再次保存。",
                conflict=True,
            ),
            status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)



@app.get("/app/sessions/{record_id}/rooms/{room_id}", response_class=HTMLResponse)
def room_page(request: Request, record_id: str, room_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    try:
        context = _room_context(record, room_id, notice=request.query_params.get("notice", ""), error=request.query_params.get("error", ""))
    except KeyError:
        return _not_found(request, "房间不存在")
    return TEMPLATES.TemplateResponse(request, "room.html", context)


@app.post("/app/sessions/{record_id}/rooms")
async def add_room(request: Request, record_id: str):
    return await _mutate(request, record_id, "room")


@app.post("/app/sessions/{record_id}/rooms/{room_id}/start")
async def start_room(request: Request, record_id: str, room_id: str):
    return await _mutate(request, record_id, "start", room_id)


@app.post("/app/sessions/{record_id}/rooms/{room_id}/check")
async def check_room_item(request: Request, record_id: str, room_id: str):
    return await _mutate(request, record_id, "check", room_id)


@app.post("/app/sessions/{record_id}/rooms/{room_id}/inspect")
async def inspect(request: Request, record_id: str, room_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    form = await request.form()
    photo_name = ""
    upload = form.get("photo")
    if isinstance(upload, UploadFile) and upload.filename:
        try:
            photo_name = _save_photo(upload, record_id, room_id)
        except DomainError as exc:
            return TEMPLATES.TemplateResponse(request, "room.html",
                                              _room_context(record, room_id, error=str(exc)), status_code=400)
    return await _mutate(request, record_id, "inspect", room_id, {"photo": photo_name})


@app.post("/app/sessions/{record_id}/rooms/{room_id}/duplicate")
async def duplicate(request: Request, record_id: str, room_id: str):
    return await _mutate(request, record_id, "duplicate", room_id)


@app.post("/app/sessions/{record_id}/rooms/{room_id}/handover")
async def handover_room(request: Request, record_id: str, room_id: str):
    return await _mutate(request, record_id, "handover", room_id)


@app.post("/app/sessions/{record_id}/rooms/{room_id}/reopen")
async def reopen_room(request: Request, record_id: str, room_id: str):
    return await _mutate(request, record_id, "reopen", room_id)


@app.get("/app/sessions/{record_id}/handover", response_class=HTMLResponse)
def handover_page(request: Request, record_id: str):
    record = _load_session(record_id)
    if record is None:
        return _not_found(request)
    return TEMPLATES.TemplateResponse(request, "handover.html", _session_context(record))


@app.get("/app/sessions/{record_id}/handover.csv")
def handover_csv(record_id: str):
    record = _load_session(record_id)
    if record is None:
        return PlainTextResponse("记录不存在", status_code=404)
    report = result_for(state_for(record))
    return PlainTextResponse(export_rooms_csv(report), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="room-turn-{record_id}.csv"'})


@app.get("/app/sessions/{record_id}/handover.md")
def handover_md(record_id: str):
    record = _load_session(record_id)
    if record is None:
        return PlainTextResponse("记录不存在", status_code=404)
    report = result_for(state_for(record))
    return PlainTextResponse(export_markdown(report), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="room-turn-{record_id}.md"'})


@app.get("/photos/{name}")
def photo(name: str):
    if Path(name).name != name:
        return PlainTextResponse("照片不存在", status_code=404)
    path = PHOTOS_DIR / name
    if not path.is_file():
        return PlainTextResponse("照片不存在", status_code=404)
    return FileResponse(path)


@app.get("/app/records", response_class=HTMLResponse)
def records(request: Request):
    sessions = store.list("room-turn-session", 40)
    legacy = store.list("room-turn", 20)
    return TEMPLATES.TemplateResponse(request, "records.html", {"sessions": sessions, "legacy": legacy})


# ---- v0.1.1 CSV 工作台，保留旧链接和 CLI 兼容 ----
@app.post("/app/run")
async def run_product(request: Request):
    form = await request.form()
    fields: dict[str, Any] = {}
    for item in PRODUCT["fields"]:
        name = item["name"]
        if item.get("type") == "file":
            upload = form.get(name)
            filename = getattr(upload, "filename", "") if upload is not None else ""
            fields[name] = {"filename": filename, "size": 0} if filename else ""
        else:
            fields[name] = str(form.get(name, ""))
    try:
        data = execute(fields)
        store.save("room-turn", data["status"], data["fields"], data["result"], data["id"])
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(request, "index.html", {
            "values": fields, "records": store.list("room-turn", 6), "draft": None, "error": str(exc),
        }, status_code=400)
    return RedirectResponse(f"/app/records/{data['id']}", status_code=303)


@app.get("/app/records/{record_id}.md", response_class=PlainTextResponse)
def export_md(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    if rec["kind"] == "room-turn-session":
        return RedirectResponse(f"/app/sessions/{record_id}/handover.md", status_code=303)
    return PlainTextResponse(_legacy_markdown(rec), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'})


@app.get("/app/records/{record_id}.csv", response_class=PlainTextResponse)
def export_csv(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    if rec["kind"] == "room-turn-session":
        return RedirectResponse(f"/app/sessions/{record_id}/handover.csv", status_code=303)
    content = rec["result"].get("artifact", {}).get("content", "")
    if not content:
        rows = [{"label": m["label"], "value": m["value"]} for m in rec["result"].get("metrics", [])]
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=["label", "value"])
        writer.writeheader()
        writer.writerows(rows)
        content = out.getvalue()
    return PlainTextResponse(content, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.csv"'})


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def record_detail(request: Request, record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return _not_found(request)
    if rec["kind"] == "room-turn-session":
        return RedirectResponse(f"/app/sessions/{record_id}", status_code=303)
    return TEMPLATES.TemplateResponse(request, "record.html", {"rec": rec})


def _legacy_markdown(rec: dict[str, Any]) -> str:
    lines = [f"# {rec['result']['title']}", "", rec["result"]["summary"], ""]
    for m in rec["result"].get("metrics", []):
        lines.append(f"- **{m['label']}**：{m['value']}")
    for section in rec["result"].get("sections", []):
        lines += ["", f"## {section['heading']}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(section["columns"]) + " |")
            lines.append("| " + " | ".join("---" for _ in section["columns"]) + " |")
            for row in section["rows"]:
                lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
    return "\n".join(lines) + "\n"


@app.get("/app/assistant")
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "assistant.html", {
        "p": PRODUCT, "ai": settings_store.ai_view(), "text": "", "proposal": None, "draft_id": "", "error": "",
    })


@app.post("/app/assistant")
def assistant_run(request: Request, text: str = Form("")):
    try:
        draft = _save_draft(text)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {
            "p": PRODUCT, "ai": settings_store.ai_view(), "text": text, "proposal": None, "draft_id": "", "error": str(exc),
        })
    except ModelError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {
            "p": PRODUCT, "ai": settings_store.ai_view(), "text": text, "proposal": None, "draft_id": "", "error": exc.message,
        })
    return TEMPLATES.TemplateResponse(request, "assistant.html", {
        "p": PRODUCT, "ai": settings_store.ai_view(), "text": text, "proposal": draft, "draft_id": draft["draft_id"], "error": "",
    })


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(request, "me.html", {"settings": load_settings()})


@app.get("/app/settings")
def settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(request, "settings.html", {
        "p": PRODUCT, "settings": load_settings(), "ai": settings_store.ai_view(), "saved": bool(saved),
    })


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("间")):
    save_settings(display_name, unit)
    return RedirectResponse("/app/settings?saved=1", status_code=303)


@app.get("/app/settings/ai")
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(request, "settings_ai.html", {
        "p": PRODUCT, "ai": settings_store.ai_view(), "error": "", "saved": bool(saved),
    })


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test")
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {
            "p": PRODUCT, "ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False,
        })
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {
            "p": PRODUCT, "ai": settings_store.ai_view(), "error": message, "saved": False,
        })
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {})


