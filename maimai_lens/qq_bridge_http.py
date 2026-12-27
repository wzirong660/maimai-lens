# -*- coding: utf-8 -*-
"""Loopback-only HTTP bridge for the QQ bot.

The listener binds 127.0.0.1 and requires the secret token from
``data/qq_bridge/token``. It is a separate server from the public website
(port 8765); the public site has no /api/qq/bind or /api/qq/command route.
Request logs contain only the HTTP method and path, never query strings or
bodies, so openids are not written to server logs. ``POST /api/qq/command``
returns the image-first structured payload produced by qq_commands.
"""
from __future__ import annotations

import hmac
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import arcade_queue, player, qq_bridge
from .qq_bridge import QQBridgeError

MAX_BODY = 16384


class QQBridgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class QQBridgeHandler(BaseHTTPRequestHandler):
    server_version = "MaimaiLensQQBridge/1.0"

    def log_message(self, fmt, *args):
        # Deliberately do not include the query string: the bridge accepts
        # ?openid= on GET and that value must never reach logs.
        path = (self.path or "").split("?", 1)[0]
        sys.stderr.write("[qq-bridge] %s %s\n" % (self.command or "?", path))

    def _authorized(self) -> bool:
        supplied = self.headers.get("X-QQ-Bridge-Token") or ""
        if not supplied:
            auth = self.headers.get("Authorization") or ""
            if auth.lower().startswith("bearer "):
                supplied = auth[7:].strip()
        return bool(supplied) and hmac.compare_digest(str(supplied), str(self.server.token))

    def _json(self, code: int, payload: dict, headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(str(name), str(value))
        self.end_headers()
        self.wfile.write(body)

    def _unauthorized(self):
        return self._json(401, {"ok": False, "error": "内部桥接需要本地 token"})

    def _error(self, exc):
        if isinstance(exc, QQBridgeError):
            code = 400
            headers = {}
            if exc.code in ("too_many_attempts", "code_rate_limited"):
                code = 429
                if exc.retry_after:
                    headers["Retry-After"] = str(int(exc.retry_after))
            elif exc.code in ("not_bound", "missing_data"):
                code = 404
            return self._json(code, {"ok": False, "error": exc.message, "code": exc.code}, headers=headers)
        self._json(500, {"ok": False, "error": "QQ 桥接服务暂不可用，请稍后重试"})

    def _queue_error(self, exc):
        if isinstance(exc, arcade_queue.QueueError):
            code = 400
            if exc.code == "not_bound":
                code = 404
            elif exc.code == "rate_limited":
                code = 429
            elif exc.code in ("already_queued", "multiple_queues", "queue_full"):
                code = 409
            headers = {"Retry-After": str(int(exc.retry_after))} if exc.retry_after else None
            payload = {"ok": False, "error": exc.message, "code": exc.code}
            if exc.retry_after:
                payload["retry_after"] = int(exc.retry_after)
            if exc.extra:
                payload["extra"] = exc.extra
            return self._json(code, payload, headers=headers)
        return self._error(exc)

    def _queue_actor(self, data):
        openid = str(data.get("openid") or data.get("qqOpenid") or "").strip()
        uid = self.server.bridge.uid_for_openid(openid)
        if not uid:
            raise QQBridgeError("not_bound", "该 QQ 尚未绑定网站账号，请先到 B50 页生成绑定码并在群里绑定。")
        status = self.server.bridge.status_by_openid(openid)
        name = str(data.get("nickname") or data.get("qqNickname") or status.get("nickname") or "").strip()
        if not name:
            raw = player.load_raw(uid, self.server.data_dir) or {}
            user = (((raw.get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {})
            name = str(user.get("userName") or "玩家")
        return uid, name[:40], openid

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise QQBridgeError("bad_request", "请求内容过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise QQBridgeError("bad_request", "请求格式无法识别")
        return data if isinstance(data, dict) else {}

    def _query(self) -> dict:
        parsed = urllib.parse.urlparse(self.path)
        return {key: values[0] for key, values in urllib.parse.parse_qs(parsed.query).items() if values}

    def _rows(self):
        server = self.server
        if server.rows_cache is None:
            with server.rows_lock:
                if server.rows_cache is None:
                    server.rows_cache = qq_bridge.b50.load_features(server.data_dir / "features.jsonl")
        return server.rows_cache

    def do_GET(self):
        if not self._authorized():
            return self._unauthorized()
        path = (self.path or "").split("?", 1)[0]
        data = self._query()
        try:
            if path == "/api/qq/b50":
                summary = self.server.bridge.b50_for_openid(data.get("openid") or "", rows=self._rows())
                return self._json(200, {
                    "ok": True,
                    "summary": summary,
                    "text": qq_bridge.format_b50_text(summary),
                })
            if path == "/api/qq/status-by-openid":
                snapshot = self.server.bridge.status_by_openid(data.get("openid") or "")
                return self._json(200, {"ok": True, "status": snapshot})
            if path == "/api/qq/health":
                return self._json(200, {"ok": True, "local_only": True})
            if path == "/api/queue/status":
                openid = str(data.get("openid") or "").strip()
                uid = self.server.bridge.uid_for_openid(openid)
                if not uid:
                    raise QQBridgeError("not_bound", "该 QQ 尚未绑定网站账号，请先到 B50 页生成绑定码并在群里绑定。")
                arcade_id = data.get("arcade_id") or ""
                if not str(arcade_id).strip():
                    raise QQBridgeError("bad_request", "缺少 arcade_id")
                return self._json(200, arcade_queue.store_status(self.server.data_dir, arcade_id, player_uid=uid))
            if path == "/api/queue/notifications":
                try:
                    limit = int(data.get("limit") or 100)
                except (TypeError, ValueError):
                    limit = 100
                return self._json(200, arcade_queue.notifications_pending(self.server.data_dir, limit=limit))
            return self._json(404, {"ok": False, "error": "not found"})
        except Exception as exc:
            if isinstance(exc, arcade_queue.QueueError):
                return self._queue_error(exc)
            return self._error(exc)

    def do_POST(self):
        if not self._authorized():
            return self._unauthorized()
        path = (self.path or "").split("?", 1)[0]
        try:
            data = self._read_json()
            if path == "/api/qq/bind":
                result = self.server.bridge.bind(
                    data.get("code") or "",
                    data.get("qqOpenid") or data.get("openid") or "",
                    nickname=data.get("qqNickname") or data.get("nickname") or "",
                    group_openid=data.get("groupOpenid") or "",
                )
                return self._json(200, result)
            if path == "/api/qq/command":
                from . import qq_commands
                result = qq_commands.dispatch_rich(
                    self.server.bridge,
                    data.get("openid") or data.get("qqOpenid") or "",
                    data.get("text") or "",
                    nickname=data.get("nickname") or data.get("qqNickname") or "",
                    group_openid=data.get("groupOpenid") or "",
                )
                return self._json(200, result)
            if path == "/api/qq/unbind-by-openid":
                result = self.server.bridge.unbind_by_openid(data.get("openid") or data.get("qqOpenid") or "")
                return self._json(200, result)
            if path == "/api/queue/join":
                uid, name, openid = self._queue_actor(data)
                try:
                    out = arcade_queue.join(
                        self.server.data_dir, data.get("arcade_id"),
                        scope=data.get("scope") or "store",
                        machine_no=data.get("machine_no"),
                        preference=data.get("preference") or "any",
                        player_uid=uid, display_name=name, channel="qq", openid=openid,
                        group_openid=data.get("groupOpenid") or data.get("group_openid") or "",
                    )
                    return self._json(200, {"ok": True, **out})
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            if path in ("/api/queue/leave", "/api/queue/complete"):
                uid, name, openid = self._queue_actor(data)
                arcade_id = data.get("arcade_id")
                try:
                    if path.endswith("/leave"):
                        out = arcade_queue.leave(self.server.data_dir, uid, arcade_id=arcade_id)
                    else:
                        out = arcade_queue.complete(self.server.data_dir, uid, arcade_id=arcade_id)
                    return self._json(200, {"ok": True, **out})
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            if path == "/api/queue/status":
                uid, name, openid = self._queue_actor(data)
                arcade_id = data.get("arcade_id") or ""
                if not str(arcade_id).strip():
                    raise QQBridgeError("bad_request", "缺少 arcade_id")
                try:
                    return self._json(200, {
                        "ok": True,
                        **arcade_queue.store_status(self.server.data_dir, arcade_id, player_uid=uid),
                    })
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            if path == "/api/queue/default":
                uid, name, openid = self._queue_actor(data)
                group_id = str(data.get("groupOpenid") or data.get("group_openid") or "").strip()
                if not group_id:
                    raise QQBridgeError("bad_request", "缺少 groupOpenid")
                try:
                    store, machines = arcade_queue.resolve_store(data.get("arcade_id"))
                    out = arcade_queue.set_group_default(
                        self.server.data_dir, self.server.bridge.group_hash(group_id), store)
                    return self._json(200, {"ok": True, "store": out, "machine_count": machines})
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            if path == "/api/queue/notifications/ack":
                try:
                    return self._json(200, arcade_queue.ack_notification(self.server.data_dir, int(data.get("id"))))
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            if path == "/api/queue/notifications/fail":
                try:
                    return self._json(200, arcade_queue.fail_notification(
                        self.server.data_dir, int(data.get("id")), data.get("error") or "send_failed"))
                except arcade_queue.QueueError as exc:
                    return self._queue_error(exc)
            return self._json(404, {"ok": False, "error": "not found"})
        except Exception as exc:
            if isinstance(exc, arcade_queue.QueueError):
                return self._queue_error(exc)
            return self._error(exc)


def start_local_bridge(data_dir, port: int = 8766, host: str = "127.0.0.1"):
    """Start the loopback bridge in a daemon thread and return the server."""
    if str(host) not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("QQ bridge must bind to loopback only")
    bridge = qq_bridge.QQBridge(data_dir)
    token = bridge.internal_token()
    server = QQBridgeHTTPServer((host, int(port)), QQBridgeHandler)
    server.bridge = bridge
    server.token = token
    server.data_dir = Path(data_dir)
    server.rows_cache = None
    server.rows_lock = threading.Lock()
    thread = threading.Thread(target=server.serve_forever, name="qq-bridge-http", daemon=True)
    thread.start()
    return server
