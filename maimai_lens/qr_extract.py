# -*- coding: utf-8 -*-
"""Read every player endpoint reachable after a CN maimai QR login.

The heavy lifting uses ``nonebot-plugin-rikka-extra`` (Python 3.10/3.11).
This module is import-safe without that dependency; it is imported lazily by
the web API and the CLI extractor.

The QR code is single-use.  ``sdgb_client`` keeps the title-server session for
about one minute and then logs out, so a bind takes roughly 60-75 seconds.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import concurrency
from .paths import DATA_DIR

USER_ENDPOINTS = [
    "UserExtend", "UserOption", "UserRating", "UserActivity", "UserCharge",
    "UserRegion", "UserCharacter", "UserCourse", "UserMap", "UserFavorite",
    "UserPortrait", "UserGhost", "UserLoginBonus", "UserRecommendRateMusic",
    "UserRecommendSelectMusic", "UserScoreRanking", "UserFriendSeasonRanking",
    "UserCard",
]

# The sdgb client normally calls qr_api inside its own context manager.  For
# per-player locking we parse once up front, take the player lock, then let
# sdgb_client reuse that response without a second Aime request.  Without the
# cache, a fresh QR can fail the second parse on the title server.
_QR_API_PATCH_LOCK = threading.Lock()
_QR_API_PATCHED = False
_QR_CACHE = threading.local()


def _install_qr_api_cache() -> None:
    global _QR_API_PATCHED
    if _QR_API_PATCHED:
        return
    with _QR_API_PATCH_LOCK:
        if _QR_API_PATCHED:
            return
        import nonebot_plugin_rikka_extra._client as client_module
        original = client_module.qr_api

        async def cached_qr_api(qr_code):
            cached = getattr(_QR_CACHE, "response", None)
            if cached is not None and cached[0] == qr_code:
                return cached[1]
            return await original(qr_code)

        client_module.qr_api = cached_qr_api
        _QR_API_PATCHED = True


async def _call(ctx, api: str, payload: dict):
    try:
        raw = await ctx.maimai_client.call_api(ctx.client, api, payload, ctx.user_id)
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"
    if not raw:
        return None, None, "empty response"
    try:
        return json.loads(raw), ("token" if "token" in payload else "plain"), None
    except Exception as exc:
        return raw, None, f"non-json: {exc}"


async def _fetch_all(ctx):
    from nonebot_plugin_rikka_extra.score import get_all_score
    from nonebot_plugin_rikka_extra.sdgb.configs import config

    uid, token = ctx.user_id, ctx.token
    out = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "user_id": uid,
        "api": {},
        "errors": {},
        "payload_used": {},
    }

    for api, payload in (
        ("GetUserDataApi", {"userId": uid}),
        ("GetUserPreviewApi", {"userId": uid, "segaIdAuthKey": "", "token": token, "clientId": config.client_id}),
    ):
        data, kind, err = await _call(ctx, api, payload)
        if data is None and api == "GetUserDataApi":
            data, kind, err = await _call(ctx, api, {"userId": uid, "token": token})
        out["api"][api] = data
        out["payload_used"][api] = kind
        if err:
            out["errors"][api] = err

    try:
        out["api"]["GetUserMusicApi"] = await get_all_score(ctx.maimai_client, ctx.client, uid, token)
    except Exception as exc:
        out["errors"]["GetUserMusicApi"] = f"{type(exc).__name__}: {exc}"

    for name in USER_ENDPOINTS:
        api = f"Get{name}Api"
        payload = {"userId": uid}
        if name == "UserLoginBonus":
            payload = {"userId": uid, "nextIndex": 0, "maxCount": 2000}
        elif name in ("UserCard", "UserFriendSeasonRanking"):
            payload = {"userId": uid, "nextIndex": 0, "maxCount": 100}
        data, kind, err = await _call(ctx, api, payload)
        if data is None:
            payload2 = dict(payload, token=token)
            data, kind, err = await _call(ctx, api, payload2)
        out["api"][api] = data
        out["payload_used"][api] = kind
        if err:
            out["errors"][api] = err

    # Item inventory: the item kind is encoded in the high digits of nextIndex.
    items = {}
    for item_kind in range(0, 16):
        payload = {"userId": uid, "nextIndex": item_kind * 10000000000, "maxCount": 1000}
        data, kind, err = await _call(ctx, "GetUserItemApi", payload)
        if data is None:
            data, kind, err = await _call(ctx, "GetUserItemApi", dict(payload, token=token))
        if data is not None:
            items[str(item_kind)] = data.get("userItemList") or []
    out["api"]["GetUserItemApi"] = items or None
    if not items:
        out["errors"]["GetUserItemApi"] = "no item kinds returned data"

    # Favorite songs (kind=1) and favorite users (kind=2).
    fav = {}
    for fav_kind in (1, 2):
        payload = {"userId": uid, "kind": fav_kind, "nextIndex": 0, "maxCount": 100,
                   "isAllFavoriteItem": False}
        data, kind, err = await _call(ctx, "GetUserFavoriteItemApi", payload)
        if data is None:
            data, kind, err = await _call(ctx, "GetUserFavoriteItemApi", dict(payload, token=token))
        fav[str(fav_kind)] = data
        if err and data is None:
            out["errors"][f"GetUserFavoriteItemApi/{fav_kind}"] = err
    out["api"]["GetUserFavoriteItemApi"] = fav

    # These two endpoints return HTTP 500 in the current CN title server.
    out["errors"].setdefault("GetUserFavoriteApi", "unsupported endpoint (HTTP 500)")
    out["errors"].setdefault("GetUserScoreRankingApi", "unsupported endpoint (HTTP 500)")
    return out


_QR_HIDDEN_RE = re.compile(r"[\ufeff\u200b-\u200f\u202a-\u202e\u2060]")
_QR_URL_RE = re.compile(r"/qrcode/req/(MAID[A-Za-z0-9_-]+)", re.I)
_QR_MAID_RE = re.compile(r"MAID[A-Za-z0-9_-]+", re.I)
_QR_TOKEN_RE = re.compile(r"SGWCMAID[A-Za-z0-9_-]+", re.I)


def normalize_qr(raw: str) -> str:
    """Accept the two QR payloads used by the maimai machine / WeChat.

    The standard payload is ``SGWCMAID<timestamp><code>``.  Some machines show
    a WeChat URL instead, such as
    ``https://wq.waleak.net/qrcode/req/MAID<timestamp><code>.html?...``.  The
    URL carries the same ``MAID...`` token; prefixing it with ``SGWC`` produces
    the standard payload used by ``sdgb_client``.  Also strip BOM/zero-width
    characters and incidental whitespace from copied text.
    """
    text = str(raw or "")
    text = _QR_HIDDEN_RE.sub("", text)
    text = re.sub(r"\s+", "", text).strip('"\'`')
    if not text:
        return ""
    match = _QR_URL_RE.search(text)
    if match:
        return "SGWC" + match.group(1)
    match = _QR_TOKEN_RE.search(text)
    if match:
        token = match.group(0)
        return "SGWCMAID" + token[len("SGWCMAID"):]
    if text.upper().startswith("MAID"):
        match = _QR_MAID_RE.match(text)
        if match:
            return "SGWC" + match.group(0)
    # A few pasted links lose the /qrcode/req/ path but still contain the token.
    match = _QR_MAID_RE.search(text)
    if match:
        return "SGWC" + match.group(0)
    return ""


async def fetch_raw(qr: str, *, hold_lock: bool = False) -> dict:
    """Log in with a fresh QR and return every API response (about a minute).

    Only one Aime QR parse is performed: we parse first to learn the player
    UID, take a per-player lock, and let ``sdgb_client`` reuse that same parse
    response.  The lock stays held through the raw.json write when
    ``hold_lock`` is true (``bind_sync`` releases it after saving).
    """
    qr = normalize_qr(qr)
    if not qr:
        raise ValueError(
            "无法识别二维码：请粘贴 SGWCMAID 开头的文本，或机台/微信链接（包含 MAID...）"
        )
    try:
        from nonebot_plugin_rikka_extra._client import sdgb_client
        from nonebot_plugin_rikka_extra.sdgb.chime import qr_api as raw_qr_api
    except Exception as exc:  # pragma: no cover - depends on optional env
        raise RuntimeError("QR 抓取需要 nonebot-plugin-rikka-extra（Python 3.10/3.11）") from exc
    _install_qr_api_cache()
    qr_response = await raw_qr_api(qr)
    if qr_response.get("errorID") != 0:
        raise RuntimeError("二维码解析失败。可能使用了过期的二维码或是二维码格式不正确。")
    uid = str(qr_response.get("userID") or "")
    if not uid or uid in ("-1", "0"):
        raise RuntimeError("二维码解析失败。可能使用了过期的二维码或是二维码格式不正确。")
    if not concurrency.try_acquire_binding_lock(uid):
        raise concurrency.PlayerBusyError("该玩家正在绑定或同步成绩，请稍后再试；如二维码将过期请重新获取")
    credential = None
    # Auto-update credential capture is intentionally off by default (R9).
    if os.environ.get("MAIMAI_LENS_CAPTURE_CREDENTIAL", "").strip().lower() in (
        "1", "true", "yes", "on",
    ):
        try:
            from . import arcade_sync
            credential = await asyncio.wait_for(arcade_sync.capture_credential(qr), timeout=8)
        except Exception:
            credential = None
    _QR_CACHE.response = (qr, qr_response)
    try:
        async with sdgb_client(qr) as ctx:
            raw = await _fetch_all(ctx)
    except Exception:
        _QR_CACHE.response = None
        concurrency.release_binding_lock()
        raise
    finally:
        _QR_CACHE.response = None
    if credential:
        raw["_arcade_credential"] = credential
    if not hold_lock:
        concurrency.release_binding_lock()
    return raw


def save_raw(result: dict, data_dir: str | Path | None = None) -> tuple[Path, list[Path]]:
    """Write raw.json and portrait(s) under data/players/<uid>/. Returns paths."""
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    player_dir = root / "players" / str(result["user_id"])
    player_dir.mkdir(parents=True, exist_ok=True)
    raw_path = player_dir / "raw.json"
    credential = result.pop("_arcade_credential", None)
    fetched = result.get("fetched_at")
    result["data_meta"] = {
        "full_scan_at": fetched,
        "last_updated_at": fetched,
        "source": "full_scan",
        "pc_stale": False,
    }
    tmp = raw_path.with_name("raw.json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, raw_path)
    if credential:
        try:
            from . import arcade_sync
            arcade_sync.save_credential(result["user_id"], credential, root)
        except Exception:
            pass

    portraits: list[Path] = []
    portrait = result["api"].get("GetUserPortraitApi") or {}
    plist = portrait.get("userPortraitList") or []
    for i, item in enumerate(plist):
        b64 = item.get("divData")
        if not b64:
            continue
        try:
            data = base64.b64decode(b64)
        except Exception:
            continue
        name = "portrait.jpg" if len(plist) == 1 else f"portrait_{i}.jpg"
        target = player_dir / name
        target.write_bytes(data)
        portraits.append(target)
    return raw_path, portraits


def bind_sync(qr: str, data_dir: str | Path | None = None) -> dict:
    """Synchronous helper for the web server (runs one asyncio loop).

    The per-player lock is held until raw.json (and any credential/portrait
    side files) has been atomically written.
    """
    started = time.time()
    try:
        raw = asyncio.run(fetch_raw(qr, hold_lock=True))
        raw_path, portraits = save_raw(raw, data_dir)
        raw["_saved"] = {"raw": str(raw_path), "portraits": [str(p) for p in portraits],
                         "elapsed_seconds": round(time.time() - started, 1)}
        return raw
    finally:
        concurrency.release_binding_lock()
