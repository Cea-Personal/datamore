"""OS-released worker lock shared across checkouts for the same Windows user/account."""

import os
import re
import sys
from pathlib import Path
from types import TracebackType
from typing import BinaryIO


class ProcessLock:
    def __init__(self, key: str, directory: Path | None = None) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", key):
            raise ValueError("invalid process lock scope")
        if directory is None:
            if sys.platform == "win32":
                directory = Path(os.environ["LOCALAPPDATA"]) / "CodexTrading" / "locks"
            else:
                import tempfile

                directory = Path(tempfile.gettempdir()) / f"codex-trading-locks-{os.getuid()}"
        self.path = directory / (key + ".lock")
        self.stream: BinaryIO | None = None

    def __enter__(self) -> "ProcessLock":
        if self.path.parent.is_symlink() or self.path.is_symlink():
            raise ValueError("unsafe lock path")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.stream = self.path.open("a+b")
        self.stream.seek(0)
        if self.path.stat().st_size == 0:
            self.stream.write(b"0")
            self.stream.flush()
        self.stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.stream.close()
            self.stream = None
            raise RuntimeError("account worker already running") from None
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self.stream:
            self.stream.close()
            self.stream = None
