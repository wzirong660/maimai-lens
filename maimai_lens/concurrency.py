# -*- coding: utf-8 -*-
"""Small concurrency helpers for QR bindings and per-player data writes.

The HTTP server permits several *different* players to complete a bind at the
same time.  A single player must never have two bind/refresh writes in flight:
both paths can touch raw.json, and two simultaneous logins would fight over the
same official account.  Locks are kept in-process; the service is a single
process.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

DEFAULT_BIND_CONCURRENCY = 12


def parse_bind_concurrency(value) -> int:
    """Return an effective bind concurrency; invalid values fall back to 12.

    The default and every invalid/out-of-range value must be 12.  A configured
    value of 1 is valid.
    """
    if value is None:
        return DEFAULT_BIND_CONCURRENCY
    text = str(value).strip()
    if not text:
        return DEFAULT_BIND_CONCURRENCY
    try:
        parsed = int(text)
    except (TypeError, ValueError):
        return DEFAULT_BIND_CONCURRENCY
    if parsed < 1:
        return DEFAULT_BIND_CONCURRENCY
    return parsed


class PlayerBusyError(RuntimeError):
    """A bind/refresh for the same player is already in progress."""


_lock_guard = threading.Lock()
_player_locks: dict[str, threading.Lock] = {}
_held = threading.local()


def _get_player_lock(uid: str) -> threading.Lock:
    key = str(uid)
    with _lock_guard:
        lock = _player_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _player_locks[key] = lock
        return lock


def try_acquire_binding_lock(uid) -> bool:
    """Non-blocking per-player lock for a bind.

    The lock is held across QR login, data fetch, the atomic raw.json write,
    and the background 62-second safe logout.  A second bind for the same player
    fails fast instead of consuming another QR or fighting over the account.
    """
    lock = _get_player_lock(str(uid))
    if not lock.acquire(blocking=False):
        return False
    # One thread should not try to hold two player locks at once.
    if getattr(_held, "lock", None) is not None:
        lock.release()
        raise RuntimeError("nested per-player bind lock")
    _held.lock = lock
    _held.uid = str(uid)
    return True


def release_binding_lock() -> None:
    """Release the per-player bind lock held by this thread, if any."""
    lock = getattr(_held, "lock", None)
    if lock is None:
        return
    _held.lock = None
    _held.uid = None
    lock.release()


def held_binding_uid():
    return getattr(_held, "uid", None)


@contextmanager
def player_lock(uid, blocking: bool = True):
    """Serialize a refresh against a bind/refresh for the same player.

    Auto-refresh waits for an in-flight bind by default; manual /api/refresh
    passes blocking=False and receives PlayerBusyError during that window.
    """
    lock = _get_player_lock(str(uid))
    acquired = lock.acquire(blocking=blocking)
    if not acquired:
        raise PlayerBusyError("该玩家正在绑定或同步成绩，请稍后再试")
    try:
        yield
    finally:
        lock.release()
