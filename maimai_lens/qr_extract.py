# -*- coding: utf-8 -*-
"""Read every player endpoint reachable after a CN maimai QR login.

The heavy lifting uses ``nonebot-plugin-rikka-extra`` (Python 3.10/3.11).
This module is import-safe without that dependency; it is imported lazily by
the web API and the CLI extractor.

The QR code is single-use.  ``sdgb_client`` keeps the title-server session for
about one minute and then logs out.  The web server returns fetched data before
that wait and keeps the player lock/slot until logout is confirmed via
``bind_worker``.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import concurrency, pending_logout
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

# A fresh QR may be submitted by more than one browser at the same time.  We
# reserve its hash before the single Aime parse and release it only after the
# background safe logout, so the duplicate request gets an immediate 409 and
# the one-time QR is never parsed twice.  Only a hash is held, in memory.
_ACTIVE_QR_LOCK = threading.Lock()
_ACTIVE_QRS: dict[str, object] = {}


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
    if not hold_lock:
        concurrency.release_binding_lock()
    return raw



def _bind_log(fmt: str, *args) -> None:
    try:
        sys.stderr.write("[bind] " + (fmt % args) + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def _active_qr_digest(qr: str) -> str:
    return hashlib.sha256(qr.encode("utf-8")).hexdigest()


def _reserve_active_qr(qr: str) -> str:
    digest = _active_qr_digest(qr)
    with _ACTIVE_QR_LOCK:
        if digest in _ACTIVE_QRS:
            raise concurrency.PlayerBusyError(
                "该二维码正在绑定或同步，或正在等待后台安全登出，请勿重复提交"
            )
        _ACTIVE_QRS[digest] = None
    return digest


def _release_active_qr(digest: str | None) -> None:
    if not digest:
        return
    with _ACTIVE_QR_LOCK:
        _ACTIVE_QRS.pop(digest, None)


async def _prepare_bind(qr: str):
    """Parse a QR once, take the per-uid lock, and return (qr, uid, client, digest)."""
    qr = normalize_qr(qr)
    if not qr:
        raise ValueError(
            "无法识别二维码：请粘贴 SGWCMAID 开头的文本，或机台/微信链接（包含 MAID...）"
        )
    digest = _reserve_active_qr(qr)
    try:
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
            raise concurrency.PlayerBusyError(
                "该玩家正在绑定或同步成绩，请稍后再试；如二维码将过期请重新获取"
            )
        with _ACTIVE_QR_LOCK:
            _ACTIVE_QRS[digest] = uid
        _QR_CACHE.response = (qr, qr_response)
        return qr, uid, sdgb_client, digest
    except BaseException:
        _release_active_qr(digest)
        raise


async def _capture_credential_after_login(qr: str, uid: str, data_dir, bind_id: str = "") -> dict:
    """Capture the long-lived credential after login + full data fetch.

    Runs only inside the still-open official session, after ``_fetch_all``
    succeeded.  It is deliberately non-fatal: any failure is returned as a
    structured status so the bind response/logout continue.  The QR is never
    logged or persisted.
    """
    started = time.monotonic()
    try:
        from . import arcade_sync
        status = await arcade_sync.capture_and_store_credential(uid, qr, data_dir)
    except Exception as exc:
        status = {
            "state": "failed",
            "message": "凭据捕获失败：%s" % type(exc).__name__,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "had_credential": False,
            "has_credential": False,
        }
    try:
        _bind_log(
            "%s auto-refresh-capture uid=%s phase=after_login_after_fetch state=%s elapsed=%sms message=%s",
            bind_id or "b?", uid, status.get("state"), status.get("elapsed_ms"),
            status.get("message"),
        )
    except Exception:
        pass
    return status


async def bind_worker(
    qr: str,
    data_dir: str | Path | None,
    on_ready,
    *,
    bind_id: str = "",
    request_started: float | None = None,
    request_started_at: float | None = None,
    queue_seconds: float = 0.0,
) -> None:
    """Fetch data, signal the HTTP waiter, then finish the 62s safe logout.

    ``on_ready`` is called exactly once after raw.json has been atomically
    saved, or when the bind fails before data is available.  It runs *before*
    the official logout wait.  The per-uid lock is deliberately released only
    after ``sdgb_client`` exits (logout confirmed or failed), so the web layer
    keeps the concurrency slot until the same point.
    """
    started = request_started if request_started is not None else time.monotonic()
    ready_sent = False
    lock_acquired = False
    session_started = False
    active_qr = None
    uid = None

    def signal(payload: dict) -> None:
        nonlocal ready_sent
        if ready_sent:
            return
        ready_sent = True
        try:
            on_ready(payload)
        except Exception as exc:  # keep the logout lifecycle independent of UI
            _bind_log("%s ready-callback failed: %s", bind_id or "b?", exc)

    try:
        qr, uid, sdgb_client, active_qr = await _prepare_bind(qr)
        lock_acquired = True
        try:
            async with sdgb_client(qr) as ctx:
                session_started = True
                try:
                    pending_logout.mark_pending(
                        uid, data_dir, bind_id, request_started_at
                    )
                except Exception as exc:
                    _bind_log("%s pending-logout marker write failed uid=%s: %s", bind_id or "b?", uid, exc)
                try:
                    raw = await _fetch_all(ctx)
                    # Capture only after the title-server login and all API reads
                    # have succeeded.  Failure must not abort binding/logout.
                    capture_status = await _capture_credential_after_login(
                        qr, uid, data_dir, bind_id=bind_id)
                    raw_path, portraits = save_raw(
                        raw, data_dir, auto_refresh_capture=capture_status)
                    raw["_saved"] = {
                        "raw": str(raw_path),
                        "portraits": [str(p) for p in portraits],
                        "elapsed_seconds": round(time.monotonic() - started, 1),
                    }
                    signal({
                        "ok": True,
                        "raw": raw,
                        "uid": uid,
                        "queue_seconds": queue_seconds,
                        "data_seconds": round(time.monotonic() - started, 1),
                    })
                except BaseException as exc:
                    signal({
                        "ok": False,
                        "error": exc,
                        "uid": uid,
                        "queue_seconds": queue_seconds,
                        "phase": "fetch/save",
                        "busy": False,
                    })
        except BaseException as exc:
            # This is either a login failure (session never started) or a
            # background logout failure (session started and cleanup raised).
            if session_started:
                try:
                    pending_logout.mark_error(
                        uid, data_dir, bind_id,
                        "%s: %s" % (type(exc).__name__, exc),
                        request_started_at,
                    )
                except Exception as marker_exc:
                    _bind_log("%s pending-logout error marker failed uid=%s: %s", bind_id or "b?", uid, marker_exc)
                _bind_log(
                    "%s background safe logout failed uid=%s total=%.1fs error=%s: %s",
                    bind_id or "b?", uid, time.monotonic() - started,
                    type(exc).__name__, exc,
                )
            if not ready_sent:
                signal({
                    "ok": False,
                    "error": exc,
                    "uid": uid,
                    "queue_seconds": queue_seconds,
                    "phase": "cleanup" if session_started else "login",
                    "busy": False,
                })
        else:
            if session_started:
                pending_logout.clear(uid, data_dir)
                _bind_log(
                    "%s background safe logout confirmed uid=%s total=%.1fs",
                    bind_id or "b?", uid, time.monotonic() - started,
                )
    except BaseException as exc:
        if not ready_sent:
            signal({
                "ok": False,
                "error": exc,
                "uid": uid,
                "queue_seconds": queue_seconds,
                "phase": "prepare",
                "busy": isinstance(exc, concurrency.PlayerBusyError),
            })
    finally:
        _QR_CACHE.response = None
        _release_active_qr(active_qr)
        if lock_acquired:
            concurrency.release_binding_lock()

def save_raw(result: dict, data_dir: str | Path | None = None, *,
             auto_refresh_capture: dict | None = None) -> tuple[Path, list[Path]]:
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
    if auto_refresh_capture is not None:
        result["data_meta"]["auto_refresh_capture"] = auto_refresh_capture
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
    """Legacy synchronous helper that waits for logout before returning.

    The web server now uses :func:`bind_worker` so the HTTP response can be
    written before the 62-second safe logout.  This function remains for
    compatibility and holds the per-player lock until everything finishes.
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
