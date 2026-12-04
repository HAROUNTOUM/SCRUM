"""Small cache-based throttle for login and password-reset requests.

Uses Django's cache (per-process by default; configure a shared cache such as Redis when running
several workers). Behind a reverse proxy, REMOTE_ADDR is the proxy: also rate-limit at the proxy.
"""
from __future__ import annotations

import hashlib

from django.core.cache import cache

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60


def _key(scope: str, *parts: str) -> str:
    digest = hashlib.sha256("|".join(p.strip().lower() for p in parts).encode()).hexdigest()
    return f"throttle:{scope}:{digest}"


def is_blocked(scope: str, *parts: str) -> bool:
    return cache.get(_key(scope, *parts), 0) >= MAX_ATTEMPTS


def record(scope: str, *parts: str) -> None:
    key = _key(scope, *parts)
    cache.add(key, 0, WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, WINDOW_SECONDS)


def reset(scope: str, *parts: str) -> None:
    cache.delete(_key(scope, *parts))
