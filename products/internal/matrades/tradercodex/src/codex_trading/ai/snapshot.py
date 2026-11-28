"""Authenticated, atomic, one-way publication. Research never reads production SQLite."""

import hashlib
import hmac
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import SecretStr

from codex_trading.ai.models import ReadSnapshot, SignedSnapshot


def signature(snapshot: ReadSnapshot, key: SecretStr) -> str:
    if len(key.get_secret_value()) < 32:
        raise ValueError("snapshot key must contain at least 32 random characters")
    return hmac.new(
        key.get_secret_value().encode(), snapshot.model_dump_json().encode(), hashlib.sha256
    ).hexdigest()


def publish(snapshot: ReadSnapshot, path: Path, key: SecretStr) -> None:
    signed = SignedSnapshot(snapshot=snapshot, signature=signature(snapshot, key))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = stream.name
            stream.write(signed.model_dump_json())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            Path(temporary).unlink(missing_ok=True)


def load(path: Path, key: SecretStr, max_bytes: int) -> ReadSnapshot:
    if path.is_symlink():
        raise ValueError("snapshot symlinks are forbidden")
    with path.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("snapshot exceeds limit")
    signed = SignedSnapshot.model_validate_json(raw)
    if not hmac.compare_digest(signature(signed.snapshot, key), signed.signature):
        raise ValueError("snapshot signature invalid")
    return signed.snapshot
