import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config


def _legacy_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("""
        CREATE TABLE records (
            id VARCHAR(24) NOT NULL PRIMARY KEY,
            kind VARCHAR(48) NOT NULL,
            status VARCHAR(16) NOT NULL,
            fields JSON NOT NULL,
            result JSON NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
    """)
    conn.execute("CREATE INDEX ix_records_kind ON records (kind)")
    conn.execute(
        "INSERT INTO records VALUES (?,?,?,?,?,?,?)",
        (
            "old-room-turn", "room-turn", "partial", "{}", '{"summary":"旧记录"}',
            "2026-11-28 10:00:00", "2026-11-28 10:00:00",
        ),
    )
    conn.commit()
    conn.close()


def test_alembic_upgrade_keeps_legacy_records(tmp_path, monkeypatch):
    db = tmp_path / "legacy.db"
    _legacy_db(db)
    monkeypatch.setenv("ROOM_TURN_DB", str(db))
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0001"
        assert conn.execute("SELECT COUNT(*) FROM records WHERE kind='room-turn'").fetchone()[0] == 1
    finally:
        conn.close()
