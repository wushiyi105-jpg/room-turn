import json

from typer.testing import CliRunner

from room_turn.__main__ import app


def test_demo_outputs_markdown():
    result = CliRunner().invoke(app, ["demo"])
    assert result.exit_code == 0
    assert "# 今日客房" in result.output
    assert "101" in result.output
    assert "103" in result.output


def test_demo_json_is_parseable():
    result = CliRunner().invoke(app, ["demo", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["room_count"] == 5
    assert payload["ready"] == 1
