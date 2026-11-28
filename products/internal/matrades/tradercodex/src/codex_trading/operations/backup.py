"""Consistent SQLite online backups and hash-verified immutable history copies."""

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from codex_trading.operations.filesystem import filesystem_path, sqlite_readonly_uri


def sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            result.update(block)
    return result.hexdigest()


def backup(root: Path, destination: Path, now: datetime) -> Path:
    root, destination = filesystem_path(root), filesystem_path(destination)
    root = root.resolve(strict=True)
    if destination.is_relative_to(root):
        raise ValueError("backup destination must be outside runtime data")
    destination.mkdir(parents=True, exist_ok=True)
    temporary = destination / (".partial-" + uuid4().hex)
    temporary.mkdir()
    files: dict[str, str] = {}
    try:
        for source in sorted(root.rglob("*")):
            if source.is_symlink():
                raise ValueError("symlinks are not allowed in backup data")
            if not source.is_file() or source.suffix.lower() not in {
                ".sqlite3",
                ".sqlite",
                ".db",
                ".parquet",
                ".json",
            }:
                continue
            target = temporary / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.suffix.lower() in {".sqlite3", ".sqlite", ".db"}:
                # Connection.__exit__ commits/rolls back without closing the file.
                # Release both handles before hashing, publishing or removing the
                # temporary directory, including when opening the target fails.
                with (
                    closing(sqlite3.connect(sqlite_readonly_uri(source), uri=True)) as db,
                    closing(sqlite3.connect(target)) as output,
                ):
                    db.backup(output, pages=128)
                    if output.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("backup integrity failed")
            else:
                shutil.copy2(source, target)
            files[source.relative_to(root).as_posix()] = sha256(target)
        (temporary / "backup-manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "created_at": now.isoformat(),
                    "files": files,
                    "cross_database_atomic": False,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        final = destination / (now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
        temporary.rename(final)
        return final
    except BaseException:
        shutil.rmtree(temporary)
        raise


def verify(directory: Path) -> dict[str, str]:
    directory = filesystem_path(directory).resolve(strict=True)
    manifest = json.loads((directory / "backup-manifest.json").read_text())
    files: dict[str, str] = manifest["files"]
    for name, expected in files.items():
        if Path(name).is_absolute() or ".." in Path(name).parts or "\\" in name or ":" in name:
            raise ValueError("unsafe backup manifest path")
        path = (directory / name).resolve(strict=True)
        if (
            not path.is_relative_to(directory)
            or (directory / name).is_symlink()
            or sha256(path) != expected
        ):
            raise ValueError("backup file integrity failed")
    return files


def restore(directory: Path, destination: Path) -> None:
    directory, destination = filesystem_path(directory), filesystem_path(destination)
    files = verify(directory)
    if destination.exists():
        raise ValueError("restore requires a new, empty data path")
    destination.mkdir(parents=True)
    # Always fail closed after restoring individually consistent databases.
    (destination / "EMERGENCY_DISABLE").touch()
    for name in files:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(directory / name, target)


def retain(destination: Path, now: datetime, days: int = 30) -> int:
    destination = filesystem_path(destination)
    if days < 7:
        raise ValueError("minimum retention is seven days")
    removed = 0
    for directory in destination.iterdir():
        if directory.is_symlink() or not directory.is_dir():
            continue
        manifest = directory / "backup-manifest.json"
        if not manifest.is_file():
            continue
        created = datetime.fromisoformat(json.loads(manifest.read_text())["created_at"])
        if created < now - timedelta(days=days):
            verify(directory)
            shutil.rmtree(directory)
            removed += 1
    return removed
