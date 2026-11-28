import sqlite3
from contextlib import closing

import pytest

from codex_trading.operations.backup import backup, restore, verify
from codex_trading.operations.filesystem import filesystem_path, sqlite_readonly_uri


def test_long_paths_preserve_backup_verify_and_protected_restore(tmp_path, now):
    root = tmp_path / "state"
    relative = ("x" * 45 + "/") * 3 + "journal.sqlite3"
    source = filesystem_path(root / relative)
    source.parent.mkdir(parents=True)
    assert len(str(source)) > 260
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE evidence (value TEXT)")
        db.execute("INSERT INTO evidence VALUES ('SYNTHETIC_BACKUP_ONLY')")
    copied = backup(root, tmp_path / "backups", now)
    files = verify(copied)
    assert relative in files
    restored = tmp_path / "restored"
    restore(copied, restored)
    assert (restored / "EMERGENCY_DISABLE").is_file()
    with sqlite3.connect(filesystem_path(restored / relative)) as db:
        assert db.execute("SELECT value FROM evidence").fetchall() == [("SYNTHETIC_BACKUP_ONLY",)]


def test_quoted_sqlite_source_is_read_only(tmp_path):
    source = tmp_path / "source #100% encoded.sqlite3"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE evidence (value INTEGER)")
        db.execute("INSERT INTO evidence VALUES (7)")
    with closing(sqlite3.connect(sqlite_readonly_uri(source), uri=True)) as db:
        assert db.execute("SELECT value FROM evidence").fetchall() == [(7,)]
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            db.execute("INSERT INTO evidence VALUES (8)")
