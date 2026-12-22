# -*- coding: utf-8 -*-
"""Owner-only files. The databases are NOT encrypted; file permissions are what protects them on a shared machine."""
import logging
import os
import stat
from pathlib import Path

log = logging.getLogger("falithmv.files")
POSIX = os.name == "posix"                    # Windows has ACLs; chmod cannot express «owner only» there


def private_dir(path) -> Path:
    """Creates a directory only the owner can enter. An existing one is left alone, but an open one is reported."""
    path = Path(path)
    if not path.exists():
        path.mkdir(parents=True, mode=0o700)
        os.chmod(path, 0o700)
    elif POSIX and path.stat().st_mode & 0o077 and any(path.glob("*.db")):
        log.warning("the data directory is accessible to other users; run: chmod 700 on it")
    return path


def private_file(path) -> Path:
    """Makes sure the file exists and only its owner can read it, without a moment in which others could."""
    path = Path(path)
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    if POSIX:
        os.chmod(path, 0o600)
    return path


def exposed(folder) -> list:
    """Names of files below the folder that group or others may read."""
    if not POSIX or not Path(folder).exists():
        return []
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*") if p.is_file() and p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))


def write_private(path, text: str):
    """Replaces a small owner-only file in one step; a crash leaves the old or the new content, never half of it."""
    path = Path(path)
    temporary = private_file(path.with_name(path.name + ".new"))
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
