# -*- coding: utf-8 -*-
"""Privacy-safe player avatar helpers.

The maimai ``GetUserPortraitApi`` data is a real player photo; the site must
not store or display it.  Use the player's in-game account icon (``iconId``,
a game collectible) instead.  The icon is fetched from the public lxns asset
mirror (https://assets2.lxns.net/maimai/icon/<iconId>.png) and cached locally
as ``data/players/<uid>/icon.png``.
"""
from __future__ import annotations

import os
import urllib.request
from pathlib import Path

ICON_BASE = "https://assets2.lxns.net/maimai/icon/%s.png"
ICON_NAME = "icon.png"


def icon_id_from_raw(raw: dict):
    """Return the game account's iconId from a raw player payload."""
    api = (raw or {}).get("api") or {}
    preview = api.get("GetUserPreviewApi") or {}
    icon_id = preview.get("iconId")
    if icon_id in (None, "", 0, "0"):
        icon_id = ((api.get("GetUserDataApi") or {}).get("userData") or {}).get("iconId")
    icon_id = str(icon_id or "").strip()
    return icon_id if icon_id.isdigit() else ""


def avatar_path(uid, data_dir) -> Path | None:
    """Return the cached game-account icon path, if present."""
    path = Path(data_dir) / "players" / str(uid) / ICON_NAME
    if path.is_file() and path.stat().st_size > 0:
        return path
    return None


def ensure_icon(uid, data_dir, raw: dict | None = None, timeout: float = 10.0) -> Path | None:
    """Fetch and cache the in-game account icon for ``uid`` (best effort)."""
    player_dir = Path(data_dir) / "players" / str(uid)
    target = player_dir / ICON_NAME
    icon_id = icon_id_from_raw(raw or {})
    if not icon_id and raw is None:
        try:
            from . import player
            icon_id = icon_id_from_raw(player.load_raw(str(uid), data_dir) or {})
        except Exception:
            icon_id = ""
    if not icon_id:
        return target if target.is_file() and target.stat().st_size > 0 else None

    id_file = player_dir / "icon.id"
    try:
        current_id = id_file.read_text(encoding="utf-8").strip()
    except OSError:
        current_id = ""
    if target.is_file() and target.stat().st_size > 0 and current_id == icon_id:
        return target

    try:
        req = urllib.request.Request(
            ICON_BASE % icon_id,
            headers={"User-Agent": "maimai-lens/1.0 (+avatar icon)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            content_type = (response.headers.get("Content-Type") or "").lower()
        if not data or len(data) > 2 * 1024 * 1024:
            raise ValueError("icon too large or empty")
        if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
            raise ValueError("icon response is not an image")
        if "image/" not in content_type and not content_type:
            raise ValueError("icon response has no image content-type")
        player_dir.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o644)
            id_file.write_text(icon_id + "\n", encoding="utf-8")
            os.chmod(id_file, 0o644)
        except OSError:
            pass
        return target
    except Exception:
        return target if target.is_file() and target.stat().st_size > 0 else None


def remove_portraits(player_dir) -> int:
    """Delete legacy real-person portrait photos for one player (privacy)."""
    player_dir = Path(player_dir)
    removed = 0
    for pattern in ("portrait.jpg", "portrait_*.jpg"):
        for path in player_dir.glob(pattern):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def scrub_raw(raw: dict) -> dict:
    """Drop the real-person portrait payload from a raw player object."""
    if not isinstance(raw, dict):
        return raw
    api = raw.get("api")
    if isinstance(api, dict):
        api.pop("GetUserPortraitApi", None)
    for key in ("payload_used", "errors"):
        obj = raw.get(key)
        if isinstance(obj, dict):
            obj.pop("GetUserPortraitApi", None)
    return raw
