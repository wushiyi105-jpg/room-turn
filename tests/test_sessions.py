import base64
import re

from fastapi.testclient import TestClient

from room_turn.iface import web
from room_turn.iface.config import PRODUCT


def _client() -> TestClient:
    return TestClient(web.app)


def _sample(client: TestClient, date: str = "2026-11-30") -> str:
    response = client.post("/app/sessions/sample", data={"turn_date": date}, follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"].rsplit("/", 1)[-1]


def _rev(client: TestClient, session_id: str) -> int:
    return int(web.store.get(session_id)["fields"]["revision"])


def _rev_from_page(client: TestClient, session_id: str, room_id: str) -> int:
    page = client.get(f"/app/sessions/{session_id}/rooms/{room_id}").text
    match = re.search(r'name="base_revision" value="(\d+)"', page)
    assert match, page[:1200]
    return int(match.group(1))


def test_sample_session_pages_and_exports():
    client = _client()
    session_id = _sample(client)
    assert client.get(f"/app/sessions/{session_id}").status_code == 200
    assert "客房清单" in client.get(f"/app/sessions/{session_id}").text
    assert client.get(f"/app/sessions/{session_id}/rooms/R-102").status_code == 200
    assert "镜面有水渍" in client.get(f"/app/sessions/{session_id}/rooms/R-102").text
    assert client.get(f"/app/sessions/{session_id}/handover").status_code == 200
    assert client.get(f"/app/sessions/{session_id}/handover.csv").status_code == 200
    assert client.get(f"/app/sessions/{session_id}/handover.md").status_code == 200


def test_blank_and_csv_import():
    client = _client()
    blank = client.post("/app/sessions/blank", data={"turn_date": "2026-11-30"}, follow_redirects=False)
    assert blank.status_code == 303
    blank_id = blank.headers["location"].rsplit("/", 1)[-1]
    assert "空白日" in client.get(f"/app/sessions/{blank_id}").text
    imported = client.post("/app/sessions/import", data=PRODUCT["sample"], follow_redirects=False)
    assert imported.status_code == 303
    imported_id = imported.headers["location"].rsplit("/", 1)[-1]
    assert "客房清单" in client.get(f"/app/sessions/{imported_id}").text
    bad = client.post("/app/sessions/import", data={"rooms": "bad", "checks": "", "now": ""})
    assert bad.status_code == 400
    assert "缺少列" in bad.text


def test_stale_revision_returns_409():
    client = _client()
    session_id = _sample(client)
    rev = _rev(client, session_id)
    first = client.post(
        f"/app/sessions/{session_id}/rooms/R-104/start",
        data={"base_revision": str(rev), "actor": "阿青"},
        follow_redirects=False,
    )
    assert first.status_code == 303
    second = client.post(
        f"/app/sessions/{session_id}/rooms/R-104/start",
        data={"base_revision": str(rev), "actor": "小满"},
        follow_redirects=False,
    )
    assert second.status_code == 409
    assert "页面已更新" in second.text


def test_pending_inspection_400_and_check_then_pass():
    client = _client()
    session_id = _sample(client)
    current = _rev_from_page(client, session_id, "R-104")
    pending = client.post(
        f"/app/sessions/{session_id}/rooms/R-104/inspect",
        data={"base_revision": str(current), "actor": "主管", "result": "pass", "note": ""},
        follow_redirects=False,
    )
    assert pending.status_code == 400
    assert "必要项未通过" in pending.text
    for item in ("I-104-01", "I-104-02", "I-104-03"):
        revision = _rev(client, session_id)
        checked = client.post(
            f"/app/sessions/{session_id}/rooms/R-104/check",
            data={"base_revision": str(revision), "item_id": item, "result": "pass", "actor": "小禾", "note": ""},
            follow_redirects=False,
        )
        assert checked.status_code == 303
    revision = _rev(client, session_id)
    passed = client.post(
        f"/app/sessions/{session_id}/rooms/R-104/inspect",
        data={"base_revision": str(revision), "actor": "主管", "result": "pass", "note": "全部完成"},
        follow_redirects=False,
    )
    assert passed.status_code == 303
    assert "待交房" in client.get(f"/app/sessions/{session_id}/rooms/R-104").text


def test_handover_and_lock():
    client = _client()
    session_id = _sample(client)
    revision = _rev(client, session_id)
    handed = client.post(
        f"/app/sessions/{session_id}/rooms/R-101/handover",
        data={"base_revision": str(revision), "actor": "罗师傅"},
        follow_redirects=False,
    )
    assert handed.status_code == 303
    room = client.get(f"/app/sessions/{session_id}/rooms/R-101").text
    assert "已交房" in room
    locked = client.post(
        f"/app/sessions/{session_id}/rooms/R-101/check",
        data={"base_revision": str(_rev(client, session_id)), "item_id": "I-101-01", "result": "fail", "actor": "阿青"},
        follow_redirects=False,
    )
    assert locked.status_code == 400
    assert "已交房" in locked.text


def test_duplicate_checkin_blocks_handover():
    client = _client()
    session_id = _sample(client)
    for item in ("I-105-01", "I-105-02", "I-105-03"):
        revision = _rev(client, session_id)
        checked = client.post(
            f"/app/sessions/{session_id}/rooms/R-105/check",
            data={"base_revision": str(revision), "item_id": item, "result": "pass", "actor": "小满"},
            follow_redirects=False,
        )
        assert checked.status_code == 303
    revision = _rev(client, session_id)
    inspected = client.post(
        f"/app/sessions/{session_id}/rooms/R-105/inspect",
        data={"base_revision": str(revision), "actor": "主管", "result": "pass", "note": "清洁完成"},
        follow_redirects=False,
    )
    assert inspected.status_code == 303
    revision = _rev(client, session_id)
    blocked = client.post(
        f"/app/sessions/{session_id}/rooms/R-105/handover",
        data={"base_revision": str(revision), "actor": "前台"},
        follow_redirects=False,
    )
    assert blocked.status_code == 400
    assert "重复签到" in blocked.text


def test_rework_and_photo_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "PHOTOS_DIR", tmp_path)
    client = _client()
    session_id = _sample(client)
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl9sAAAAASUVORK5CYII="
    )
    revision = _rev(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/rooms/R-102/inspect",
        data={"base_revision": str(revision), "actor": "主管", "result": "fail", "note": "重新检查仍有水渍"},
        files={"photo": ("evidence.png", png, "image/png")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = client.get(f"/app/sessions/{session_id}/rooms/R-102").text
    assert "查看异常照片" in page
    photo_name = next(path.name for path in tmp_path.iterdir())
    assert client.get(f"/photos/{photo_name}").status_code == 200
    assert client.get(f"/app/sessions/{session_id}/rooms/R-102").status_code == 200
    assert "查看异常照片" in client.get(f"/app/sessions/{session_id}/rooms/R-102").text
    assert client.get(f"/photos/{photo_name}").status_code == 200


def test_add_room_and_404():
    client = _client()
    session_id = _sample(client)
    revision = _rev(client, session_id)
    added = client.post(
        f"/app/sessions/{session_id}/rooms",
        data={
            "base_revision": str(revision), "room": "106", "name": "新客房",
            "checkout_at": "2026-11-30T12:00", "checkin_at": "2026-11-30T18:00",
            "items": "床品;台面;垃圾", "assignee": "小禾",
        },
        follow_redirects=False,
    )
    assert added.status_code == 303
    assert "106" in client.get(f"/app/sessions/{session_id}").text
    assert client.get("/app/sessions/not-a-real/rooms/R-101").status_code == 404


def test_records_and_legacy_route():
    client = _client()
    assert client.get("/app/records").status_code == 200
    legacy = client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    assert legacy.status_code == 303
    assert client.get(legacy.headers["location"]).status_code == 200
