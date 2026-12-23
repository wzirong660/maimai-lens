# -*- coding: utf-8 -*-
"""Persistent markers for binds whose official logout is still in flight.

The HTTP response now returns before the 62-second safe-logout wait finishes.
These markers survive a process restart so the next process can tell operators
which accounts may still have an unconfirmed official session.  They never
contain a QR code or a login token.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .paths import DATA_DIR

FILENAME = "pending_logout.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _player_dir(uid, data_dir=None) -> Path:
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    return root / "players" / str(uid)


def marker_path(uid, data_dir=None) -> Path:
    return _player_dir(uid, data_dir) / FILENAME


def _write(uid, data_dir, payload: dict) -> Path:
    path = marker_path(uid, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(FILENAME + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    return path


def mark_pending(uid, data_dir=None, bind_id: str = "", started_at: float | None = None) -> Path:
    now = _now_iso()
    payload = {
        "uid": str(uid),
        "bind_id": str(bind_id or ""),
        "state": "pending",
        "started_at": datetime.fromtimestamp(
            started_at if started_at is not None else time.time(), tz=timezone.utc
        ).isoformat(),
        "updated_at": now,
    }
    return _write(uid, data_dir, payload)


def mark_error(uid, data_dir=None, bind_id: str = "", error: str = "", started_at: float | None = None) -> Path:
    now = _now_iso()
    payload = {
        "uid": str(uid),
        "bind_id": str(bind_id or ""),
        "state": "error",
        "started_at": datetime.fromtimestamp(
            started_at if started_at is not None else time.time(), tz=timezone.utc
        ).isoformat(),
        "updated_at": now,
        "error": str(error)[:500],
    }
    return _write(uid, data_dir, payload)


def clear(uid, data_dir=None) -> None:
    try:
        marker_path(uid, data_dir).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def list_pending(data_dir=None) -> list[dict]:
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    out: list[dict] = []
    for path in sorted((root / "players").glob("*/" + FILENAME)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"state": "invalid"}
        if not isinstance(data, dict):
            data = {"state": "invalid"}
        data.setdefault("uid", path.parent.name)
        data["marker_path"] = str(path)
        out.append(data)
    return out
