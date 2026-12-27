# -*- coding: utf-8 -*-
"""Static PWA server + per-browser QR intake, B50 and analysis.

Each browser gets an opaque session cookie; a QR bind extracts the player's
data once, returns it after saving, and finishes the official 62-second safe
logout in a background worker that keeps the player lock and concurrency slot.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import ipaddress
import json
import logging
import os
import secrets
import sys
import threading
import time
import urllib.parse
from collections import deque
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from maimai_lens import arcade_queue, arcades, avatar, chartsearch, pending_logout, player, progress, qq_bridge, recommend, regions  # noqa: E402
from maimai_lens.concurrency import PlayerBusyError, parse_bind_concurrency  # noqa: E402
from maimai_lens.paths import DATA_DIR  # noqa: E402

DATA_DIR = Path(DATA_DIR)
PLAYERS_DIR = DATA_DIR / "players"
SESSIONS_PATH = DATA_DIR / "sessions.json"
NATIONAL_RANKS_PATH = DATA_DIR / "national_ranks.json"
INVITE_CODE = os.environ.get("MAIMAI_LENS_INVITE", "")
# Development only: expose one local player when no cookie is present. Never
# set this when the server is shared with other people.
DEV_UID = os.environ.get("MAIMAI_LENS_DEV_UID", "")
try:
    AUTO_REFRESH_MINUTES = float(os.environ.get("MAIMAI_LENS_AUTO_REFRESH_MINUTES", "30"))
except ValueError:
    AUTO_REFRESH_MINUTES = 30.0
BIND_CONCURRENCY = parse_bind_concurrency(
    os.environ.get("MAIMAI_LENS_BIND_CONCURRENCY", "12")
)

# Simple per-client API abuse protection.  This is not a substitute for
# authentication; put a real auth/proxy in front before opening the service
# beyond a small test group.  Override MAIMAI_LENS_RATE_LIMIT=0 to disable.
RATE_LIMIT_ENABLED = os.environ.get("MAIMAI_LENS_RATE_LIMIT", "1").strip().lower() not in (
    "0", "false", "off", "no",
)
TRUST_PROXY_HEADERS = os.environ.get("MAIMAI_LENS_TRUST_PROXY", "1").strip().lower() not in (
    "0", "false", "off", "no",
)
# (limit, window_seconds).  API paths not listed use DEFAULT_RATE_LIMIT.
RATE_LIMITS = {
    ("GET", "/api/chains"): (60, 60),
    ("GET", "/api/breakdown"): (120, 60),
    ("GET", "/api/focus"): (120, 60),
    ("GET", "/api/analysis"): (60, 60),
    ("GET", "/api/scores"): (120, 60),
    ("GET", "/api/review"): (120, 60),
    ("GET", "/api/ability"): (60, 60),
    ("GET", "/api/b50"): (120, 60),
    ("POST", "/api/b50"): (30, 600),
    ("POST", "/api/refresh"): (20, 60),
    ("POST", "/api/auto-refresh/enable"): (20, 600),
    ("GET", "/api/avatar"): (120, 60),
    ("GET", "/api/me"): (300, 60),
    ("GET", "/api/arcades"): (240, 60),
    ("GET", "/api/recommend"): (60, 60),
    ("GET", "/api/queue/store"): (120, 60),
    ("GET", "/api/queue/my"): (120, 60),
    ("POST", "/api/queue/join"): (20, 600),
    ("POST", "/api/queue/leave"): (30, 600),
    ("POST", "/api/queue/complete"): (30, 600),
    ("POST", "/api/queue/status"): (120, 60),
    ("GET", "/api/arcades/map"): (240, 60),
    ("GET", "/api/arcades/meta"): (120, 60),
    ("GET", "/api/arcades/status"): (60, 60),
    ("GET", "/api/charts"): (240, 60),
    ("GET", "/api/tables"): (120, 60),
    ("GET", "/api/progress"): (120, 60),
    ("GET", "/api/qq/status"): (300, 60),
    ("POST", "/api/qq/bind-code"): (30, 600),
    ("POST", "/api/qq/unbind"): (20, 600),
}
DEFAULT_RATE_LIMIT = (300, 60)
RATE_LIMIT_EXEMPT = {"/api/health"}
INVITE_FAILURE_LIMIT = 10
INVITE_FAILURE_WINDOW = 600

# Auto-refresh and manual score sync stay exclusive with each other. QR binds
# for *different players* may run in parallel: each sdgb_client owns its own
# HTTP client and official login session, and the 62-second safe logout wait is
# mostly idle time. Keep the concurrency bounded so one burst does not hammer
# the title server or keep too many sessions open.
_bind_lock = threading.Lock()
_bind_gate = threading.BoundedSemaphore(BIND_CONCURRENCY)
_session_lock = threading.Lock()
_cache_lock = threading.Lock()
_CACHE = {}
_QQ_BRIDGE = None
_qq_bridge_lock = threading.Lock()
_bind_log_lock = threading.Lock()
_bind_log_seq = 0


def _next_bind_id() -> str:
    global _bind_log_seq
    with _bind_log_lock:
        _bind_log_seq += 1
        seq = _bind_log_seq
    return "b%d" % seq


def _client_ip_from(peer: str, forwarded_for: str | None) -> str:
    """Best-effort client identity for rate limiting behind Tailscale Funnel.

    Funnel/Serve terminates on this machine and appends the original client to
    X-Forwarded-For; the local TCP peer is loopback.  Trust the last hop only
    in that loopback-proxy case.  Direct non-loopback peers always keep their
    own address.
    """
    peer = str(peer or "").strip()
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer or "unknown"
    if not peer_ip.is_loopback or not TRUST_PROXY_HEADERS or not forwarded_for:
        return str(peer_ip)
    candidates = [part.strip() for part in str(forwarded_for).split(",") if part.strip()]
    if not candidates:
        return str(peer_ip)
    try:
        return str(ipaddress.ip_address(candidates[-1]))
    except ValueError:
        return str(peer_ip)


_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_EVENTS: dict = {}


def _rate_limit_take(identity: str, bucket: str, limit: int, window: float, now: float | None = None):
    """Take one token from a sliding window.  Returns (allowed, retry_seconds)."""
    if limit <= 0 or window <= 0:
        return True, 0
    now = time.monotonic() if now is None else float(now)
    key = (str(identity), str(bucket))
    with _RATE_LIMIT_LOCK:
        events = _RATE_LIMIT_EVENTS.setdefault(key, deque())
        while events and now - events[0] >= window:
            events.popleft()
        if len(events) >= limit:
            retry = max(1, int(window - (now - events[0]) + 0.999))
            return False, retry
        events.append(now)
        if len(_RATE_LIMIT_EVENTS) > 20000:
            for k in [k for k, v in _RATE_LIMIT_EVENTS.items() if not v]:
                _RATE_LIMIT_EVENTS.pop(k, None)
        return True, 0


def reset_rate_limits(identity: str | None = None) -> None:
    with _RATE_LIMIT_LOCK:
        if identity is None:
            _RATE_LIMIT_EVENTS.clear()
            return
        for key in [k for k in _RATE_LIMIT_EVENTS if k[0] == str(identity)]:
            _RATE_LIMIT_EVENTS.pop(key, None)


def clear_rate_limit_bucket(identity: str, bucket: str) -> None:
    with _RATE_LIMIT_LOCK:
        _RATE_LIMIT_EVENTS.pop((str(identity), str(bucket)), None)


def _rate_limit_route(method: str, path: str):
    if path in RATE_LIMIT_EXEMPT:
        return None
    if (method, path) in RATE_LIMITS:
        return RATE_LIMITS[(method, path)]
    if path.startswith("/api/"):
        return DEFAULT_RATE_LIMIT
    return None


def _stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _log_bind(fmt, *args) -> None:
    sys.stderr.write("[bind] " + (fmt % args) + "\n")
    sys.stderr.flush()


def _log_api(fmt, *args) -> None:
    sys.stderr.write("[api] " + (fmt % args) + "\n")
    sys.stderr.flush()


def _iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _log_startup_pending_logouts() -> None:
    pending = pending_logout.list_pending(DATA_DIR)
    if not pending:
        _log_bind("startup pending-safe-logout markers=0")
        return
    for item in pending:
        _log_bind(
            "startup pending-safe-logout marker uid=%s bind=%s state=%s updated=%s%s",
            item.get("uid"), item.get("bind_id", ""), item.get("state", ""),
            item.get("updated_at", ""),
            (" error=" + str(item.get("error"))) if item.get("error") else "",
        )


def _start_bind_worker(bind_id, qr, bind_started, bind_started_epoch, ready):
    """Own the bind gate until the background safe logout finishes."""
    def run():
        acquired = False
        queue_seconds = 0.0
        try:
            _bind_gate.acquire()
            acquired = True
            queue_seconds = time.monotonic() - bind_started
            _log_bind("%s slot-acquired queue=%.1fs", bind_id, queue_seconds)
            from maimai_lens import qr_extract
            asyncio.run(qr_extract.bind_worker(
                qr,
                DATA_DIR,
                ready.set_result,
                bind_id=bind_id,
                request_started=bind_started,
                request_started_at=bind_started_epoch,
                queue_seconds=queue_seconds,
            ))
        except BaseException as exc:
            if not ready.done():
                ready.set_result({
                    "ok": False,
                    "error": exc,
                    "uid": None,
                    "queue_seconds": queue_seconds,
                    "phase": "worker",
                    "busy": isinstance(exc, PlayerBusyError),
                })
            _log_bind(
                "%s worker-error elapsed=%.1fs error=%s: %s",
                bind_id, time.monotonic() - bind_started, type(exc).__name__, exc,
            )
        finally:
            # The slot is held through the 62-second logout wait, not just
            # until the HTTP response is written.
            if acquired:
                _bind_gate.release()
                _log_bind("%s slot-released elapsed=%.1fs", bind_id, time.monotonic() - bind_started)

    thread = threading.Thread(target=run, name="bind-" + bind_id, daemon=True)
    thread.start()


def _configure_sdgb_logout_logging() -> None:
    """Print the sdgb client's logout confirmation for bind acceptance.

    The third-party sdgb client logs the 62-second wait and ``登出已确认`` at
    DEBUG.  Keep only logout-related records: its other DEBUG records can
    include proxy configuration, which should not be written to the log.
    """
    logger = logging.getLogger("sdgb_workflow")
    if getattr(logger, "_maimai_lens_configured", False):
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[sdgb] %(message)s"))
    handler.addFilter(lambda record: "登出" in record.getMessage())
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    logger._maimai_lens_configured = True


def _load_sessions() -> dict:
    try:
        data = json.loads(SESSIONS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_sessions(sessions: dict) -> None:
    SESSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSIONS_PATH.write_text(json.dumps(sessions, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        SESSIONS_PATH.chmod(0o600)
    except OSError:
        pass


def _new_session(uid) -> str:
    sid = secrets.token_urlsafe(24)
    with _session_lock:
        sessions = _load_sessions()
        sessions[sid] = {"uid": str(uid), "created": int(time.time())}
        _save_sessions(sessions)
    return sid


def _uid_from_cookie(handler) -> str | None:
    cookie = SimpleCookie()
    try:
        cookie.load(handler.headers.get("Cookie") or "")
    except Exception:
        pass
    morsel = cookie.get("ml_sid")
    if morsel is not None:
        with _session_lock:
            sessions = _load_sessions()
        uid = (sessions.get(morsel.value) or {}).get("uid")
        if uid:
            return str(uid)
    return str(DEV_UID) if DEV_UID else None


def _chart_catalog():
    if "chart_catalog" in _CACHE:
        return _CACHE["chart_catalog"]
    rows = _rows()
    with _cache_lock:
        if "chart_catalog" not in _CACHE:
            _CACHE["chart_catalog"] = chartsearch.load_catalog(rows, data_dir=DATA_DIR)
    return _CACHE["chart_catalog"]


def _chart_index_map():
    if "chart_index" not in _CACHE:
        catalog = _chart_catalog()
        with _cache_lock:
            if "chart_index" not in _CACHE:
                _CACHE["chart_index"] = {
                    str(item.get("chart_id")): item.get("index")
                    for item in catalog
                    if item.get("kind") == "chart" and item.get("chart_id") and item.get("index") is not None
                }
    return _CACHE["chart_index"]


def _qq_bridge():
    global _QQ_BRIDGE
    if _QQ_BRIDGE is None:
        with _qq_bridge_lock:
            if _QQ_BRIDGE is None:
                _QQ_BRIDGE = qq_bridge.QQBridge(DATA_DIR)
    return _QQ_BRIDGE


def _rows():
    if "rows" not in _CACHE:
        with _cache_lock:
            if "rows" not in _CACHE:
                from maimai_lens import b50
                rows = b50.load_features()
                regions.annotate_rows(rows)
                _CACHE["rows"] = rows
    return _CACHE["rows"]


def _chart_stats():
    if "stats" not in _CACHE:
        with _cache_lock:
            if "stats" not in _CACHE:
                try:
                    _CACHE["stats"] = json.loads((DATA_DIR / "chart_stats.json").read_text(encoding="utf-8"))["charts"]
                except Exception:
                    _CACHE["stats"] = None
    return _CACHE["stats"]


def _national_top_percent(uid):
    """Optional, manually maintained national-rank percentage for share images.

    This is not an official ranking feed.  It lives in a local data file so the
    B50/ability pages and the full poster can show the same value without
    fabricating a "national top" number from the rating.  Missing/invalid values
    disable the field.
    """
    try:
        data = json.loads(NATIONAL_RANKS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    value = data.get(str(uid))
    if isinstance(value, dict):
        value = value.get("top_percent")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0 or number > 100:
        return None
    return round(number, 1)


def _data_meta(uid, raw_player):
    meta = player.data_meta(raw_player)
    # Older binds may carry historical one-code capture results; the current
    # two-step flow never captures during bind and must not show that red state.
    meta.pop("auto_refresh_capture", None)
    try:
        from maimai_lens import arcade_sync
        meta["auto_refresh_available"] = arcade_sync.available()
        meta["auto_refresh_enabled"] = arcade_sync.has_credential(uid, DATA_DIR)
        state = arcade_sync.load_refresh_state(uid, DATA_DIR)
        if state:
            meta["auto_refresh_last_error"] = state.get("last_error")
            meta["auto_refresh_last_error_at"] = state.get("last_error_at")
    except Exception:
        meta["auto_refresh_available"] = False
        meta["auto_refresh_enabled"] = False
    return meta


def _queue_error_status(exc):
    if getattr(exc, "code", "") == "not_bound":
        return 404
    if getattr(exc, "code", "") == "rate_limited":
        return 429
    if getattr(exc, "code", "") in ("already_queued", "multiple_queues", "queue_full"):
        return 409
    return 400


def _queue_error_payload(exc):
    payload = {"ok": False, "error": str(getattr(exc, "message", None) or exc),
               "code": str(getattr(exc, "code", "queue_error"))}
    if getattr(exc, "retry_after", None):
        payload["retry_after"] = int(exc.retry_after)
    if getattr(exc, "extra", None):
        payload["extra"] = exc.extra
    return payload


def _queue_display_name(uid):
    raw = player.load_raw(uid, DATA_DIR) or {}
    user = (((raw.get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {})
    return str(user.get("userName") or "玩家")[:40]


def _read_json_body(handler, limit=16384):
    length = int(handler.headers.get("Content-Length") or 0)
    if length < 0 or length > limit:
        raise ValueError("body too large")
    return json.loads(handler.rfile.read(length) or b"{}")


def _chart_brief(c):
    chart_id = c.get("chart_id")
    chart_regions = c.get("regions")
    if chart_regions is None:
        chart_regions = regions.chart_regions(chart_id)
    return {"title": c.get("title"), "difficulty_name": c.get("difficulty_name"),
            "level": c.get("level"), "level_num": c.get("level_num"),
            "chart_id": chart_id, "song_id": c.get("song_id"),
            "regions": list(chart_regions or [])}


def _pc_map(uid):
    if not uid:
        return {}
    out = {}
    for r in player.load_analysis_records(uid, _rows(), DATA_DIR):
        out[(str(r["song_id"]), r["difficulty"])] = r
    return out


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def log_message(self, fmt, *args):
        if "/api/" in (self.path or ""):
            sys.stderr.write("[api] " + (fmt % args) + "\n")

    def log_request(self, code="-", size="-"):
        # API query strings must never enter the shared log (QQ openids are
        # passed by the internal bridge, and other routes can carry filters).
        if "/api/" in (self.path or ""):
            path = (self.path or "").split("?", 1)[0]
            sys.stderr.write('[api] "%s %s %s" %s %s\n' % (
                self.command or "?", path, self.request_version or "HTTP/1.1", code, size))
            return
        super().log_request(code=code, size=size)

    def _json(self, code, obj, cookie=None, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        for name, value in (headers or {}).items():
            self.send_header(str(name), str(value))
        self.end_headers()
        self.wfile.write(body)

    def _text(self, code, text, content_type="text/plain; charset=utf-8"):
        body = str(text or "").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _client_ip(self) -> str:
        return _client_ip_from(
            (self.client_address or ("unknown", 0))[0],
            self.headers.get("X-Forwarded-For"),
        )

    def _rate_limit_allowed(self) -> bool:
        if not RATE_LIMIT_ENABLED:
            return True
        path = urllib.parse.urlparse(self.path).path
        method = (self.command or "").upper()
        limits = _rate_limit_route(method, path)
        if not limits:
            return True
        limit, window = limits
        identity = self._client_ip()
        allowed, retry = _rate_limit_take(identity, method + " " + path, limit, window)
        if allowed:
            return True
        self._json(429, {
            "ok": False,
            "error": "请求太频繁，请稍后再试",
            "code": "rate_limited",
            "retry_after": retry,
        }, headers={"Retry-After": str(retry)})
        return False

    def _handle_auto_refresh_enable(self) -> None:
        uid = _uid_from_cookie(self)
        if not uid:
            return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
            from maimai_lens import qr_extract
            qr = qr_extract.normalize_qr(data.get("qr") or "")
            if not qr:
                return self._json(400, {
                    "ok": False,
                    "error": "认不出这个二维码。请粘贴 SGWCMAID 开头的文字，或机台/微信里带 MAID 的链接。",
                })
            if not player.load_raw(uid, DATA_DIR):
                return self._json(404, {"ok": False, "error": "找不到玩家数据，先到 B50 页扫码同步一次。"})
            if not _bind_lock.acquire(blocking=False):
                return self._json(409, {"ok": False, "error": "正在绑定或同步，稍微等一下再试。"})
            try:
                from maimai_lens import arcade_sync
                import sys
                sys.stderr.write("[auto-refresh-enable] uid=%s start\n" % uid)
                sys.stderr.flush()
                result = arcade_sync.enable_credential_sync(uid, qr, DATA_DIR, wait=False)
                raw_after = player.load_raw(uid, DATA_DIR)
                if raw_after:
                    result["meta"] = _data_meta(uid, raw_after)
                result["auto_refresh_enabled"] = arcade_sync.has_credential(uid, DATA_DIR)
                sys.stderr.write("[auto-refresh-enable] uid=%s ok saved=%s\n" % (
                    uid, result.get("credential_saved")))
                sys.stderr.flush()
                return self._json(200, result)
            except PlayerBusyError as e:
                return self._json(409, {"ok": False, "error": str(e)})
            except arcade_sync.ArcadeSyncError as e:
                sys.stderr.write("[auto-refresh-enable] uid=%s failed=%s\n" % (uid, e))
                sys.stderr.flush()
                return self._json(400, {"ok": False, "error": str(e)})
            except Exception as e:
                sys.stderr.write("[auto-refresh-enable] uid=%s error=%s: %s\n" % (
                    uid, type(e).__name__, e))
                sys.stderr.flush()
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
            finally:
                _bind_lock.release()
        except Exception as e:
            return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

    def _cookie_header(self, sid):
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        parts = [f"ml_sid={sid}", "Path=/", "HttpOnly", "SameSite=Lax", "Max-Age=31536000"]
        if proto == "https":
            parts.append("Secure")
        return "; ".join(parts)

    def do_GET(self):
        raw = self.path.split("?")[0]
        if not self._rate_limit_allowed():
            return
        # serve precompressed static assets for mobile networks
        if raw.endswith((".json", ".js", ".css")) and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            gz = os.path.join(HERE, raw.lstrip("/") + ".gz")
            if os.path.exists(gz):
                data = open(gz, "rb").read()
                ctype = {"json": "application/json; charset=utf-8", "js": "text/javascript; charset=utf-8",
                         "css": "text/css; charset=utf-8"}[raw.rsplit(".", 1)[-1]]
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=600" if raw == "/data/charts.json" else "no-cache")
                self.end_headers()
                self.wfile.write(data)
                return

        if raw == "/api/config":
            region_data = regions.load_region_data()
            return self._json(200, {
                "invite_required": bool(INVITE_CODE),
                "bind_concurrency": BIND_CONCURRENCY,
                "default_region": "cn",
                "region_stats": region_data.get("stats") or {},
            })

        if raw == "/api/health":
            pending = pending_logout.list_pending(DATA_DIR)
            return self._json(200, {
                "ok": True,
                "bind_concurrency": BIND_CONCURRENCY,
                "pending_logout_count": len(pending),
                "pending_logout_error_count": sum(1 for p in pending if p.get("state") == "error"),
            })

        if raw == "/api/avatar":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            icon_path = avatar.avatar_path(uid, DATA_DIR)
            if icon_path is None:
                try:
                    icon_path = avatar.ensure_icon(uid, DATA_DIR)
                except Exception:
                    icon_path = None
            if icon_path is not None:
                try:
                    data = icon_path.read_bytes()
                except OSError:
                    data = b""
                if data:
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "private, no-cache")
                    self.end_headers()
                    self.wfile.write(data)
                    return
            return self._json(404, {"ok": False, "error": "这个账号没有头像。"})

        if raw == "/api/me":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            raw_player = player.load_raw(uid, DATA_DIR)
            if not raw_player:
                return self._json(404, {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"})
            profile = player.build_profile(raw_player, _rows())
            return self._json(200, {"ok": True, "user_id": uid, "user": profile["user"]})

        if raw == "/api/recommend":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            try:
                out = _api_recommend(uid)
                status = 200 if out.get("ok") else 400
                return self._json(status, out)
            except Exception:
                _log_api("recommend failed")
                return self._json(400, {"ok": False, "error": "随机推分暂时读取失败，请稍后重试"})

        if raw in ("/api/queue/store", "/api/queue/my"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                if raw == "/api/queue/my":
                    uid = _uid_from_cookie(self)
                    if not uid:
                        return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
                    return self._json(200, arcade_queue.my_entries(DATA_DIR, uid))
                uid = _uid_from_cookie(self)
                arcade_id = (qs.get("arcade_id") or [""])[0]
                if not str(arcade_id).strip():
                    return self._json(400, {"ok": False, "error": "缺少 arcade_id"})
                out = arcade_queue.store_status(DATA_DIR, arcade_id, player_uid=uid)
                out["bound"] = bool(uid)
                return self._json(200, out)
            except arcade_queue.QueueError as exc:
                headers = {"Retry-After": str(int(exc.retry_after))} if exc.retry_after else None
                return self._json(_queue_error_status(exc), _queue_error_payload(exc), headers=headers)
            except Exception:
                _log_api("queue read failed path=%s", raw)
                return self._json(400, {"ok": False, "error": "排卡暂时读取失败，请稍后重试"})

        if raw == "/api/qq/status":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            try:
                status = _qq_bridge().status_by_uid(uid)
                return self._json(200, {"ok": True, **status})
            except Exception:
                _log_api("qq status failed uid=%s", uid)
                return self._json(500, {"ok": False, "error": "QQ 绑定状态读取失败，请稍后重试"})

        if raw in ("/api/scores", "/api/review"):
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            try:
                out = _api_scores(uid) if raw == "/api/scores" else _api_review(uid)
                if not out.get("ok"):
                    return self._json(404, out)
                return self._json(200, out)
            except Exception:
                # Don't expose internal exception names/tracebacks in the page.
                _log_api("review/scores failed path=%s uid=%s", raw, uid)
                return self._json(400, {
                    "ok": False,
                    "error": "成绩数据读取失败，请稍后重试" if raw == "/api/scores"
                    else "回顾数据读取失败，请稍后重试",
                })

        if raw == "/api/b50":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            raw_player = player.load_raw(uid, DATA_DIR)
            if not raw_player:
                return self._json(404, {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"})
            try:
                out = player.build_b50(raw_player, _rows())
                profile = player.build_profile(raw_player, _rows())
                out["user"] = profile["user"]
                out["score_count"] = profile.get("score_count")
                out["total_pc"] = profile.get("total_pc")
                out["national_top_percent"] = _national_top_percent(uid)
                out["meta"] = _data_meta(uid, raw_player)
                return self._json(200, out)
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

        if raw in ("/api/tables", "/api/progress"):
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            raw_player = player.load_raw(uid, DATA_DIR)
            if not raw_player:
                return self._json(404, {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"})
            try:
                catalog = _chart_catalog()
                if raw == "/api/progress":
                    summary, _ = progress.build(_rows(), raw_player, catalog=catalog)
                    return self._json(200, {"ok": True, "progress": summary,
                                            "meta": _data_meta(uid, raw_player)})
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                def first(name, default=""):
                    return (qs.get(name) or [default])[0]
                result = progress.table(
                    _rows(), raw_player, catalog=catalog,
                    status=first("status", "all"), q=first("q"),
                    difficulty=first("difficulty"),
                    level_min=first("level_min", None), level_max=first("level_max", None),
                    combo=first("combo"), sync=first("sync"), rank=first("rank"),
                    page=first("page", "1"), page_size=first("page_size", "40"),
                )
                result["meta"] = _data_meta(uid, raw_player)
                return self._json(200, result)
            except ValueError as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except Exception:
                _log_api("tables/progress failed uid=%s", uid)
                return self._json(400, {"ok": False, "error": "成绩表读取失败，请稍后重试"})

        if raw == "/api/charts":
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                def first(name, default=""):
                    return (qs.get(name) or [default])[0]
                result = chartsearch.search(
                    _chart_catalog(),
                    q=first("q"), region=first("region", "cn"),
                    difficulty=first("difficulty"),
                    artist=first("artist"), charter=first("charter"),
                    version=first("version"), category=first("category"),
                    bpm_min=first("bpm_min"), bpm_max=first("bpm_max"),
                    level_min=first("level_min"), level_max=first("level_max"),
                    page=first("page", "1"), page_size=first("page_size", "80"),
                )
                return self._json(200, result)
            except ValueError as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except Exception:
                _log_api("charts search failed")
                return self._json(400, {"ok": False, "error": "谱面搜索读取失败，请稍后重试"})

        if raw.startswith("/api/arcades"):
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                q = (qs.get("q") or [""])[0]
                province = (qs.get("province") or [""])[0]
                city = (qs.get("city") or [""])[0]
                machine = (qs.get("machine") or ["all"])[0]
                maimai_qty = (qs.get("maimai_qty") or ["all"])[0]
                map_filter = (qs.get("map_filter") or ["all"])[0]
                open_filter = (qs.get("open_filter") or ["all"])[0]
                sort = (qs.get("sort") or ["default"])[0]
                if raw == "/api/arcades/meta":
                    return self._json(200, arcades.meta())
                if raw == "/api/arcades/manifest":
                    return self._json(200, arcades.load_manifest())
                if raw == "/api/arcades/source-manifest":
                    return self._json(200, arcades.source_manifest())
                if raw == "/api/arcades/license":
                    return self._text(200, arcades.license_text())
                if raw == "/api/arcades/source":
                    return self._text(200, arcades.source_readme_text())
                if raw == "/api/arcades/status":
                    return self._json(200, arcades.status())
                if raw == "/api/arcades/map":
                    return self._json(200, arcades.map_payload(
                        q=q, province=province, city=city, machine=machine,
                        maimai_qty=maimai_qty, map_filter=map_filter,
                        open_filter=open_filter))
                if raw == "/api/arcades":
                    return self._json(200, arcades.list_stores(
                        q=q, province=province, city=city, machine=machine,
                        maimai_qty=maimai_qty, map_filter=map_filter,
                        open_filter=open_filter, sort=sort,
                        page=(qs.get("page") or ["1"])[0],
                        page_size=(qs.get("page_size") or ["40"])[0],
                    ))
                store_id = raw[len("/api/arcades/"):].strip("/")
                if store_id.isdigit():
                    store = arcades.detail(int(store_id))
                    if not store:
                        return self._json(404, {"ok": False, "error": "没有找到这家机厅"})
                    return self._json(200, {
                        "ok": True, "store": store,
                        "license": arcades.load_manifest().get("license") or "MPL-2.0",
                        "snapshot_at": (arcades.load_manifest().get("source") or {}).get("upstream_manifest_generated_at"),
                    })
                return self._json(404, {"ok": False, "error": "not found"})
            except arcades.ArcadeDataUnavailable as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except Exception as exc:
                _log_api("arcades failed path=%s", raw)
                return self._json(400, {"ok": False, "error": "机厅数据读取失败，请稍后重试"})

        if raw == "/api/chains":
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                return self._json(200, _api_chains(qs, _uid_from_cookie(self)))
            except Exception as e:
                from maimai_lens import multichain
                if isinstance(e, regions.RegionUnavailable):
                    code = "region_unavailable"
                elif isinstance(e, multichain.SegmentsUnavailable):
                    code = "segments_unavailable"
                else:
                    code = "chains_error"
                status = 503 if code == "segments_unavailable" else 400
                return self._json(status, {"ok": False, "error": str(e), "code": code})

        if raw in ("/api/breakdown", "/api/focus", "/api/analysis", "/api/ability"):
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if raw == "/api/analysis":
                    return self._json(200, _api_analysis(qs, _uid_from_cookie(self)))
                if raw == "/api/ability":
                    return self._json(200, _api_ability(qs, _uid_from_cookie(self)))
                if raw == "/api/breakdown":
                    return self._json(200, _api_breakdown(qs))
                return self._json(200, _api_focus(qs, _uid_from_cookie(self)))
            except ValueError as e:
                payload = {"ok": False, "error": str(e)}
                if isinstance(e, regions.RegionUnavailable):
                    payload["code"] = "region_unavailable"
                return self._json(400, payload)
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

        return super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._rate_limit_allowed():
            return
        if path in ("/api/queue/join", "/api/queue/leave", "/api/queue/complete", "/api/queue/status"):
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            try:
                data = _read_json_body(self)
            except Exception:
                return self._json(400, {"ok": False, "error": "提交的内容不对，请刷新后重试。"})
            try:
                if path.endswith("/join"):
                    arcade_id = data.get("arcade_id")
                    if arcade_id is None or str(arcade_id).strip() == "":
                        return self._json(400, {"ok": False, "error": "缺少 arcade_id"})
                    out = arcade_queue.join(
                        DATA_DIR, arcade_id,
                        scope=data.get("scope") or "store",
                        machine_no=data.get("machine_no"),
                        preference=data.get("preference") or "any",
                        player_uid=uid, display_name=_queue_display_name(uid),
                        channel="web",
                    )
                elif path.endswith("/leave"):
                    arcade_id = data.get("arcade_id")
                    out = arcade_queue.leave(DATA_DIR, uid, arcade_id=arcade_id)
                elif path.endswith("/status"):
                    arcade_id = data.get("arcade_id")
                    if arcade_id is None or str(arcade_id).strip() == "":
                        return self._json(400, {"ok": False, "error": "缺少 arcade_id"})
                    out = arcade_queue.store_status(DATA_DIR, arcade_id, player_uid=uid)
                    out["bound"] = True
                else:
                    arcade_id = data.get("arcade_id")
                    out = arcade_queue.complete(DATA_DIR, uid, arcade_id=arcade_id)
                return self._json(200, {"ok": True, **out})
            except arcade_queue.QueueError as exc:
                headers = {"Retry-After": str(int(exc.retry_after))} if exc.retry_after else None
                return self._json(_queue_error_status(exc), _queue_error_payload(exc), headers=headers)
            except Exception:
                _log_api("queue action failed path=%s", path)
                return self._json(400, {"ok": False, "error": "排卡暂时不可用，请稍后重试"})

        if path == "/api/qq/bind-code":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            if not player.load_raw(uid, DATA_DIR):
                return self._json(404, {"ok": False, "error": "找不到玩家数据，先到 B50 页扫码绑定。"})
            try:
                info = _qq_bridge().generate_code(uid)
                return self._json(200, {"ok": True, **info})
            except qq_bridge.QQBridgeError as exc:
                headers = {"Retry-After": str(int(exc.retry_after))} if exc.retry_after else None
                status = 429 if exc.code in ("code_rate_limited", "too_many_attempts") else 400
                payload = {"ok": False, "error": exc.message, "code": exc.code}
                if exc.retry_after:
                    payload["retry_after"] = int(exc.retry_after)
                return self._json(status, payload, headers=headers)
            except Exception:
                _log_api("qq bind-code failed uid=%s", uid)
                return self._json(500, {"ok": False, "error": "绑定码生成失败，请稍后重试"})
        if path == "/api/qq/unbind":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            try:
                result = _qq_bridge().unbind_by_uid(uid)
                return self._json(200, result)
            except Exception:
                _log_api("qq unbind failed uid=%s", uid)
                return self._json(500, {"ok": False, "error": "解绑失败，请稍后重试"})
        if path == "/api/auto-refresh/enable":
            return self._handle_auto_refresh_enable()
        if path == "/api/refresh":
            uid = _uid_from_cookie(self)
            if not uid:
                return self._json(404, {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"})
            from maimai_lens import arcade_sync
            if not _bind_lock.acquire(blocking=False):
                return self._json(409, {"ok": False, "error": "正在绑定或同步，稍微等一下再试。"})
            try:
                # wait=False: a bind for this uid may still be doing its
                # background safe logout, and R4 requires an immediate 409.
                result = arcade_sync.refresh_player_sync(
                    uid, DATA_DIR, rows=_rows(), wait=False
                )
                raw_after = player.load_raw(uid, DATA_DIR)
                if raw_after:
                    result["meta"] = _data_meta(uid, raw_after)
                return self._json(200, result)
            except PlayerBusyError as e:
                return self._json(409, {"ok": False, "error": str(e)})
            except arcade_sync.ArcadeSyncError as e:
                return self._json(400, {"ok": False, "error": str(e)})
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
            finally:
                _bind_lock.release()
        if path != "/api/b50":
            return self._json(404, {"ok": False, "error": "not found"})
        bind_id = _next_bind_id()
        bind_started = time.monotonic()
        bind_started_epoch = time.time()
        bind_started_at = _stamp()
        queue_seconds = 0.0
        _log_bind("%s start at=%s", bind_id, bind_started_at)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
            from maimai_lens import qr_extract
            qr = qr_extract.normalize_qr(data.get("qr") or "")
            if not qr:
                _log_bind("%s reject reason=unrecognized_qr elapsed=%.1fs", bind_id, time.monotonic() - bind_started)
                return self._json(400, {"ok": False, "error": "认不出这个二维码。请粘贴 SGWCMAID 开头的文字，或机台/微信里带 MAID 的链接。"})
            if INVITE_CODE:
                invite_ok = str(data.get("invite") or "") == INVITE_CODE
                if not invite_ok:
                    allowed, retry = _rate_limit_take(
                        self._client_ip(), "invite-fail",
                        INVITE_FAILURE_LIMIT, INVITE_FAILURE_WINDOW,
                    )
                    if not allowed:
                        _log_bind(
                            "%s reject reason=invite_rate_limit retry=%ss elapsed=%.1fs",
                            bind_id, retry, time.monotonic() - bind_started,
                        )
                        return self._json(429, {
                            "ok": False,
                            "error": "邀请码试错太多次了，过一会儿再试。",
                            "code": "invite_rate_limited",
                            "retry_after": retry,
                        }, headers={"Retry-After": str(retry)})
                    _log_bind("%s reject reason=invite elapsed=%.1fs", bind_id, time.monotonic() - bind_started)
                    return self._json(401, {"ok": False, "error": "需要邀请码，向分享链接给你的人要。"})
                clear_rate_limit_bucket(self._client_ip(), "invite-fail")
                # A correct invite must not be locked out by prior wrong guesses.
                # Failures are tracked under a separate bucket; successful
                # submits clear only that bucket.
            ready = concurrent.futures.Future()
            _start_bind_worker(bind_id, qr, bind_started, bind_started_epoch, ready)
            try:
                ready_result = ready.result(timeout=600)
            except concurrent.futures.TimeoutError:
                _log_bind(
                    "%s wait-timeout start=%s end=%s elapsed=%.1fs",
                    bind_id, bind_started_at, _stamp(), time.monotonic() - bind_started,
                )
                return self._json(503, {"ok": False, "error": "等绑定或读取数据超时了，稍后再试。"})
            if not ready_result.get("ok"):
                err = ready_result.get("error") or RuntimeError("binding failed")
                queue_seconds = ready_result.get("queue_seconds", queue_seconds)
                raise err
            queue_seconds = ready_result.get("queue_seconds", 0.0)
            raw_player = ready_result["raw"]
            profile = player.build_profile(raw_player, _rows())
            sid = _new_session(profile["user_id"])
            elapsed = time.monotonic() - bind_started
            bind_elapsed = (raw_player.get("_saved") or {}).get("elapsed_seconds")
            _log_bind(
                "%s returned(data-visible) uid=%s start=%s end=%s visible=%.1fs queue=%.1fs data=%s rating=%s",
                bind_id, profile["user_id"], bind_started_at, _stamp(), elapsed,
                queue_seconds, ("%.1fs" % bind_elapsed) if bind_elapsed is not None else "?",
                profile.get("rating"),
            )
            out = {
                "ok": True,
                "rating": profile["rating"],
                "rating_b35": profile["rating_b35"],
                "rating_b15": profile["rating_b15"],
                "b35": profile["b35"],
                "b15": profile["b15"],
                "user": profile["user"],
                "score_count": profile.get("score_count"),
                "total_pc": profile.get("total_pc"),
                "meta": _data_meta(profile["user_id"], raw_player),
                "national_top_percent": _national_top_percent(profile["user_id"]),
            }
            return self._json(200, out, cookie=self._cookie_header(sid))
        except PlayerBusyError as e:
            _log_bind(
                "%s busy start=%s end=%s elapsed=%.1fs queue=%.1fs error=%s",
                bind_id, bind_started_at, _stamp(), time.monotonic() - bind_started,
                queue_seconds, e,
            )
            return self._json(409, {"ok": False, "error": str(e)})
        except Exception as e:
            _log_bind(
                "%s fail start=%s end=%s elapsed=%.1fs queue=%.1fs error=%s: %s",
                bind_id, bind_started_at, _stamp(), time.monotonic() - bind_started,
                queue_seconds, type(e).__name__, e,
            )
            return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})


def _qs(qs, name, default=None):
    v = qs.get(name)
    return v[0] if v else default


def _target_error_message(message, difficulty=None, actual_difficulty=None):
    """Map chain.search_target's internal CLI messages to player-facing text."""
    text = str(message or "")
    if text.startswith("no matching chart"):
        wanted = (difficulty or "").strip()
        actual = (actual_difficulty or "").strip()
        if actual and wanted and actual.lower() != wanted.lower():
            return "这首歌是 %s，没有 %s 难度数据；请换一个难度，或先按整首练法。" % (actual, wanted)
        if wanted:
            return "找不到这首歌的 %s 难度数据；请换一个难度，或先按整首练法。" % wanted
        return "这首歌对应难度的数据暂时不可用；请先按整首练法，或换一个难度再试。"
    if text.startswith("target not found"):
        return "找不到这首歌，请从谱面库重新进入。"
    if text.startswith("chart_id not found"):
        return "找不到这首歌的谱面数据，请刷新页面后重试。"
    if "cannot interpret" in text:
        return "难度格式无法识别，请从列表里选择一个难度。"
    return "暂时无法定位这首歌，请刷新页面或换一个目标再试。"


def _api_region(qs):
    return regions.normalize_mode(_qs(qs, "region", "cn"))


def _api_target_lookup(qs, mode=None):
    """Resolve a target inside the requested region.

    chart_id is authoritative and a caller-supplied difficulty is ignored for
    it.  Only a title/query search without chart_id applies a difficulty
    filter, defaulting to Master for compatibility.  With a region mode, the
    target itself must be available there; query-only searches choose from the
    region-filtered pool instead of silently falling back to a non-CN chart.
    """
    rows = _rows()
    mode = mode or _api_region(qs)
    query = _qs(qs, "query", "") or ""
    chart_id = _qs(qs, "chart_id")
    difficulty = _qs(qs, "difficulty")
    try:
        return regions.resolve_target(rows, query, difficulty, chart_id, mode)
    except regions.RegionUnavailable:
        raise
    except SystemExit as exc:
        actual = None
        if chart_id:
            for row in rows:
                if str(row.get("chart_id")) == str(chart_id):
                    actual = row.get("difficulty_name")
                    break
        raise ValueError(_target_error_message(str(exc), difficulty, actual))


def _api_scope(qs):
    """Target + region-filtered candidate rows for a chain endpoint."""
    mode = _api_region(qs)
    target, _ = _api_target_lookup(qs, mode)
    rows = regions.filter_rows(_rows(), mode)
    return target, rows, mode


def _segment_index():
    from maimai_lens import multichain
    if "segment_index" not in _CACHE:
        with _cache_lock:
            if "segment_index" not in _CACHE:
                _CACHE["segment_index"] = multichain.load_segment_index(
                    DATA_DIR / multichain.SEGMENT_INDEX_NAME
                )
    return _CACHE["segment_index"]


CHAIN_RECOMMENDED = {
    "steps": 10,
    "min_level": 0.0,
    "min_gap": 0.45,
    "max_gap": 1.10,
}


def _chain_settings(steps, min_level, min_gap, max_gap):
    return {
        "steps": int(steps),
        "min_level": float(min_level),
        "min_gap": float(min_gap),
        "max_gap": float(max_gap),
    }


def _chain_parse_settings(qs):
    try:
        steps = int(_qs(qs, "steps", 10))
        min_level = float(_qs(qs, "min_level", 0.0) or 0.0)
        min_gap = float(_qs(qs, "min_gap", 0.45) or 0.45)
        max_gap = float(_qs(qs, "max_gap", 1.10) or 1.10)
    except (TypeError, ValueError):
        raise ValueError("首数 / 起点定数 / 相邻步长参数格式不正确")
    if steps < 2 or steps > 14:
        raise ValueError("目标首数必须在 2–14 之间")
    if min_level < 0 or min_gap <= 0 or max_gap < min_gap:
        raise ValueError("起点定数或相邻步长参数不合法")
    return _chain_settings(steps, min_level, min_gap, max_gap)


def _chain_default_min_level(uid, target):
    """High-level default floor for a session player's normal/recommended chain.

    Only used when the caller did not provide an explicit positive floor.  A
    target well below the player's B50 band is capped to target-0.5 so the
    default never becomes a same-level-only chain.
    """
    if not uid:
        return None
    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return None
    try:
        b50 = player.build_b50(raw_player, _rows())
    except Exception:
        return None
    levels = []
    for sec in ("b35", "b15"):
        for item in b50.get(sec) or []:
            try:
                value = float(item.get("level_value"))
            except (TypeError, ValueError):
                continue
            if value > 0:
                levels.append(value)
    if not levels:
        return None
    low = min(levels)
    target_level = float(target.get("level_num") or 0.0)
    cap = max(1.0, target_level - 0.5)
    return round(max(1.0, min(low, cap)), 2)


def _chain_min_level_explicit(qs):
    raw = _qs(qs, "min_level", "")
    try:
        return raw not in (None, "") and float(raw) > 0
    except (TypeError, ValueError):
        return False


def _chain_model(qs):
    raw = str(_qs(qs, "model", "v2") or "v2").lower()
    if raw in ("legacy", "old", "v1"):
        return "legacy"
    return "v2"


def _chain_stamina(qs):
    raw = str(_qs(qs, "stamina", "standard") or "standard").lower()
    return raw if raw in ("light", "standard", "heavy") else "standard"


def _chain_profile(uid, rows, stamina):
    from maimai_lens import chain_v2
    raw = player.load_raw(uid, DATA_DIR) if uid else None
    return chain_v2.build_player_profile(uid, raw, rows, _chart_stats(), today=stamina)


def _chain_actual_v2(result, requested):
    """V2 chain sets can have different lengths; report the top/best route too."""
    actual = _chain_actual(result, requested)
    lengths = list(actual.get("chain_steps") or [])
    if lengths:
        actual["steps"] = max(lengths)
        actual["min_steps"] = min(lengths)
        actual["max_steps"] = max(lengths)
        actual["short_chains"] = [
            {"label": chain.get("label"), "steps": int(chain.get("steps") or 0)}
            for chain in (result.get("chains") or [])
            if int(chain.get("steps") or 0) < int(requested.get("steps") or 0)
        ]
    return actual


def _v2_recommended_chain(chains):
    """Mirror the client's recommended-chain ordering (similarity, then steps)."""
    if not chains:
        return None
    return sorted(
        chains,
        key=lambda c: (
            -(float(c.get("average_similarity") or 0.0)),
            len(c.get("path") or []),
        ),
    )[0]


def _chain_reason_v2(result, requested, actual, relaxed, fallback=False, today="standard"):
    mode = str(result.get("min_level_mode") or "ability")
    suggestion = result.get("min_level_suggestion")
    band = result.get("ability_band") or {}
    low = band.get("comfort_low")
    high = band.get("comfort_high")
    parts = []
    if mode == "locked":
        parts.append("已锁定最低难度 %.1f" % float(requested.get("min_level") or 0.0))
    elif result.get("suggestion_fallback"):
        parts.append("建议起点 %.1f 在部分路线高段不足，已回退到能力带 %s–%s" % (
            float(suggestion or requested.get("min_level") or 0.0),
            ("%.1f" % float(low)) if low is not None else "?",
            ("%.1f" % float(high)) if high is not None else "?",
        ))
    elif mode == "suggested" and suggestion and low is not None and float(suggestion) < float(low) - 1e-9:
        parts.append("按玩家能力带 %.1f–%.1f 安排" % (float(low), float(high)))
    elif mode == "suggested" and suggestion:
        parts.append("已按建议起点 %.1f 优先安排" % float(suggestion))
    elif low is not None and high is not None:
        parts.append("按玩家能力带 %.1f–%.1f 安排" % (float(low), float(high)))
    chains = result.get("chains") or []
    recommended = _v2_recommended_chain(chains)
    if recommended:
        dist = recommended.get("distribution") or {}
        if dist:
            parts.append("推荐链 %d 首舒适带 + %d 首挑战带（含目标）" % (
                int(dist.get("comfort") or 0), int(dist.get("challenge") or 0)))
        sessions = int(recommended.get("session_count") or 1)
        if sessions > 1:
            parts.append("建议拆成 %d 次练" % sessions)
    if int(actual.get("steps") or 0) < int(requested.get("steps") or 0):
        if today == "light":
            parts.append("按今日轻体力保留 %d 首（含目标）" % int(actual["steps"]))
        else:
            parts.append("高段只保留 %d 首（含目标）" % int(actual["steps"]))
    if actual.get("short_chains"):
        parts.append("另有 %d 条路线只保留更少首数" % len(actual["short_chains"]))
    if fallback:
        parts.append("分段练法不可用，已退回整谱单链")
    if not parts:
        parts.append("已按新模型排满 %d 首（含目标）" % int(actual.get("steps") or 0))
    return "；".join(parts) + "。"


def _chain_decorate_v2(result, requested, profile, today, fallback=None):
    data = dict(result)
    actual = _chain_actual_v2(data, requested)
    band = data.get("ability_band") or {}
    locked = bool(data.get("min_level_locked"))
    suggestion = data.get("min_level_suggestion")
    suggestion_fallback = bool(data.get("suggestion_fallback"))
    # The effective hard floor is the ability band; an explicit suggestion is
    # soft.  Only a locked suggestion is allowed to reject a lower result.
    effective_floor = band.get("comfort_low")
    if locked and actual["min_level"] + 0.005 < requested["min_level"]:
        raise ValueError("已锁定最低难度，生成结果低于锁定值，已拒绝返回")
    if effective_floor is not None and actual["min_level"] + 0.005 < float(effective_floor):
        raise ValueError("生成结果低于玩家能力带下限，已拒绝返回")
    steps_relaxed = []
    if int(actual.get("steps") or 0) < int(requested.get("steps") or 0):
        steps_relaxed.append({
            "field": "steps",
            "from": int(requested["steps"]),
            "to": int(actual["steps"]),
        })
    min_relaxed = []
    if (suggestion_fallback and not locked and suggestion is not None
            and float(suggestion) > actual["min_level"] + 0.005):
        min_relaxed.append({
            "field": "min_level",
            "from": float(suggestion),
            "to": float(actual["min_level"]),
            "mode": "suggestion",
            "reason": "ability_band",
        })
    data["requested"] = dict(requested)
    data["actual"] = actual
    data["relaxed"] = min_relaxed + steps_relaxed
    data["reason"] = _chain_reason_v2(data, requested, actual, data["relaxed"],
                                       fallback=bool(fallback), today=today)
    suggested = _chain_suggested(requested, actual)
    if suggestion_fallback and band.get("comfort_low") is not None and not locked:
        suggested["min_level"] = float(band["comfort_low"])
    data["suggested"] = suggested
    manual = None
    if locked and band.get("comfort_low") is not None and int(actual.get("steps") or 0) < int(requested.get("steps") or 0):
        manual = round(float(band["comfort_low"]), 2)
    data["manual_lower_floor"] = manual
    data["floor_honored"] = True
    data["suggestion_honored"] = bool(
        suggestion is None or actual["min_level"] + 0.005 >= float(suggestion)
    )
    data["min_level_mode"] = data.get("min_level_mode") or "ability"
    data["min_level_locked"] = locked
    data["min_level_suggestion"] = suggestion
    data["min_level_effective_floor"] = (
        round(float(effective_floor), 2) if effective_floor is not None else None
    )
    data["recommended"] = dict(CHAIN_RECOMMENDED)
    data["fallback"] = fallback or None
    data["model"] = "v2"
    data["today_stamina"] = today
    data["stamina_profile"] = profile
    return data


def _chain_min_level_locked(qs):
    raw = str(_qs(qs, "lock_min_level", "") or "").lower()
    return raw in ("1", "true", "yes", "on")


def _chain_actual(result, requested):
    """Describe what the returned chains actually contain."""
    chains = result.get("chains") or []
    lengths = []
    starts = []
    min_gaps = []
    max_gaps = []
    for chain in chains:
        path = chain.get("path") or []
        lengths.append(int(chain.get("steps") or len(path)))
        levels = [float(step["level_num"]) for step in path
                  if step.get("level_num") is not None]
        if levels:
            starts.append(min(levels))
        if chain.get("min_gap") is not None:
            min_gaps.append(float(chain["min_gap"]))
        if chain.get("max_gap") is not None:
            max_gaps.append(float(chain["max_gap"]))
    actual = {
        "steps": min(lengths) if lengths else 0,
        "max_steps": max(lengths) if lengths else 0,
        "chain_steps": lengths,
        "min_level": round(min(starts), 2) if starts else round(requested["min_level"], 2),
        "min_gap": round(min(min_gaps), 2) if min_gaps else round(requested["min_gap"], 2),
        "max_gap": round(max(max_gaps), 2) if max_gaps else round(requested["max_gap"], 2),
    }
    return actual


def _chain_relaxed(requested, actual):
    out = []
    if actual["steps"] < requested["steps"]:
        out.append({"field": "steps", "from": requested["steps"], "to": actual["steps"]})
    if actual["min_gap"] + 0.005 < requested["min_gap"]:
        out.append({"field": "min_gap", "from": round(requested["min_gap"], 2),
                    "to": round(actual["min_gap"], 2)})
    if actual["max_gap"] > requested["max_gap"] + 0.005:
        out.append({"field": "max_gap", "from": round(requested["max_gap"], 2),
                    "to": round(actual["max_gap"], 2)})
    return out


def _chain_reason(requested, actual, relaxed, fallback=False):
    """A readable summary of why the result differs from the request."""
    fields = {item["field"]: item for item in relaxed}
    parts = []
    if "steps" in fields:
        parts.append("条件太严，只能排到 %d 首（含目标）" % actual["steps"])
        if requested["min_level"] > 0:
            parts.append("起点 %.1f 保持不变" % requested["min_level"])
    if "min_gap" in fields or "max_gap" in fields:
        parts.append("已允许同档/放宽相邻步长至 %.2f–%.2f" % (
            float(actual["min_gap"]), float(actual["max_gap"])))
    if fallback:
        parts.append("多链条件无法满足，已退回整谱单链")
    if not parts:
        parts.append("已按当前条件排满 %d 首（含目标）" % actual["steps"])
    return "；".join(parts) + "。"


def _chain_suggested(requested, actual=None):
    # Automatic suggestions preserve the effective floor.  A lower floor is a
    # manual option exposed separately, not an automatic relaxation.
    steps = int(requested["steps"])
    if actual and actual.get("steps") and actual["steps"] < steps:
        steps = int(actual["steps"])
    return {
        "steps": steps,
        "min_level": float(requested["min_level"]),
        "min_gap": round(float(requested["min_gap"]), 2),
        "max_gap": round(float(requested["max_gap"]), 2),
    }


def _chain_manual_lower(requested, actual=None):
    floor = float(requested["min_level"])
    if floor <= 1.0:
        return None
    if actual and actual.get("steps") and actual["steps"] >= int(requested["steps"]):
        return None
    return round(max(1.0, floor - 0.5), 2)


def _chain_decorate(result, requested, fallback=None):
    data = dict(result)
    actual = _chain_actual(data, requested)
    if actual["min_level"] + 0.005 < requested["min_level"]:
        raise ValueError("生成结果低于请求的起点定数，已拒绝返回")
    relaxed = _chain_relaxed(requested, actual)
    data["requested"] = dict(requested)
    data["actual"] = actual
    data["relaxed"] = relaxed
    data["reason"] = _chain_reason(requested, actual, relaxed, fallback=bool(fallback))
    data["suggested"] = _chain_suggested(requested, actual)
    data["manual_lower_floor"] = _chain_manual_lower(requested, actual)
    data["floor_honored"] = True
    data["recommended"] = dict(CHAIN_RECOMMENDED)
    data["fallback"] = fallback or None
    return data


def _chain_target_brief(target):
    return {
        "chart_id": target.get("chart_id"),
        "title": target.get("title"),
        "difficulty_name": target.get("difficulty_name"),
        "level": target.get("level"),
        "level_num": target.get("level_num"),
        "duration": target.get("duration"),
        "regions": regions.chart_regions(target.get("chart_id")),
    }


def _try_multichain(rows, target, index, settings):
    from maimai_lens import multichain
    try:
        return multichain.build_multichain(
            rows, target, index,
            steps=settings["steps"], min_level=settings["min_level"],
            min_gap=settings["min_gap"], max_gap=settings["max_gap"],
        ), None
    except (ValueError, multichain.SegmentsUnavailable) as exc:
        return None, exc


def _fallback_single_chain(rows, target, settings):
    """Last-resort whole-chart ladder, used only when config chains fail."""
    from maimai_lens import chain as chain_mod
    try:
        path, tier, average = chain_mod.find_path(
            target, rows, settings["steps"],
            min_level=settings["min_level"],
            min_gap=settings["min_gap"], max_gap=settings["max_gap"],
        )
    except SystemExit:
        return None

    by_chart = {str(row.get("chart_id")): pos for pos, row in enumerate(rows)}
    target_id = str(target.get("chart_id"))
    target_pos = by_chart.get(target_id)
    steps_out = []
    for row in path:
        chart_id = str(row.get("chart_id"))
        is_target = chart_id == target_id
        step = {
            "index": by_chart.get(chart_id),
            "chart_id": row.get("chart_id"),
            "song_id": row.get("song_id"),
            "title": row.get("title"),
            "difficulty_name": row.get("difficulty_name"),
            "level": row.get("level"),
            "level_num": float(row.get("level_num") or 0.0),
            "coarse_class": row.get("coarse_class"),
            "is_target": is_target,
            "similarity": 1.0 if is_target else round(float(row.get("_sim") or 0.0), 4),
            "_sim": 1.0 if is_target else float(row.get("_sim") or 0.0),
        }
        steps_out.append(step)

    levels = [step["level_num"] for step in steps_out]
    gaps = [levels[i] - levels[i - 1] for i in range(1, len(levels))]
    actual_min_gap = min(gaps) if gaps else settings["min_gap"]
    actual_max_gap = max(gaps) if gaps else settings["max_gap"]
    chain = {
        "label": "整谱单链",
        "tags": [],
        "segments": [],
        "representative": {},
        "steps": len(steps_out),
        "requested_steps": settings["steps"],
        "min_gap": round(actual_min_gap, 2),
        "max_gap": round(actual_max_gap, 2),
        "average_similarity": round(float(average), 4),
        "path": steps_out,
        "tier": tier,
    }
    return {
        "ok": True,
        "target": {
            "chart_id": target.get("chart_id"),
            "title": target.get("title"),
            "difficulty_name": target.get("difficulty_name"),
            "level": target.get("level"),
            "level_num": float(target.get("level_num") or 0.0),
            "duration": float(target.get("duration") or 0.0),
            "index": target_pos,
        },
        "segment_count": 0,
        "chain_count": 1,
        "chains": [chain],
        "skipped": [],
        "settings": dict(settings),
        "tier_label": tier,
    }


def _relax_and_build(rows, target, index, base):
    """Relax gaps/same-level first, then reduce steps; never lower min_level."""
    floor = float(base["min_level"])
    relaxed = dict(base)
    relaxed["min_gap"] = 0.0
    relaxed["max_gap"] = max(float(base["max_gap"]), 1.60)

    result, _ = _try_multichain(rows, target, index, relaxed)
    if result:
        actual = _chain_actual(result, base)
        if actual["steps"] >= int(base["steps"]) or actual["min_level"] + 0.005 >= floor:
            if actual["steps"] >= int(base["steps"]):
                return result, relaxed, None
            best_result = result
        else:
            best_result = None
    else:
        best_result = None

    if best_result is not None:
        best = best_result
        for steps in range(int(base["steps"]) - 1, 1, -1):
            candidate = dict(relaxed)
            candidate["steps"] = steps
            attempt, _ = _try_multichain(rows, target, index, candidate)
            if attempt:
                actual = _chain_actual(attempt, base)
                if actual["steps"] > _chain_actual(best, base)["steps"]:
                    best = attempt
                if actual["steps"] >= steps:
                    return attempt, candidate, None
        return best, relaxed, None

    # No config chain: reduce the requested count while preserving the floor,
    # still allowing same-level candidates.
    for steps in range(int(base["steps"]) - 1, 1, -1):
        candidate = dict(relaxed)
        candidate["steps"] = steps
        attempt, _ = _try_multichain(rows, target, index, candidate)
        if attempt:
            return attempt, candidate, None

    fallback = _fallback_single_chain(rows, target, relaxed)
    if fallback:
        return fallback, relaxed, "whole_path"
    return None, None, None

def _probe_chains(rows, target, index, base):
    result, _ = _try_multichain(rows, target, index, base)
    fallback = None
    if not result:
        # Preview the floor-preserving automatic relaxation that generation
        # would use; probe never lowers min_level.
        result, _, fallback = _relax_and_build(rows, target, index, base)
    if result:
        actual = _chain_actual(result, base)
        relaxed = _chain_relaxed(base, actual)
        feasible = True
        reason = _chain_reason(base, actual, relaxed, fallback=bool(fallback))
        return {
            "ok": True,
            "probe": True,
            "target": _chain_target_brief(target),
            "requested": dict(base),
            "actual": actual,
            "relaxed": relaxed,
            "reason": reason,
            "feasibility": {"feasible": True, "steps": actual["steps"], "reason": reason},
            "fallback": fallback or None,
            "suggested": _chain_suggested(base, actual),
            "manual_lower_floor": _chain_manual_lower(base, actual),
            "recommended": dict(CHAIN_RECOMMENDED),
        }
    if base["min_level"] > 0:
        reason = "当前条件排不出链；生成时会先尝试同档/放宽相邻步长、减少首数，不会自动降低起点。"
    else:
        reason = "当前条件排不出链；生成时会自动放宽相邻步长、减少首数或退回整谱单链。"
    return {
        "ok": True,
        "probe": True,
        "target": _chain_target_brief(target),
        "requested": dict(base),
        "actual": None,
        "relaxed": [],
        "reason": reason,
        "feasibility": {"feasible": False, "steps": 0, "reason": reason},
        "suggested": _chain_suggested(base),
        "manual_lower_floor": _chain_manual_lower(base),
        "recommended": dict(CHAIN_RECOMMENDED),
    }


def _try_v2_multichain(rows, target, index, profile, settings, today,
                       min_level_explicit=False, lock_min_level=False):
    from maimai_lens import chain_v2
    try:
        return chain_v2.build_multichain_v2(
            rows, target, index, profile, steps=settings["steps"],
            min_level=settings["min_level"], today=today, stats=_chart_stats(),
            min_level_explicit=min_level_explicit,
            lock_min_level=lock_min_level,
        ), None
    except Exception as exc:
        return None, exc


def _try_v2_single(rows, target, profile, settings, today,
                   min_level_explicit=False, lock_min_level=False):
    from maimai_lens import chain_v2
    try:
        return chain_v2.build_single_v2(
            rows, target, profile, steps=settings["steps"],
            min_level=settings["min_level"], today=today, stats=_chart_stats(),
            min_level_explicit=min_level_explicit,
            lock_min_level=lock_min_level,
        ), None
    except Exception as exc:
        return None, exc


def _v2_build(rows, target, settings, profile, today, probe=False,
              min_level_explicit=False, lock_min_level=False):
    """Build V2 multi or whole-chart fallback; returns decorated metadata."""
    from maimai_lens import chain_v2
    index = None
    try:
        index = _segment_index()
    except Exception:
        index = None
    result = None
    fallback = None
    error = None
    if index is not None:
        result, error = _try_v2_multichain(rows, target, index, profile, settings, today,
                                          min_level_explicit=min_level_explicit,
                                          lock_min_level=lock_min_level)
    if result is None:
        result, error = _try_v2_single(rows, target, profile, settings, today,
                                      min_level_explicit=min_level_explicit,
                                      lock_min_level=lock_min_level)
        if result is not None:
            fallback = "whole_path"
    if result is None:
        raise ValueError("新模型没有排出链；" + (str(error) if error else "当前条件不可行"))
    try:
        public = chain_v2.public_profile(profile)
    except Exception:
        public = profile
    out = _chain_decorate_v2(result, settings, public, today, fallback=fallback)
    if probe:
        out["probe"] = True
        out["feasibility"] = {
            "feasible": True,
            "steps": int((out.get("actual") or {}).get("steps") or 0),
            "reason": out.get("reason") or "",
        }
        out["target"] = _chain_target_brief(target)
    return out


def _attach_chain_regions(data):
    target = data.get("target")
    if isinstance(target, dict):
        target = dict(target)
        target["regions"] = regions.chart_regions(target.get("chart_id"))
        data["target"] = target
    for chain in data.get("chains") or []:
        for step in chain.get("path") or []:
            if isinstance(step, dict):
                step["regions"] = regions.chart_regions(step.get("chart_id"))
    return data


def _api_chains(qs, uid=None):
    target, rows, mode = _api_scope(qs)
    settings = _chain_parse_settings(qs)
    model = _chain_model(qs)
    stamina = _chain_stamina(qs)
    explicit_floor = _chain_min_level_explicit(qs)
    locked = _chain_min_level_locked(qs)
    floor_source = "explicit" if explicit_floor else "auto"
    default_floor_applied = False
    if not explicit_floor and uid:
        default_floor = _chain_default_min_level(uid, target)
        if default_floor is not None:
            settings["min_level"] = default_floor
            floor_source = "player_b50"
            default_floor_applied = True
    if float(settings["min_level"]) > float(target.get("level_num") or 0.0) + 0.001:
        raise ValueError("起点定数不能高于目标定数")
    probe = str(_qs(qs, "probe", "") or "").lower() in ("1", "true", "yes")
    if model == "legacy":
        index = _segment_index()
        if probe:
            out = _probe_chains(rows, target, index, settings)
        else:
            result, _ = _try_multichain(rows, target, index, settings)
            if result:
                out = _chain_decorate(result, settings)
            else:
                relaxed_result, _, fallback = _relax_and_build(rows, target, index, settings)
                if relaxed_result is None:
                    region_hint = ""
                    if mode != "all":
                        region_hint = "当前仅使用%s可用谱面；" % regions.REGION_MODE_LABELS.get(mode, mode)
                    raise ValueError("多链和整谱单链都没排出来；" + region_hint +
                                     "可以切到日服/全部、降低起点、放宽相邻步长，或换一个目标。")
                out = _chain_decorate(relaxed_result, settings, fallback=fallback)
        out["model"] = "legacy"
    else:
        profile = _chain_profile(uid, rows, stamina)
        try:
            out = _v2_build(rows, target, settings, profile, stamina, probe=probe,
                            min_level_explicit=explicit_floor, lock_min_level=locked)
        except Exception as exc:
            if not probe:
                raise ValueError("新模型没有排出链：" + str(exc))
            from maimai_lens import chain_v2 as _chain_v2_probe
            out = {
                "ok": True,
                "probe": True,
                "model": "v2",
                "target": _chain_target_brief(target),
                "requested": dict(settings),
                "actual": None,
                "relaxed": [],
                "reason": "当前条件排不出链；不会自动降低起点。",
                "feasibility": {"feasible": False, "steps": 0, "reason": "当前条件排不出链；不会自动降低起点。"},
                "suggested": _chain_suggested(settings),
                "manual_lower_floor": _chain_manual_lower(settings),
                "recommended": dict(CHAIN_RECOMMENDED),
                "today_stamina": stamina,
                "stamina_profile": _chain_v2_probe.public_profile(profile),
            }
    if model == "v2":
        if locked:
            floor_source = "locked"
        elif explicit_floor:
            floor_source = "suggested"
        elif default_floor_applied:
            floor_source = "player_b50"
        else:
            floor_source = "ability_band"
    out["floor_source"] = floor_source
    out["min_level_explicit"] = bool(explicit_floor)
    out["min_level_locked"] = bool(locked)
    if model == "legacy":
        out["min_level_mode"] = "legacy"
    else:
        out["min_level_mode"] = out.get("min_level_mode") or ("locked" if locked else
                                                               ("suggested" if explicit_floor else "ability"))
    out = _attach_chain_regions(out)
    out["region"] = mode
    if mode != "all":
        actual_steps = (out.get("actual") or {}).get("steps")
        if out.get("fallback") or (actual_steps is not None and actual_steps < settings["steps"]):
            out["region_limited"] = True
            if "当前仅使用" not in (out.get("reason") or ""):
                label = regions.REGION_MODE_LABELS.get(mode, mode)
                out["reason"] = "当前仅使用%s谱面（若%s可选谱面不足，可切到日服/全部再试）；%s" % (
                    label, label, out.get("reason") or "",
                )
    return out

def _api_breakdown(qs):
    from maimai_lens import segment
    target, _ = _api_target_lookup(qs)
    mode = _api_region(qs)
    n = int(_qs(qs, "segments", 8))
    segs = segment.segment_target(target, n)
    out = []
    for i, (t0, t1, f) in enumerate(segs, 1):
        tags = sorted(f["fine_tags"].items(), key=lambda kv: -kv[1])[:6]
        out.append({"index": i, "t0": round(t0, 1), "t1": round(t1, 1),
                    "nps": round(f["notes_per_sec"], 2), "peak": f.get("peak_density_2s"),
                    "tags": [{"tag": k, "strength": round(v, 3)} for k, v in tags]})
    return {"ok": True, "target": _chart_brief(target), "segments": out, "region": mode}


def _api_focus(qs, uid=None):
    from maimai_lens import greedy
    target, rows, mode = _api_scope(qs)
    try:
        target_level = float(target.get("level_num") or 0.0)
    except (TypeError, ValueError):
        target_level = 0.0
    floor_raw = _qs(qs, "floor")
    if floor_raw is None or not str(floor_raw).strip():
        # The original 13.0 floor only made sense for 14+ charts.  Keep it
        # for high targets, but move it down with the target for Basic /
        # Advanced / lower Expert targets so focus chains can actually find
        # practice songs.
        floor = max(1.0, min(13.0, target_level - 1.0))
    else:
        try:
            floor = float(floor_raw)
        except (TypeError, ValueError):
            raise ValueError("起点定数必须是数字")
    focus = [t.strip() for t in (_qs(qs, "focus_tags") or "").split(",") if t.strip()]
    step_rows = greedy.greedy_chain(
        target, rows,
        floor=floor,
        max_drop=float(_qs(qs, "max_drop", 0.8)),
        max_steps=int(_qs(qs, "max_steps", 12)),
        focus=focus or None,
        min_focus=float(_qs(qs, "min_focus", 0.3)),
        focus_beta=float(_qs(qs, "beta", 0.3)),
    )
    pm = _pc_map(uid)
    steps = []
    for r in step_rows:
        p = pm.get((str(r["song_id"]), r["difficulty"]))
        steps.append(dict(_chart_brief(r), sim=round(r.get("_sim", 0), 3),
                          weak=round(r.get("_weak", 0), 3),
                          ach=round(p["achievement"], 4) if p else None,
                          pc=p["play_count"] if p else None))
    out = {"ok": True, "target": _chart_brief(target), "steps": steps, "region": mode}
    if mode != "all" and len(steps) < 2:
        out["region_limited"] = True
        out["reason"] = "%s可用谱面不足，只排到目标自己；可以切到日服/全部或降低起点。" % (
            regions.REGION_MODE_LABELS.get(mode, mode)
        )
    return out


def _api_recommend(uid=None):
    if not uid:
        return {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。", "code": "not_bound"}
    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。", "code": "missing_data"}
    try:
        out = recommend.recommend(raw_player, _rows(), _chart_stats() or {})
    except recommend.RecommendError as exc:
        return {"ok": False, "error": exc.message, "code": exc.code}
    except Exception:
        return {"ok": False, "error": "随机推分暂时读取失败，请稍后重试", "code": "recommend_failed"}
    item = out.get("recommendation")
    if isinstance(item, dict):
        item["index"] = _chart_index_map().get(str(item.get("chart_id") or ""))
    rec = out.get("recommendation") or {}
    if rec:
        out["chart_index"] = rec.get("index")
    return out


def _api_ability(qs, uid=None):
    from maimai_lens import ability
    rows = _rows()
    if not uid:
        return {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"}
    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"}
    out = ability.ability_report(raw_player, rows, _chart_stats() or {}, limit=60)
    mode = _api_region(qs)
    scoped_rows = regions.filter_rows(rows, mode)
    try:
        floor = float(_qs(qs, "floor")) if _qs(qs, "floor") else None
    except ValueError:
        floor = None
    if mode != "all":
        allowed = {str(row.get("chart_id")) for row in scoped_rows}
        out["recommendations"] = [
            rec for rec in out["recommendations"]
            if str(rec.get("chart_id")) in allowed
        ]
    out["chains"] = ability.purple_chains(
        raw_player, scoped_rows, out["recommendations"], floor=floor,
        evaluation=out["b50"],
    )
    out["region"] = mode
    out["user"] = player.build_profile(raw_player, rows)["user"]
    out["meta"] = _data_meta(uid, raw_player)
    out["national_top_percent"] = _national_top_percent(uid)
    return out


def _api_scores(uid):
    from maimai_lens import scores

    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"}
    rows = _rows()
    entries = scores.build_scores(raw_player, rows)
    totals = scores.totals(entries)
    user = (((raw_player.get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {})
    return {
        "ok": True,
        "user_id": str(uid),
        "user_name": user.get("userName"),
        "rating": user.get("playerRating"),
        "highest_rating": user.get("highestRating"),
        "course_rank": user.get("courseRank"),
        "score_count": totals["score_count"],
        "total_pc": totals["total_pc"],
        "utage_count": totals["utage_count"],
        "rated_count": totals["rated_count"],
        "scores": entries,
        "generated_at": _iso_now(),
        "meta": _data_meta(uid, raw_player),
    }


def _api_review(uid):
    from maimai_lens import review

    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"}
    out = review.build_review(raw_player, _rows(), uid=uid, data_dir=DATA_DIR)
    out["generated_at"] = _iso_now()
    out["meta"] = _data_meta(uid, raw_player)
    return out


def _api_analysis(qs, uid=None):
    from maimai_lens import ability, b50, chain_v2, practice_guide
    rows = _rows()
    if not uid:
        return {"ok": False, "error": "未绑定：先到 B50 页扫码绑定，再回来。"}
    raw_player = player.load_raw(uid, DATA_DIR)
    if not raw_player:
        return {"ok": False, "error": "找不到玩家数据，重新扫一次码试试。"}
    recs = player.load_analysis_records(uid, rows, DATA_DIR)
    stats = _chart_stats()
    level_min = float(_qs(qs, "level_min", 14.0))
    tag_scope = _qs(qs, "tag_scope", "filtered")
    if tag_scope not in ("filtered", "all"):
        tag_scope = "filtered"

    # The four-quadrant view has always used the level floor.  The tag lists
    # now default to the same scope so the denominator can be reconciled; the
    # page can switch them to all analysis records explicitly.
    scoped_recs = recs if tag_scope == "all" else [
        r for r in recs if r["chart"]["level_num"] >= level_min
    ]
    table = ability.tag_residual_table(scoped_recs, stats)
    tag_rows = table["rows"]
    weak = [row for row in tag_rows if row["res"] < 0]
    strong = [row for row in reversed(tag_rows) if row["res"] > 0]

    q = b50.quadrants(recs, rows, stats, level_min=level_min)
    buckets = {"真卡点": [], "没练": [], "强项": [], "已掌握": []}
    for r in q:
        low = r["rel_ach"] < 0
        hi = r["rel_pc"] > 0
        key = "真卡点" if low and hi else "没练" if low else "已掌握" if hi else "强项"
        buckets[key].append(r)
    buckets["真卡点"].sort(key=lambda r: r["rel_ach"])
    buckets["没练"].sort(key=lambda r: (r["rel_ach"], -float(r.get("level") or 0.0)))
    quadrants = {k: len(v) for k, v in buckets.items()}
    user_data = ((raw_player.get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {}

    by_id = {str(row.get("chart_id")): row for row in rows}
    cn_rows = [row for row in rows if "cn" in (row.get("regions") or [])]
    profile = chain_v2.build_player_profile(uid, raw_player, rows, stats)
    practice_cache = {}

    def target_guide(record, kind):
        chart = by_id.get(str(record.get("chart_id") or ""))
        chart_id = str(record.get("chart_id") or "")
        if chart is None:
            guide = {"practice": [], "practice_note": "找不到目标谱面"}
        else:
            if chart_id not in practice_cache:
                practice_cache[chart_id] = practice_guide.lower_practice(
                    chart, profile, cn_rows, by_id, stats, kind=kind
                )
            guide = practice_cache[chart_id]
        row = {
            "title": record["title"], "difficulty": record["difficulty"], "level": record["level"],
            "ach": round(record["ach"], 4), "rel_ach": round(record["rel_ach"], 2),
            "pc": record["pc"], "nbr_pc": round(record["nbr_pc"], 1),
            "chart_id": record.get("chart_id"), "song_id": record.get("song_id"),
            "top_tags": list((chart or {}).get("top_fine_tags") or [])[:5],
            "practice": guide.get("practice") or [],
            "practice_note": guide.get("practice_note") or "",
        }
        return row

    def tag_payload(row):
        return {
            "tag": row["tag"],
            "res": round(row["res"], 3),
            "avg": None if row["avg"] is None else round(row["avg"], 2),
            "weight": round(row["weight"], 1),
            "count": row["count"],
        }

    return {
        "ok": True,
        "user": {"name": str(user_data.get("userName") or "")},
        "count": len(recs),
        "count_total": len(recs),
        "count_filtered": sum(1 for r in recs if r["chart"]["level_num"] >= level_min),
        "quadrants": quadrants,
        "quadrants_total": sum(quadrants.values()),
        "tag_scope": tag_scope,
        "tag_scope_count": len(scoped_recs),
        "tag_scope_default": "filtered",
        "tag_eligible": len(tag_rows),
        "tag_low_sample": table["low_sample"],
        "tag_min_samples": table["min_samples"],
        "weak": [tag_payload(row) for row in weak],
        "strong": [tag_payload(row) for row in strong],
        "weak_total": len(weak),
        "strong_total": len(strong),
        "stuck": [target_guide(r, "true") for r in buckets["真卡点"][:25]],
        "no_practice": [target_guide(r, "no_practice") for r in buckets["没练"][:25]],
        "weak_configs": practice_guide.build_weak_configs(
            weak, q, by_id, cn_rows, profile, stats, practice_cache, limit=3
        ),
        "level_min": level_min,
    }


class LensHTTPServer(ThreadingHTTPServer):
    # The stdlib default listen backlog is 5. A burst of page loads from a
    # handful of friends can overflow it and show up as "connection reset by
    # peer" on the client. macOS allows up to 128.
    request_queue_size = 128
    allow_reuse_address = True


def _auto_refresh_loop():
    if AUTO_REFRESH_MINUTES <= 0:
        return
    try:
        from maimai_lens import arcade_sync
    except Exception:
        return
    if not arcade_sync.available():
        return
    time.sleep(10)
    while True:
        try:
            if _bind_lock.acquire(blocking=False):
                try:
                    results = arcade_sync.refresh_all(
                        DATA_DIR, _rows(),
                        min_interval_seconds=AUTO_REFRESH_MINUTES * 60,
                    )
                finally:
                    _bind_lock.release()
                for item in results:
                    if item.get("ok"):
                        sys.stderr.write("[auto-refresh] uid %s rating %s\n" %
                                         (item.get("uid"), item.get("rating")))
                    else:
                        sys.stderr.write("[auto-refresh] uid %s failed: %s\n" %
                                         (item.get("uid"), item.get("error")))
                sys.stderr.flush()
        except Exception as exc:
            sys.stderr.write("[auto-refresh] %s: %s\n" % (type(exc).__name__, exc))
            sys.stderr.flush()
        time.sleep(AUTO_REFRESH_MINUTES * 60)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    host = os.environ.get("MAIMAI_LENS_HOST", "127.0.0.1")
    try:
        qq_bridge_port = int(os.environ.get("MAIMAI_LENS_QQ_BRIDGE_PORT", "8766"))
    except ValueError:
        qq_bridge_port = 8766
    print("serving %s on http://%s:%d" % (HERE, host, port), flush=True)
    print("bind concurrency: %d" % BIND_CONCURRENCY, flush=True)
    if INVITE_CODE and len(INVITE_CODE) < 16:
        print("warning: MAIMAI_LENS_INVITE is short (%d chars); use a longer "
              "invite code before sharing publicly" % len(INVITE_CODE), flush=True)
    _log_startup_pending_logouts()
    _configure_sdgb_logout_logging()
    if qq_bridge_port > 0:
        try:
            from maimai_lens import qq_bridge_http
            bridge_server = qq_bridge_http.start_local_bridge(DATA_DIR, port=qq_bridge_port)
            print("qq bridge on http://127.0.0.1:%d (token-protected, loopback only)" %
                  bridge_server.server_address[1], flush=True)
        except Exception as exc:
            sys.stderr.write("[qq-bridge] start failed: %s: %s\n" % (type(exc).__name__, exc))
            sys.stderr.flush()
    if AUTO_REFRESH_MINUTES > 0:
        threading.Thread(target=_auto_refresh_loop, name="arcade-auto-refresh", daemon=True).start()
    arcade_queue.start_sweeper(DATA_DIR, interval=30)
    LensHTTPServer((host, port), Handler).serve_forever()
