from __future__ import annotations

import errno
import json
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]

_REGISTRY_LOCK = threading.Lock()
_THREAD_LOCKS: dict[Path, threading.RLock] = {}
_THREAD_STATE = threading.local()


def _get_thread_lock(lock_path: Path) -> threading.RLock:
    with _REGISTRY_LOCK:
        lock = _THREAD_LOCKS.get(lock_path)
        if lock is None:
            lock = threading.RLock()
            _THREAD_LOCKS[lock_path] = lock
        return lock


def _thread_depths() -> dict[Path, int]:
    depths = getattr(_THREAD_STATE, "depths", None)
    if depths is None:
        depths = {}
        _THREAD_STATE.depths = depths
    return depths


def _acquire_file_lock(handle, timeout: float = 60.0) -> None:
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return

    if msvcrt is not None:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        deadline = time.monotonic() + timeout
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError as exc:
                if exc.errno in (errno.EDEADLK, errno.EACCES) and time.monotonic() < deadline:
                    time.sleep(0.05)
                    continue
                raise


def _release_file_lock(handle) -> None:
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return

    if msvcrt is not None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


@contextmanager
def vectorstore_lock(
    directory: str | os.PathLike[str],
    lock_name: str = ".vectorstore.lock",
    timeout: float = 60.0,
) -> Iterator[None]:
    """Reentrant in-process + cross-process exclusive lock for store mutations."""
    dir_path = Path(directory).resolve()
    dir_path.mkdir(parents=True, exist_ok=True)
    lock_path = dir_path / lock_name

    thread_lock = _get_thread_lock(lock_path)
    depths = _thread_depths()

    with thread_lock:
        current_depth = depths.get(lock_path, 0)
        if current_depth > 0:
            depths[lock_path] = current_depth + 1
            try:
                yield
            finally:
                depths[lock_path] = current_depth
            return

        with open(lock_path, "a+b") as handle:
            _acquire_file_lock(handle, timeout=timeout)
            depths[lock_path] = 1
            try:
                yield
            finally:
                depths[lock_path] = 0
                try:
                    _release_file_lock(handle)
                except OSError:
                    pass


def fsync_path(path: str | os.PathLike[str]) -> None:
    """Flush OS buffers for ``path`` to disk when supported."""
    # Windows requires a writable descriptor ("r+b") for os.fsync().
    with open(path, "r+b") as handle:
        os.fsync(handle.fileno())


def atomic_write_json(
    target_path: str | os.PathLike[str],
    data: Any,
    *,
    indent: int = 4,
    ensure_ascii: bool = False,
) -> None:
    """Write JSON to a unique temp file in the same directory, fsync, and replace."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(data, handle, indent=indent, ensure_ascii=ensure_ascii)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
