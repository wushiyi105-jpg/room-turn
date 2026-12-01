from fastapi.testclient import TestClient

from room_turn.iface import web
from room_turn.iface.config import PRODUCT
from room_turn.iface.settings_store import SettingsStore
from room_turn.iface.web import app


def test_landing_and_workbench():
    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert 'Room Turn' in home.text
    assert "真实样例的结果" in home.text
    assert client.get("/app").status_code == 200
    help_page = client.get("/help")
    assert help_page.status_code == 200
    assert "罗之之" in help_page.text and "15071889700" in help_page.text
    assert "小米" not in help_page.text


def test_run_detail_export_and_settings():
    client = TestClient(app)
    response = client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    assert response.status_code == 303
    url = response.headers["location"]
    assert client.get(url).status_code == 200
    assert client.get(url + ".csv").status_code == 200
    assert client.get(url + ".md").status_code == 200
    assert client.get("/app/me").status_code == 200
    assert client.get("/app/settings").status_code == 200


def test_settings_save_redirect_and_refresh_keep_values(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "settings_store", SettingsStore(tmp_path / "settings.json"))
    client = TestClient(web.app)

    initial = client.get("/app/settings")
    assert initial.status_code == 200
    assert 'value="本机用户"' in initial.text
    assert 'value="件"' in initial.text
    assert "设置已保存" not in initial.text

    response = client.post(
        "/app/settings",
        data={"display_name": "罗师傅", "unit": "间"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/app/settings?saved=1"

    saved = client.get(response.headers["location"])
    assert saved.status_code == 200
    assert "设置已保存；刷新后仍会保留当前称呼和单位。" in saved.text
    assert 'value="罗师傅"' in saved.text
    assert 'value="间"' in saved.text

    refreshed = client.get("/app/settings")
    assert refreshed.status_code == 200
    assert "设置已保存" not in refreshed.text
    assert 'value="罗师傅"' in refreshed.text
    assert 'value="间"' in refreshed.text


def test_bad_input_returns_form_error():
    client = TestClient(app)
    response = client.post("/app/run", data={f["name"]: "" for f in PRODUCT["fields"]})
    assert response.status_code == 400
    assert "alert" in response.text
