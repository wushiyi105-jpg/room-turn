from datetime import datetime

from room_turn.iface.web import _local_dt


def test_naive_sqlite_utc_is_converted_to_local():
    expected = datetime.fromisoformat("2026-11-30T08:42:00+00:00").astimezone().strftime("%Y-%m-%d %H:%M")
    assert _local_dt("2026-11-30 08:42:00") == expected


def test_aware_timestamp_keeps_its_instant():
    expected = datetime.fromisoformat("2026-11-30T16:43:00+08:00").astimezone().strftime("%Y-%m-%d %H:%M")
    assert _local_dt("2026-11-30T16:43:00+08:00") == expected
