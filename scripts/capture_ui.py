"""Capture Room Turn v0.1.3 UI evidence with Edge + Playwright.

Run the local server separately against a disposable DB, then:
    python scripts/capture_ui.py --base-url http://127.0.0.1:8791

It drives the real sample flow (sample day -> room checks -> handover ->
photo inspection -> conflict/validation errors), stores 18 screenshots,
CSV/Markdown exports, a photo response and the final session JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import struct
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "assets" / "shots"
EVIDENCE = ROOT / "assets" / "evidence"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SAMPLE_PHOTO = EVIDENCE / "sample-anomaly.png"
DB_PATH = ROOT / "data" / "room-turn-ui.db"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    return struct.unpack(">II", header[16:24])


def snap(page, name: str, *, width: int, height: int, full_page: bool = True, note: str = "") -> dict:
    page.set_viewport_size({"width": width, "height": height})
    page.add_style_tag(content=".top{position:static!important}")
    page.wait_for_timeout(250)
    overflow = page.evaluate(
        "() => ({inner: window.innerWidth, doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})"
    )
    path = SHOTS / f"room-turn-v0.1.3-{name}.png"
    page.screenshot(path=str(path), full_page=full_page)
    image_w, image_h = png_size(path)
    return {
        "name": name,
        "title": page.title(),
        "url": page.url,
        "note": note,
        "viewport": f"{width}x{height}",
        "full_page": full_page,
        "image_width": image_w,
        "image_height": image_h,
        "bytes": path.stat().st_size,
        "sha256": sha(path),
        "horizontal_overflow": overflow["doc"] > overflow["inner"] + 1,
        "scroll_width": overflow["doc"],
        "inner_width": overflow["inner"],
    }


def wait(page):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(150)


def navigate(page, url: str) -> int:
    response = page.goto(url, wait_until="networkidle")
    return response.status if response else 0


def submit(page, selector: str) -> int:
    with page.expect_navigation(wait_until="networkidle") as info:
        page.click(selector)
    response = info.value
    return response.status if response else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8791")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for old in SHOTS.glob("room-turn-v0.1.3-*.png"):
        old.unlink()
    if not SAMPLE_PHOTO.exists():
        raise SystemExit(f"missing sample photo: {SAMPLE_PHOTO}")

    captures: list[dict] = []
    checks: list[dict] = []
    errors: dict[str, dict] = {}
    initial_report = None
    final_report = None

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=EDGE, headless=True)
        context = browser.new_context(locale="zh-CN", timezone_id="Asia/Shanghai")
        page = context.new_page()

        status = navigate(page, f"{base}/")
        checks.append({"url": "/", "status": status, "expect": 200})
        captures.append(snap(page, "landing-1280", width=1280, height=900,
                             note="落地页；样例 5 间房，2 临近入住 / 1 返工 / 1 可交 / 1 重复签到。"))

        status = navigate(page, f"{base}/app")
        checks.append({"url": "/app", "status": status, "expect": 200})
        status = submit(page, "form[action='/app/sessions/sample'] button")
        checks.append({"url": "POST /app/sessions/sample (followed)", "status": status, "expect": 200})
        wait(page)
        sample_url = page.url
        sid = sample_url.rstrip("/").split("/")[-1]

        status = navigate(page, f"{base}/app")
        checks.append({"url": "/app (recent)", "status": status, "expect": 200})
        captures.append(snap(page, "workbench-1280", width=1280, height=900,
                             note="建单工作台；最近日单已出现，样例日可从按钮打开。"))

        status = navigate(page, sample_url)
        checks.append({"url": f"/app/sessions/{sid}", "status": status, "expect": 200})
        captures.append(snap(page, "session-1280", width=1280, height=900,
                             note="今日客房；按入住时间排房，显示剩余时间、进度、验收次数与阻塞。"))
        initial_report = read_session(sid)

        for room, name, note in [
            ("R-103", "room-103-1280", "103 早到：14:40 入住，仅剩 50 分钟，2 项待检查。"),
            ("R-102", "room-102-rework-1280", "102 上次验收失败：返工次数 1，保留 fail 检查。"),
            ("R-105", "room-105-duplicate-1280", "105 重复签到：未核对前交房阻塞。"),
        ]:
            status = navigate(page, f"{base}/app/sessions/{sid}/rooms/{room}")
            checks.append({"url": f"/app/sessions/{sid}/rooms/{room}", "status": status, "expect": 200})
            captures.append(snap(page, name, width=1280, height=900, note=note))

        status = navigate(page, f"{base}/app/sessions/{sid}/rooms/R-101")
        checks.append({"url": f"/app/sessions/{sid}/rooms/R-101", "status": status, "expect": 200})
        status = submit(page, "form[action$='/R-101/handover'] button")
        checks.append({"url": "POST /R-101/handover", "status": status, "expect": 200})
        wait(page)
        captures.append(snap(page, "session-confirmed-1280", width=1280, height=900,
                             note="101 已交房；房间卡出现交房人/时间并锁定。"))

        status = navigate(page, f"{base}/app/sessions/{sid}/rooms/R-103")
        checks.append({"url": "R-103 before blocked inspect", "status": status, "expect": 200})
        with page.expect_navigation(wait_until="networkidle") as info:
            page.click("form[action$='/inspect'] button[type='submit']")
        response = info.value
        blocked_status = response.status if response else 0
        checks.append({"url": "POST /R-103/inspect (pending items)", "status": blocked_status, "expect": 400})
        errors["blocked_400"] = {
            "status": blocked_status,
            "url": page.url,
            "text": page.locator(".alert").inner_text() if page.locator(".alert").count() else "",
        }
        captures.append(snap(page, "blocked-400-1280", width=1280, height=900,
                             note="103 必要项未完成时提交通过验收：400 保留页并提示具体未通过项。"))

        navigate(page, f"{base}/app/sessions/{sid}/rooms/R-102")
        page.fill("textarea[name='note']", "镜面已抛光，复验通过（样例照片）。")
        page.set_input_files("input[name='photo']", str(SAMPLE_PHOTO))
        page.select_option("select[name='result']", "pass")
        with page.expect_navigation(wait_until="networkidle") as info:
            page.click("form[action$='/inspect'] button[type='submit']")
        response = info.value
        photo_status = response.status if response else 0
        checks.append({"url": "POST /R-102/inspect (photo)", "status": photo_status, "expect": 200})
        wait(page)
        photo_href = page.locator("a.photo-link").first.get_attribute("href")
        photo_resp = context.request.get(f"{base}{photo_href}")
        checks.append({"url": photo_href, "status": photo_resp.status, "expect": 200})
        photo_bytes = photo_resp.body()
        (EVIDENCE / "room-turn-v0.1.3-uploaded-photo.png").write_bytes(photo_bytes)
        captures.append(snap(page, "room-102-photo-1280", width=1280, height=900,
                             note="102 上传验收照片后通过复验：fail+pass 两条记录，照片可回看。"))

        navigate(page, f"{base}/app/sessions/{sid}/rooms/R-103")
        page.evaluate("() => document.querySelectorAll(\"input[name='base_revision']\").forEach(el => el.value = '1')")
        with page.expect_navigation(wait_until="networkidle") as info:
            page.click("form[action$='/start'] button")
        response = info.value
        stale_status = response.status if response else 0
        checks.append({"url": "POST /R-103/start (stale revision=1)", "status": stale_status, "expect": 409})
        errors["stale_409"] = {
            "status": stale_status,
            "url": page.url,
            "text": page.locator(".alert").inner_text() if page.locator(".alert").count() else "",
        }
        captures.append(snap(page, "stale-409-1280", width=1280, height=900,
                             note="旧 revision=1 提交：409 页面已更新，不静默覆盖。"))

        final_report = read_session(sid)
        status = navigate(page, f"{base}/app/sessions/{sid}/handover")
        checks.append({"url": f"/app/sessions/{sid}/handover", "status": status, "expect": 200})
        captures.append(snap(page, "handover-1280", width=1280, height=900,
                             note="可打印交房单；101 已交房、102 待交房，未交房原因与签字位齐全。"))

        for suffix, name, expect_type in [
            ("handover.csv", "room-turn-v0.1.3-handover.csv", "text/csv"),
            ("handover.md", "room-turn-v0.1.3-handover.md", "text/markdown"),
        ]:
            resp = context.request.get(f"{base}/app/sessions/{sid}/{suffix}")
            checks.append({"url": f"/app/sessions/{sid}/{suffix}", "status": resp.status, "expect": 200})
            (EVIDENCE / name).write_bytes(resp.body())
            assert expect_type in (resp.headers.get("content-type") or "")

        for path, expected in [("/app/records", 200), ("/help", 200), ("/app/assistant", 200),
                               ("/app/settings/ai", 200), ("/app/sessions/nope", 404),
                               ("/photos/../room-turn.db", 404)]:
            status = navigate(page, f"{base}{path}")
            checks.append({"url": path, "status": status, "expect": expected})
        status = navigate(page, f"{base}/app/records")
        checks.append({"url": "/app/records (final)", "status": status, "expect": 200})
        captures.append(snap(page, "records-1280", width=1280, height=900,
                             note="交房记录：新日单列表；旧 CSV 记录入口保留（临时证据库无旧记录）。"))

        status = navigate(page, f"{base}/app/sessions/{sid}")
        checks.append({"url": "session mobile", "status": status, "expect": 200})
        captures.append(snap(page, "session-390", width=390, height=844,
                             note="手机 390：单列房间卡，无横向溢出。"))

        status = navigate(page, f"{base}/app/sessions/{sid}/rooms/R-103")
        checks.append({"url": "room mobile", "status": status, "expect": 200})
        captures.append(snap(page, "room-103-390", width=390, height=844,
                             note="手机 390：清单与验收表单单列。"))

        status = navigate(page, f"{base}/app/sessions/{sid}/handover")
        checks.append({"url": "handover mobile", "status": status, "expect": 200})
        captures.append(snap(page, "handover-390", width=390, height=844,
                             note="手机 390：交房单表格收窄，保留全部列。"))

        status = navigate(page, f"{base}/app")
        checks.append({"url": "/app before blank", "status": status, "expect": 200})
        status = submit(page, "form[action='/app/sessions/blank'] button")
        checks.append({"url": "POST /app/sessions/blank (followed)", "status": status, "expect": 200})
        wait(page)
        blank_url = page.url
        blank_id = blank_url.rstrip("/").split("/")[-1]
        captures.append(snap(page, "blank-390", width=390, height=844,
                             note="手机 390 空白日：空态说明与补录入口。"))

        status = navigate(page, f"{base}/app/records")
        checks.append({"url": "records mobile", "status": status, "expect": 200})
        captures.append(snap(page, "records-390", width=390, height=844,
                             note="手机 390 交房记录：样例日与空白日都在，时间本地化。"))

        status = navigate(page, f"{base}/app/sessions/{sid}/rooms/R-103")
        checks.append({"url": "room focus mobile", "status": status, "expect": 200})
        page.set_viewport_size({"width": 390, "height": 520})
        page.locator("input[name='note']").first.focus()
        page.wait_for_timeout(200)
        captures.append(snap(page, "focus-390x520", width=390, height=520, full_page=False,
                             note="390x520 手机键盘高度：备注输入框聚焦，表单不被遮挡。"))

        browser.close()

    result = {
        "app": "room-turn",
        "version": read_version(),
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "base_url": base,
        "browser": "Microsoft Edge headless via Playwright",
        "sample": {"session_id": sid, "blank_session_id": blank_id, "date": "2026-11-30"},
        "initial_report": summarize(initial_report),
        "final_report": summarize(final_report),
        "screenshots": captures,
        "http_checks": checks,
        "errors": errors,
        "exports": {
            "csv": file_info(EVIDENCE / "room-turn-v0.1.3-handover.csv"),
            "markdown": file_info(EVIDENCE / "room-turn-v0.1.3-handover.md"),
            "uploaded_photo": file_info(EVIDENCE / "room-turn-v0.1.3-uploaded-photo.png"),
        },
        "assertions": {
            "all_http_as_expected": all(c["status"] == c["expect"] for c in checks),
            "no_horizontal_overflow": all(not c["horizontal_overflow"] for c in captures),
            "blocked_inspect_status_400": errors.get("blocked_400", {}).get("status") == 400,
            "stale_revision_status_409": errors.get("stale_409", {}).get("status") == 409,
            "photo_link_served": any(c["url"].startswith("/photos/") and c["status"] == 200 for c in checks),
            "initial_two_urgent_one_rework_one_ready": bool(initial_report) and
                initial_report["result"]["due_soon"] == 2 and
                initial_report["result"]["rework"] == 1 and initial_report["result"]["ready"] == 1,
        },
    }
    if not result["assertions"]["all_http_as_expected"]:
        raise SystemExit("HTTP check failed: " + json.dumps(checks, ensure_ascii=False))
    if not result["assertions"]["no_horizontal_overflow"]:
        raise SystemExit("Horizontal overflow: " + json.dumps(
            [c for c in captures if c["horizontal_overflow"]], ensure_ascii=False))
    out = EVIDENCE / "room-turn-v0.1.3-ui.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(out)
    print(f"screenshots={len(captures)} checks={len(checks)} all_http={result['assertions']['all_http_as_expected']}")


def read_version() -> str:
    from importlib.metadata import version

    return version("room-turn")


def read_session(record_id: str) -> dict:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    conn.close()
    if row is None:
        raise SystemExit(f"session not found in {DB_PATH}: {record_id}")
    return {
        "id": row["id"],
        "kind": row["kind"],
        "status": row["status"],
        "fields": json.loads(row["fields"]),
        "result": json.loads(row["result"]),
    }


def summarize(record: dict | None) -> dict | None:
    if not record:
        return None
    result = record["result"]
    return {
        "id": record["id"],
        "status": record["status"],
        "summary": result.get("summary"),
        "counts": {k: result.get(k) for k in ("due_soon", "rework", "ready", "handed", "duplicate_open")},
        "rooms": [
            {"room": r["room"], "status": r["status"], "passed": r["passed"],
             "required": r["required_count"], "inspections": r["inspection_count"],
             "blockers": r["blockers"]}
            for r in result.get("rooms", [])
        ],
    }


def file_info(path: Path) -> dict:
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha(path)}


if __name__ == "__main__":
    main()
