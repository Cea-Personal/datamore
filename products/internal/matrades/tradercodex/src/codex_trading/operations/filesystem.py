"""Resolve local filesystem paths without Windows legacy length truncation."""

import os
from pathlib import Path
from urllib.parse import quote


def filesystem_path(path: Path) -> Path:
    """Keep immutable intake paths usable under Windows' legacy path limit.

    The extended path form changes filesystem spelling only. Resolve links and
    retain the existing archive member, hash and intake containment checks.
    No registry or host policy change is required.
    """
    if os.name != "nt":
        return path.resolve()
    absolute = os.path.abspath(path)
    if absolute.startswith("\\\\?\\"):
        extended = absolute
    elif absolute.startswith("\\\\"):
        extended = "\\\\?\\UNC\\" + absolute[2:]
    else:
        extended = "\\\\?\\" + absolute
    return Path(extended).resolve()


def sqlite_readonly_uri(path: Path) -> str:
    """Quote the filesystem spelling without turning a Windows prefix into a host.

    SQLite decodes the path before giving it to the platform VFS. In particular,
    the question mark in a Windows extended path is part of the filename syntax,
    while the sole URI query remains the mandatory read-only mode.
    """
    return "file:" + quote(str(filesystem_path(path)), safe="/:") + "?mode=ro"
