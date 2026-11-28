"""Database backups must release file handles before publishing or cleaning up."""

import sqlite3
from contextlib import closing

import pytest

import codex_trading.operations.backup as backups


def prepare_database(tmp_path):
    root = tmp_path / "runtime"
    root.mkdir()
    with closing(sqlite3.connect(root / "journal.sqlite3")) as db, db:
        db.execute("CREATE TABLE entries(value INTEGER)")
        db.execute("INSERT INTO entries VALUES(7)")
    return root


def track_connections(monkeypatch, failure=None):
    original_connect = sqlite3.connect
    connections = []  # Keep strong references so garbage collection cannot hide leaks.

    class Connection(sqlite3.Connection):
        def backup(self, target, **kwargs):
            if failure == "copy":
                raise OSError("injected backup failure")
            return super().backup(target, **kwargs)

        def execute(self, sql, *args):
            if failure == "integrity" and sql == "PRAGMA integrity_check":
                return super().execute("SELECT 'corrupt'")
            return super().execute(sql, *args)

    def connect(*args, **kwargs):
        if failure == "open_target" and connections:
            raise OSError("injected target connection failure")
        db = original_connect(*args, **kwargs, factory=Connection)
        connections.append(db)
        return db

    monkeypatch.setattr(backups.sqlite3, "connect", connect)
    return connections


def closed(db):
    try:
        db.execute("SELECT 1")
    except sqlite3.ProgrammingError:
        return True
    return False


def test_backup_releases_handles_before_publishing(tmp_path, now, monkeypatch):
    root = prepare_database(tmp_path)
    connections = track_connections(monkeypatch)
    original_rename = type(root).rename
    published_with_closed_handles = []

    def rename(source, destination):
        published_with_closed_handles.append(tuple(closed(db) for db in connections))
        return original_rename(source, destination)

    monkeypatch.setattr(type(root), "rename", rename)
    saved = backups.backup(root, tmp_path / "backups", now)
    assert published_with_closed_handles == [(True, True)]
    assert backups.verify(saved).keys() == {"journal.sqlite3"}
    with closing(sqlite3.connect(saved / "journal.sqlite3")) as recovered:
        assert recovered.execute("SELECT value FROM entries").fetchone() == (7,)


@pytest.mark.parametrize("failure", ["open_target", "copy", "integrity", "publish"])
def test_failed_backup_releases_handles_before_cleanup(tmp_path, now, monkeypatch, failure):
    root = prepare_database(tmp_path)
    connections = track_connections(monkeypatch, failure)
    original_rmtree = backups.shutil.rmtree
    cleaned_with_closed_handles = []

    def rmtree(path):
        cleaned_with_closed_handles.append(tuple(closed(db) for db in connections))
        return original_rmtree(path)

    def rename(source, destination):
        raise PermissionError("injected publish failure")

    monkeypatch.setattr(backups.shutil, "rmtree", rmtree)
    if failure == "publish":
        monkeypatch.setattr(type(root), "rename", rename)
    error, message = (
        (ValueError, "backup integrity failed") if failure == "integrity" else (OSError, "injected")
    )
    with pytest.raises(error, match=message):
        backups.backup(root, tmp_path / "backups", now)
    expected_count = 1 if failure == "open_target" else 2
    assert cleaned_with_closed_handles == [(True,) * expected_count]
    assert list((tmp_path / "backups").iterdir()) == []
