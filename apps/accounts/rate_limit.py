"""Thread-safe cache-backed rate limiting for authentication endpoints."""

from __future__ import annotations

import hashlib
import math
import threading
import time
from typing import Iterable

from django.conf import settings
from django.core.cache import cache

_lock = threading.Lock()


def _hash_value(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:32]


def make_rate_limit_key(scope: str, *parts: str) -> str:
    joined = "|".join(part.strip().lower() for part in parts if part is not None)
    return f"auth_rl:{scope}:{_hash_value(joined)}"


def get_client_ip(request) -> str:
    return (request.META.get("REMOTE_ADDR") or "unknown").strip() or "unknown"


def _rate_limit_enabled() -> bool:
    return bool(getattr(settings, "AUTH_RATE_LIMIT_ENABLED", True))


def _load_bucket(key: str, now: float, window_seconds: int) -> dict[str, float | int]:
    entry = cache.get(key)
    if not isinstance(entry, dict):
        return {"count": 0, "reset_at": now + window_seconds}
    reset_at = float(entry.get("reset_at", 0))
    if reset_at <= now:
        return {"count": 0, "reset_at": now + window_seconds}
    return {"count": int(entry.get("count", 0)), "reset_at": reset_at}


def _retry_after(reset_at: float, now: float) -> int:
    return max(1, int(math.ceil(reset_at - now)))


def consume_attempt(
    rules: Iterable[tuple[str, int, int]],
) -> tuple[bool, int]:
    """Atomically check and increment rate-limit buckets.

    Returns ``(is_blocked, retry_after_seconds)``. When blocked, counters are
    not incremented further.
    """
    if not _rate_limit_enabled():
        return False, 0

    rules_list = list(rules)
    now = time.time()
    with _lock:
        max_retry_after = 0
        buckets: list[tuple[str, dict[str, float | int], int]] = []
        for key, max_attempts, window_seconds in rules_list:
            bucket = _load_bucket(key, now, window_seconds)
            if int(bucket["count"]) >= max_attempts:
                max_retry_after = max(
                    max_retry_after,
                    _retry_after(float(bucket["reset_at"]), now),
                )
            buckets.append((key, bucket, window_seconds))

        if max_retry_after > 0:
            return True, max_retry_after

        for key, bucket, _window_seconds in buckets:
            bucket["count"] = int(bucket["count"]) + 1
            ttl = max(1, int(math.ceil(float(bucket["reset_at"]) - now)))
            cache.set(key, bucket, timeout=ttl)

    return False, 0


def clear_attempts(keys: Iterable[str]) -> None:
    """Clear stored rate-limit counters for the given keys."""
    with _lock:
        for key in keys:
            cache.delete(key)


def refund_attempt(keys: Iterable[str]) -> None:
    """Decrement active counters by one (down to zero) when a reserved slot succeeds."""
    if not _rate_limit_enabled():
        return

    now = time.time()
    with _lock:
        for key in keys:
            entry = cache.get(key)
            if not isinstance(entry, dict):
                continue
            reset_at = float(entry.get("reset_at", 0))
            if reset_at <= now:
                cache.delete(key)
                continue
            new_count = int(entry.get("count", 0)) - 1
            if new_count <= 0:
                cache.delete(key)
            else:
                ttl = max(1, int(math.ceil(reset_at - now)))
                cache.set(key, {"count": new_count, "reset_at": reset_at}, timeout=ttl)
