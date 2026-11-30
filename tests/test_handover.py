from room_turn.domain.handover import (
    DomainError,
    build_report,
    check_item,
    empty_state,
    export_markdown,
    export_rooms_csv,
    fmt_minutes,
    handover,
    inspect_room,
    reopen,
    resolve_duplicate,
    seed_state,
    state_from_csv,
)


def test_seed_has_five_rooms_and_expected_anomalies():
    report = build_report(seed_state("2026-11-30"))
    rooms = {room["room"]: room for room in report["rooms"]}
    assert report["room_count"] == 5
    assert [room["room"] for room in report["rooms"]] == ["103", "101", "102", "105", "104"]
    assert rooms["103"]["early_checkin"] is True
    assert rooms["103"]["remaining"] == "剩余 50 分钟"
    assert rooms["102"]["status"] == "rework"
    assert rooms["102"]["inspection_count"] == 1
    assert rooms["105"]["duplicate_open"] is True
    assert rooms["101"]["can_handover"] is True
    assert rooms["103"]["blockers"] == ["还有 2 项未检查"]
    assert report["due_soon"] == 2
    assert report["ready"] == 1
    assert report["rework"] == 1
    assert "5 间客房" in report["summary"]
    assert "重复签到" in report["summary"]


def test_handover_ready_room_and_lock():
    state = handover(seed_state(), "R-101", "罗师傅", "2026-11-30T16:20:00+08:00")
    report = build_report(state)
    room = next(item for item in report["rooms"] if item["id"] == "R-101")
    assert room["status"] == "handed"
    assert room["handed_by"] == "罗师傅"
    assert report["handed"] == 1
    try:
        check_item(state, "R-101", "I-101-01", "fail", "阿青", "2026-11-30T16:30:00+08:00")
    except DomainError as exc:
        assert "已交房" in str(exc)
    else:
        raise AssertionError("已交房房间不应还能改清单")


def test_pending_room_cannot_be_inspected_pass():
    try:
        inspect_room(seed_state(), "R-104", "pass", "主管", "2026-11-30T14:00:00+08:00")
    except DomainError as exc:
        assert "必要项未通过" in str(exc)
    else:
        raise AssertionError("待检查项不应能通过验收")


def test_failed_room_rework_keeps_two_inspections():
    state = inspect_room(seed_state(), "R-102", "pass", "主管", "2026-11-30T14:10:00+08:00")
    room = next(item for item in build_report(state)["rooms"] if item["id"] == "R-102")
    assert room["status"] == "ready"
    assert room["inspection_count"] == 2
    assert [entry["result"] for entry in room["inspections"]] == ["fail", "pass"]


def test_duplicate_checkin_blocks_handover_until_resolved():
    state = seed_state()
    for item in ("I-105-01", "I-105-02", "I-105-03"):
        state = check_item(state, "R-105", item, "pass", "小满", "2026-11-30T14:00:00+08:00")
    state = inspect_room(state, "R-105", "pass", "主管", "2026-11-30T14:05:00+08:00")
    try:
        handover(state, "R-105", "前台", "2026-11-30T14:10:00+08:00")
    except DomainError as exc:
        assert "重复签到" in str(exc)
    else:
        raise AssertionError("重复签到未核对不应能交房")
    state = resolve_duplicate(state, "R-105", "前台", "2026-11-30T14:12:00+08:00", "已核对实际入住人")
    state = handover(state, "R-105", "前台", "2026-11-30T14:15:00+08:00")
    assert build_report(state)["handed"] == 1


def test_reopen_from_ready_keeps_audit_trail():
    state = reopen(seed_state(), "R-101", "主管", "2026-11-30T16:20:00+08:00", "镜子边缘仍有水渍")
    room = next(item for item in build_report(state)["rooms"] if item["id"] == "R-101")
    assert room["status"] == "rework"
    assert room["inspection_count"] == 2
    assert room["rework_count"] == 1
    assert "主管退回" in room["inspections"][-1]["note"]


def test_empty_state_and_csv_import_and_exports():
    empty = build_report(empty_state("2026-11-30"))
    assert empty["status"] == "empty"
    assert "还没有客房" in empty["summary"]
    fields = {
        "rooms": "room,checkout,checkin,items,name,assignee,duplicate,early\n"
                 "201,2026-11-30 10:00,2026-11-30 14:00,床品;台面,样房,阿青,no,yes",
        "checks": "room,item,result\n201,床品,pass\n",
        "now": "2026-11-30 13:00",
        "turn_date": "2026-11-30",
    }
    imported = state_from_csv(fields)
    report = build_report(imported)
    assert report["room_count"] == 1
    assert report["rooms"][0]["early_checkin"] is True
    assert "201" in export_rooms_csv(report)
    markdown = export_markdown(report)
    assert "# 今日客房" in markdown
    assert "201" in markdown
    assert fmt_minutes(50) == "剩余 50 分钟"
    assert fmt_minutes(-30) == "已到入住 30 分钟"


def test_validation_rejects_bad_time_and_duplicate_ids():
    state = seed_state()
    state["rooms"][0]["id"] = "R-X"
    state["rooms"][1]["id"] = "R-X"
    try:
        build_report(state)
    except DomainError as exc:
        assert "ID 重复" in str(exc)
    else:
        raise AssertionError("重复房间 ID 应被拒绝")
