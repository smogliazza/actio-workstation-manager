"""Writing user-visible files safely: complete or absent, never partial, mode 0600."""

from __future__ import annotations

import errno
import os
import tempfile
from pathlib import Path

# os.link fails with these on file systems without hard links (vfat, exFAT, some FUSE mounts).
_NO_HARD_LINKS = {errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK, errno.EXDEV}


def _publish(temp: str, path: Path, force: bool) -> None:
    """Move the finished temporary file into place without ever exposing a partial file."""
    if force:
        os.replace(temp, path)
        return
    try:
        os.link(temp, path)  # fails atomically if the target exists
    except OSError as exc:
        if exc.errno not in _NO_HARD_LINKS:
            raise
        # No hard links: reserve the name exclusively (fails if it exists), then replace it atomically.
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        os.replace(temp, path)


def _sync_directory(directory: Path) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass  # some file systems cannot sync directories; the data itself was synced
    finally:
        os.close(fd)


def atomic_write(path: Path, content: str, force: bool = False) -> None:
    """Write `content` to `path` with mode 0600. Raises FileExistsError unless `force`, or OSError."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".ws-write-")  # mode 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        _publish(temp, path, force)
        _sync_directory(path.parent)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
