# -*- coding: utf-8 -*-
"""Self-service arcade queues (store or per-machine) + notification outbox.

This is intentionally a small, local queue system.  It is shared by the
website ARCADE page and the QQ bridge, uses one SQLite transaction for every
state transition, and never stores scores/credentials.  Notifications contain
the target openids only in the local 600 database; CLI listings mask them and
the sender can export a local 600 target map without printing openids.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import closing
from pathlib import Path

from . import arcades

WAITING_TTL = 6 * 3600
CALLED_TTL = 15 * 60
DEFAULT_MAX_QUEUE = 50
JOIN_RATE_LIMIT = 10
JOIN_RATE_WINDOW = 600
CALLED_STATUSES = ("waiting", "called")
_QUEUE_LOCK = threading.RLock()
_SWEEPER_LOCK = threading.Lock()
_SWEEPER_STARTED = False
_SWEEPER_THREAD = None


class QueueError(Exception):
    def __init__(self, code, message, retry_after=None, extra=None):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)
        self.retry_after = retry_after
        self.extra = extra or {}


def _now(now=None):
    return float(now) if now is not None else time.time()


def _iso(epoch):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(float(epoch), timezone.utc).replace(microsecond=0).isoformat()


def _clean_name(value):
    text = str(value or "").strip()
    text = "".join(ch for ch in text if ch == " " or ch.isprintable())
    return text[:40] or "玩家"


def _normalize_preference(value):
    text = str(value or "any").strip().lower()
    if text in ("", "any", "不限", "任意"):
        return "any"
    if text in ("1p", "1", "p1"):
        return "1P"
    if text in ("2p", "p2"):
        return "2P"
    raise QueueError("bad_preference", "1P/2P 只支持 1P、2P 或留空（any）。")


def _max_queue():
    try:
        return max(1, min(500, int(os.environ.get("MAIMAI_LENS_QUEUE_MAX", DEFAULT_MAX_QUEUE))))
    except (TypeError, ValueError):
        return DEFAULT_MAX_QUEUE


def _queue_dir(data_dir):
    return Path(data_dir) / "queue"


def _db_path(data_dir):
    return _queue_dir(data_dir) / "queue.sqlite"


def _secret_path(data_dir):
    return _queue_dir(data_dir) / "secret"


def _ensure_dir(data_dir):
    path = _queue_dir(data_dir)
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _secret(data_dir):
    path = _secret_path(data_dir)
    _ensure_dir(data_dir)
    try:
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    value = secrets.token_hex(32)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(value + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return value


def _mask(data_dir, kind, value):
    value = str(value or "")
    if not value:
        return ""
    return hmac.new(_secret(data_dir).encode("utf-8"), (kind + ":" + value).encode("utf-8"),
                    hashlib.sha256).hexdigest()[:10]


def _connect(data_dir):
    _ensure_dir(data_dir)
    conn = sqlite3.connect(str(_db_path(data_dir)), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    _init(conn)
    try:
        os.chmod(_db_path(data_dir), 0o600)
    except OSError:
        pass
    return conn


def _init(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS queue_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            arcade_id INTEGER NOT NULL,
            arcade_name TEXT NOT NULL,
            arcade_city TEXT NOT NULL DEFAULT '',
            scope TEXT NOT NULL CHECK(scope IN ('store','machine')),
            machine_no INTEGER,
            preference TEXT NOT NULL DEFAULT 'any',
            player_uid TEXT NOT NULL,
            display_name TEXT NOT NULL,
            channel TEXT NOT NULL CHECK(channel IN ('web','qq')),
            openid TEXT,
            group_openid TEXT,
            status TEXT NOT NULL CHECK(status IN ('waiting','called','done','cancelled','expired')),
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            called_at REAL,
            expires_at REAL NOT NULL,
            closed_at REAL,
            close_reason TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_queue_active_player_store
            ON queue_entries(arcade_id, player_uid)
            WHERE status IN ('waiting','called');
        CREATE INDEX IF NOT EXISTS idx_queue_key
            ON queue_entries(arcade_id, scope, machine_no, status, id);
        CREATE INDEX IF NOT EXISTS idx_queue_player
            ON queue_entries(player_uid, status, id);
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            queue_entry_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            target_type TEXT NOT NULL CHECK(target_type IN ('group','private')),
            openid TEXT NOT NULL,
            group_openid TEXT,
            text TEXT NOT NULL,
            created_at REAL NOT NULL,
            sent_at REAL,
            attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            cancelled_at REAL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_once
            ON notifications(queue_entry_id, kind, target_type);
        CREATE INDEX IF NOT EXISTS idx_notifications_pending
            ON notifications(sent_at, cancelled_at, id);
        CREATE TABLE IF NOT EXISTS rate_events (
            actor_key TEXT NOT NULL,
            action TEXT NOT NULL,
            ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_rate_events
            ON rate_events(actor_key, action, ts);
        CREATE TABLE IF NOT EXISTS group_defaults (
            group_key TEXT PRIMARY KEY,
            arcade_id INTEGER NOT NULL,
            arcade_name TEXT NOT NULL,
            updated_at REAL NOT NULL
        );
    """)


# ------------------------------------------------------------------ stores
def machine_count(store):
    total = 0
    for arcade in (store or {}).get("arcades") or []:
        if str(arcade.get("machine_group") or "") != "maimai":
            continue
        try:
            quantity = int(arcade.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        if quantity > 0:
            total += quantity
    return total or None


def store_brief(store):
    return {
        "id": store.get("id"),
        "name": store.get("name"),
        "city": store.get("city") or "",
        "province": store.get("province") or "",
        "machine_count": machine_count(store),
    }


def _norm(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip().casefold()


def resolve_store(query):
    """Return (store, machine_count) or raise a user-safe QueueError."""
    text = unicodedata.normalize("NFKC", str(query or "")).strip()
    if not text:
        raise QueueError("store_required", "请写店名；例如 排队 猫窝（大石店）。")
    stores = arcades.load_stores()
    by_id = {str(s.get("id")): s for s in stores}
    if text.isdigit() and text in by_id:
        store = by_id[text]
    else:
        exact = [s for s in stores if _norm(s.get("name")) == _norm(text)]
        if len(exact) == 1:
            store = exact[0]
        else:
            matches = arcades.filter_stores(stores, q=text, machine="maimai")
            if not matches:
                raise QueueError("store_not_found", "没找到机厅；换完整店名/城市关键词，或发 机厅 关键词。")
            if len(matches) > 1:
                names = "、".join(str(s.get("name") or "—") for s in matches[:4])
                raise QueueError("store_ambiguous", "找到多家机厅：%s… 请写更完整的店名。" % names,
                                 extra={"stores": [store_brief(s) for s in matches[:6]]})
            store = matches[0]
    if not store or not any(a.get("machine_group") == "maimai" for a in (store.get("arcades") or [])):
        raise QueueError("no_maimai", "这家店没有舞萌 DX 机台，不能排卡。")
    return store, machine_count(store)


def _queue_label(scope, machine_no, preference):
    base = "全店队列" if scope == "store" else ("%s号机" % machine_no)
    if preference in ("1P", "2P"):
        base += "/" + preference
    return base


def _display_ref(data_dir, uid):
    return _mask(data_dir, "player", uid)[:8]


# ------------------------------------------------------------------ reads
def _key(arcade_id, scope, machine_no):
    return (int(arcade_id), str(scope), int(machine_no) if scope == "machine" else None)


def _active_rows(conn, arcade_id, scope, machine_no):
    return conn.execute(
        "SELECT * FROM queue_entries WHERE arcade_id=? AND scope=? "
        "AND ((? IS NULL AND machine_no IS NULL) OR machine_no=?) "
        "AND status IN ('waiting','called') ORDER BY id",
        (int(arcade_id), scope, machine_no, machine_no),
    ).fetchall()


def _position(conn, row):
    if row["status"] not in CALLED_STATUSES:
        return None
    sql = ("SELECT COUNT(*) FROM queue_entries WHERE arcade_id=? AND scope=? "
           "AND ((? IS NULL AND machine_no IS NULL) OR machine_no=?) "
           "AND status IN ('waiting','called') AND id<=?")
    return int(conn.execute(sql, (row["arcade_id"], row["scope"], row["machine_no"],
                                  row["machine_no"], row["id"])).fetchone()[0])


def _entry_public(data_dir, conn, row, include_position=True):
    position = _position(conn, row) if include_position else None
    label = _queue_label(row["scope"], row["machine_no"], row["preference"])
    return {
        "id": row["id"],
        "arcade_id": row["arcade_id"],
        "arcade_name": row["arcade_name"],
        "arcade_city": row["arcade_city"],
        "scope": row["scope"],
        "machine_no": row["machine_no"],
        "preference": row["preference"],
        "queue_label": label,
        "display_name": row["display_name"],
        "display_ref": _display_ref(data_dir, row["player_uid"]),
        "channel": row["channel"],
        "status": row["status"],
        "position": position,
        "created_at": _iso(row["created_at"]),
        "called_at": _iso(row["called_at"]) if row["called_at"] else None,
        "expires_at": _iso(row["expires_at"]),
        "closed_at": _iso(row["closed_at"]) if row["closed_at"] else None,
        "close_reason": row["close_reason"] or "",
    }


def _queue_summary(data_dir, conn, arcade_id, scope, machine_no, limit=5):
    rows = _active_rows(conn, arcade_id, scope, machine_no)
    called = next((r for r in rows if r["status"] == "called"), None)
    waiting = [r for r in rows if r["status"] == "waiting"]
    called_row = _entry_public(data_dir, conn, called) if called else None
    shown = waiting[:limit]
    return {
        "scope": scope,
        "machine_no": machine_no,
        "queue_label": _queue_label(scope, machine_no, "any"),
        "count": len(rows),
        "waiting_count": len(waiting),
        "called": called_row,
        "next": [_entry_public(data_dir, conn, row) for row in shown],
        "next_count": len(shown),
    }


def _entry_for_id(conn, entry_id):
    return conn.execute("SELECT * FROM queue_entries WHERE id=?", (int(entry_id),)).fetchone()


def _active_for_uid(conn, uid, arcade_id=None):
    sql = "SELECT * FROM queue_entries WHERE player_uid=? AND status IN ('waiting','called')"
    params = [str(uid)]
    if arcade_id is not None:
        sql += " AND arcade_id=?"
        params.append(int(arcade_id))
    sql += " ORDER BY id"
    return conn.execute(sql, params).fetchall()


# ---------------------------------------------------------- notifications
def _cancel_pending_for_entry(conn, entry_id, now):
    conn.execute(
        "UPDATE notifications SET cancelled_at=? WHERE queue_entry_id=? AND sent_at IS NULL AND cancelled_at IS NULL",
        (float(now), int(entry_id)),
    )


def _notify_called(conn, data_dir, row, now):
    if not row["openid"]:
        return
    label = _queue_label(row["scope"], row["machine_no"], row["preference"])
    base = "轮到你排的 %s（%s）了，15 分钟内有效；发 完成 或 取消" % (row["arcade_name"], label)
    targets = []
    if row["group_openid"]:
        targets.append(("group", str(row["group_openid"]), "@%s %s" % (row["display_name"], base)))
    targets.append(("private", None, base))
    for target_type, group_openid, text in targets:
        conn.execute(
            "INSERT OR IGNORE INTO notifications(queue_entry_id,kind,target_type,openid,group_openid,text,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (row["id"], "called", target_type, str(row["openid"]), group_openid, text, float(now)),
        )


def _promote_queue(conn, data_dir, arcade_id, scope, machine_no, now):
    rows = _active_rows(conn, arcade_id, scope, machine_no)
    if not rows or any(r["status"] == "called" for r in rows):
        return None
    head = rows[0]
    conn.execute(
        "UPDATE queue_entries SET status='called', called_at=?, updated_at=?, expires_at=? WHERE id=?",
        (float(now), float(now), float(now) + CALLED_TTL, head["id"]),
    )
    updated = _entry_for_id(conn, head["id"])
    _notify_called(conn, data_dir, updated, now)
    return updated


def _promote_all(conn, data_dir, now):
    keys = conn.execute(
        "SELECT DISTINCT arcade_id, scope, machine_no FROM queue_entries WHERE status IN ('waiting','called')"
    ).fetchall()
    for key in keys:
        _promote_queue(conn, data_dir, key["arcade_id"], key["scope"], key["machine_no"], now)


def sweep(data_dir, now=None):
    """Expire waiting/called entries and promote the next waiting head."""
    now = _now(now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        expired_waiting = conn.execute(
            "UPDATE queue_entries SET status='expired', updated_at=?, closed_at=?, close_reason='waiting_timeout' "
            "WHERE status='waiting' AND expires_at<=?",
            (now, now, now),
        ).rowcount
        expired_rows = conn.execute(
            "SELECT id FROM queue_entries WHERE status='called' AND expires_at<=?", (now,)
        ).fetchall()
        for row in expired_rows:
            _cancel_pending_for_entry(conn, row["id"], now)
        expired_called = conn.execute(
            "UPDATE queue_entries SET status='expired', updated_at=?, closed_at=?, close_reason='called_timeout' "
            "WHERE status='called' AND expires_at<=?",
            (now, now, now),
        ).rowcount
        _promote_all(conn, data_dir, now)
        conn.execute("DELETE FROM rate_events WHERE ts < ?", (now - 86400,))
        conn.execute("COMMIT")
    return {"expired_waiting": int(expired_waiting), "expired_called": int(expired_called)}


# ------------------------------------------------------------------- joins
def _rate_take(conn, actor_key, action, limit, window, now):
    conn.execute("DELETE FROM rate_events WHERE ts < ?", (now - max(window, 86400),))
    rows = conn.execute(
        "SELECT ts FROM rate_events WHERE actor_key=? AND action=? AND ts>?",
        (str(actor_key), action, now - window),
    ).fetchall()
    if len(rows) >= limit:
        oldest = min(float(row["ts"]) for row in rows)
        raise QueueError("rate_limited", "操作过于频繁，请稍后再试。",
                         retry_after=max(1, int(oldest + window - now + 0.999)))
    conn.execute("INSERT INTO rate_events(actor_key, action, ts) VALUES(?,?,?)",
                 (str(actor_key), action, float(now)))


def join(data_dir, arcade_id, scope="store", machine_no=None, preference="any", player_uid="",
         display_name="", channel="web", openid="", group_openid="", now=None):
    """Join a queue.  One active queue per player per store (store-wide)."""
    uid = str(player_uid or "").strip()
    if not uid:
        raise QueueError("not_bound", "未绑定：请先绑定玩家二维码或 QQ。")
    now = _now(now)
    pref = _normalize_preference(preference)
    scope = str(scope or "store").strip().lower()
    if scope not in ("store", "machine"):
        raise QueueError("bad_scope", "排卡类型只能是全店队列或指定机台。")
    channel = str(channel or "web").strip().lower()
    if channel not in ("web", "qq"):
        channel = "web"
    store, machines = resolve_store(arcade_id)
    if scope == "machine":
        if not machines:
            raise QueueError("no_machine_count", "这家店没有可确认的舞萌机台数量，只能排全店队列。")
        match = re.fullmatch(r"\s*(\d+)(?:号机)?\s*", str(machine_no or ""))
        if not match:
            raise QueueError("bad_machine", "机台号必须是 1–%d 号机。" % machines)
        machine_no = int(match.group(1))
        if machine_no < 1 or machine_no > machines:
            raise QueueError("bad_machine", "这家店有 %d 台舞萌，机台号只能是 1–%d。" % (machines, machines))
    else:
        machine_no = None
    sweep(data_dir, now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            _rate_take(conn, uid, "queue_join", JOIN_RATE_LIMIT, JOIN_RATE_WINDOW, now)
            existing = _active_for_uid(conn, uid, store["id"])
            if existing:
                row = existing[0]
                raise QueueError(
                    "already_queued",
                    "你已经在这家店排队（%s，%s）；先取消再换队列。" % (
                        row["arcade_name"], _queue_label(row["scope"], row["machine_no"], row["preference"])),
                    extra={"entry": _entry_public(data_dir, conn, row)},
                )
            key_rows = _active_rows(conn, store["id"], scope, machine_no)
            if len(key_rows) >= _max_queue():
                raise QueueError("queue_full", "这个队列已满（最多 %d 人），请稍后再试。" % _max_queue())
            conn.execute(
                "INSERT INTO queue_entries(arcade_id,arcade_name,arcade_city,scope,machine_no,preference,"
                "player_uid,display_name,channel,openid,group_openid,status,created_at,updated_at,expires_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (store["id"], store.get("name") or "已选机厅", store.get("city") or "",
                 scope, machine_no, pref, uid, _clean_name(display_name), channel,
                 str(openid or ""), str(group_openid or ""), "waiting", now, now, now + WAITING_TTL),
            )
            row = conn.execute("SELECT * FROM queue_entries WHERE id=last_insert_rowid()").fetchone()
            _promote_queue(conn, data_dir, store["id"], scope, machine_no, now)
            row = _entry_for_id(conn, row["id"])
            conn.execute("COMMIT")
            return {"entry": _entry_public(data_dir, conn, row), "store": store_brief(store),
                    "machine_count": machines}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def _choose_active(conn, uid, arcade_id=None, only_called=False):
    rows = _active_for_uid(conn, uid, arcade_id)
    if only_called:
        rows = [r for r in rows if r["status"] == "called"]
    if not rows:
        if only_called:
            raise QueueError("not_called", "你当前没有已叫号的排队。")
        raise QueueError("no_queue", "你当前没有有效排队。")
    if arcade_id is None and len(rows) > 1:
        names = "、".join("%s（%s）" % (
            r["arcade_name"], _queue_label(r["scope"], r["machine_no"], r["preference"])) for r in rows[:5])
        raise QueueError(
            "multiple_queues",
            "你有多个有效排队：%s；请发 取消 店名 或 完成 店名。" % names if not only_called
            else "你有多个已叫号排队：%s；请发 完成 店名。" % names,
            extra={"queues": [{"arcade_id": r["arcade_id"], "arcade_name": r["arcade_name"],
                               "queue_label": _queue_label(r["scope"], r["machine_no"], r["preference"]),
                               "status": r["status"]} for r in rows]},
        )
    return rows[0]


def leave(data_dir, player_uid, arcade_id=None, now=None):
    uid = str(player_uid or "").strip()
    if not uid:
        raise QueueError("not_bound", "未绑定：请先绑定玩家二维码或 QQ。")
    now = _now(now)
    sweep(data_dir, now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = _choose_active(conn, uid, arcade_id)
            conn.execute(
                "UPDATE queue_entries SET status='cancelled', updated_at=?, closed_at=?, close_reason='left' WHERE id=?",
                (now, now, row["id"]),
            )
            _cancel_pending_for_entry(conn, row["id"], now)
            _promote_queue(conn, data_dir, row["arcade_id"], row["scope"], row["machine_no"], now)
            updated = _entry_for_id(conn, row["id"])
            conn.execute("COMMIT")
            return {"entry": _entry_public(data_dir, conn, updated)}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def complete(data_dir, player_uid, arcade_id=None, now=None):
    uid = str(player_uid or "").strip()
    if not uid:
        raise QueueError("not_bound", "未绑定：请先绑定玩家二维码或 QQ。")
    now = _now(now)
    sweep(data_dir, now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = _choose_active(conn, uid, arcade_id, only_called=True)
            conn.execute(
                "UPDATE queue_entries SET status='done', updated_at=?, closed_at=?, close_reason='done' WHERE id=?",
                (now, now, row["id"]),
            )
            _cancel_pending_for_entry(conn, row["id"], now)
            _promote_queue(conn, data_dir, row["arcade_id"], row["scope"], row["machine_no"], now)
            updated = _entry_for_id(conn, row["id"])
            conn.execute("COMMIT")
            return {"entry": _entry_public(data_dir, conn, updated)}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def store_status(data_dir, arcade_id, player_uid=None, now=None):
    now = _now(now)
    sweep(data_dir, now)
    store, machines = resolve_store(arcade_id)
    with closing(_connect(data_dir)) as conn:
        store_q = _queue_summary(data_dir, conn, store["id"], "store", None)
        machine_queues = []
        if machines:
            for number in range(1, machines + 1):
                machine_queues.append(_queue_summary(data_dir, conn, store["id"], "machine", number))
        my = []
        if player_uid:
            for row in _active_for_uid(conn, str(player_uid), store["id"]):
                my.append(_entry_public(data_dir, conn, row))
        return {
            "ok": True,
            "store": store_brief(store),
            "machine_count": machines,
            "store_queue": store_q,
            "machine_queues": machine_queues,
            "my": my,
            "server_time": _iso(now),
        }


def my_entries(data_dir, player_uid, now=None):
    now = _now(now)
    sweep(data_dir, now)
    with closing(_connect(data_dir)) as conn:
        rows = _active_for_uid(conn, str(player_uid))
        return {"ok": True, "entries": [_entry_public(data_dir, conn, row) for row in rows],
                "server_time": _iso(now)}


# ------------------------------------------------------------- default store
def get_group_default(data_dir, group_key):
    key = str(group_key or "").strip()
    if not key:
        return None
    with closing(_connect(data_dir)) as conn:
        row = conn.execute("SELECT * FROM group_defaults WHERE group_key=?", (key,)).fetchone()
    return dict(row) if row else None


def set_group_default(data_dir, group_key, store, now=None):
    key = str(group_key or "").strip()
    if not key:
        raise QueueError("group_required", "只能在 QQ 群里设置默认店。")
    now = _now(now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "INSERT INTO group_defaults(group_key,arcade_id,arcade_name,updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(group_key) DO UPDATE SET arcade_id=excluded.arcade_id,arcade_name=excluded.arcade_name,"
                "updated_at=excluded.updated_at",
                (key, int(store["id"]), str(store.get("name") or ""), now),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return store_brief(store)


# ------------------------------------------------------------- notifications
def _pending_rows(conn, limit=100):
    return conn.execute(
        "SELECT n.*, q.arcade_name, q.scope, q.machine_no, q.preference, q.display_name "
        "FROM notifications n LEFT JOIN queue_entries q ON q.id=n.queue_entry_id "
        "WHERE n.sent_at IS NULL AND n.cancelled_at IS NULL ORDER BY n.id LIMIT ?",
        (max(1, min(500, int(limit or 100))),),
    ).fetchall()


def notifications_pending(data_dir, limit=100, now=None):
    now = _now(now)
    sweep(data_dir, now)
    with closing(_connect(data_dir)) as conn:
        rows = _pending_rows(conn, limit)
        out = []
        for row in rows:
            out.append({
                "id": row["id"],
                "queue_entry_id": row["queue_entry_id"],
                "kind": row["kind"],
                "target_type": row["target_type"],
                "target_masked": _mask(data_dir, "openid", row["openid"]),
                "group_masked": _mask(data_dir, "group", row["group_openid"]) if row["group_openid"] else "",
                "text": row["text"],
                "created_at": _iso(row["created_at"]),
                "attempts": int(row["attempts"] or 0),
                "last_error": row["last_error"] or "",
            })
    return {"ok": True, "notifications": out, "count": len(out)}


def ack_notification(data_dir, notification_id, now=None):
    now = _now(now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM notifications WHERE id=?", (int(notification_id),)).fetchone()
            if not row:
                raise QueueError("notification_not_found", "找不到这条通知。")
            if row["sent_at"] is None:
                conn.execute("UPDATE notifications SET sent_at=?, attempts=attempts+1, last_error=NULL WHERE id=?",
                             (now, int(notification_id)))
            conn.execute("COMMIT")
            return {"ok": True, "id": int(notification_id), "sent": True}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def fail_notification(data_dir, notification_id, error="", now=None):
    now = _now(now)
    message = "".join(ch for ch in str(error or "") if ch == " " or ch.isprintable())[:200] or "send_failed"
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT id FROM notifications WHERE id=?", (int(notification_id),)).fetchone()
            if not row:
                raise QueueError("notification_not_found", "找不到这条通知。")
            conn.execute(
                "UPDATE notifications SET attempts=attempts+1, last_error=? WHERE id=? AND sent_at IS NULL",
                (message, int(notification_id)),
            )
            conn.execute("COMMIT")
            return {"ok": True, "id": int(notification_id), "failed": True}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def export_targets(data_dir, path, limit=200, now=None):
    now = _now(now)
    sweep(data_dir, now)
    target = Path(path)
    with closing(_connect(data_dir)) as conn:
        rows = _pending_rows(conn, limit)
        targets = [{
            "id": row["id"], "queue_entry_id": row["queue_entry_id"], "kind": row["kind"],
            "target_type": row["target_type"], "openid": row["openid"],
            "group_openid": row["group_openid"] or "", "text": row["text"],
            "created_at": _iso(row["created_at"]),
        } for row in rows]
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps({"generated_at": _iso(now), "notifications": targets},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)
    return {"ok": True, "count": len(targets), "path": str(target)}


# ------------------------------------------------------------------ admin
def admin_list(data_dir, active_only=True):
    with closing(_connect(data_dir)) as conn:
        if active_only:
            rows = conn.execute("SELECT * FROM queue_entries WHERE status IN ('waiting','called') ORDER BY arcade_id, scope, machine_no, id").fetchall()
        else:
            rows = conn.execute("SELECT * FROM queue_entries ORDER BY id DESC LIMIT 500").fetchall()
        return {"ok": True, "entries": [_entry_public(data_dir, conn, row) for row in rows]}


def admin_clear(data_dir, arcade_id=None, all_stores=False, now=None):
    now = _now(now)
    with _QUEUE_LOCK, closing(_connect(data_dir)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if all_stores:
                rows = conn.execute("SELECT id FROM queue_entries WHERE status IN ('waiting','called')").fetchall()
            elif arcade_id is not None:
                rows = conn.execute("SELECT id FROM queue_entries WHERE arcade_id=? AND status IN ('waiting','called')",
                                    (int(arcade_id),)).fetchall()
            else:
                raise QueueError("bad_admin", "请指定 --store-id 或 --clear-all。")
            ids = [int(row["id"]) for row in rows]
            for entry_id in ids:
                conn.execute(
                    "UPDATE queue_entries SET status='cancelled', updated_at=?, closed_at=?, close_reason='admin_clear' WHERE id=?",
                    (now, now, entry_id),
                )
                _cancel_pending_for_entry(conn, entry_id, now)
            conn.execute("COMMIT")
            return {"ok": True, "cleared": len(ids)}
        except Exception:
            conn.execute("ROLLBACK")
            raise


def start_sweeper(data_dir, interval=30):
    global _SWEEPER_STARTED, _SWEEPER_THREAD
    with _SWEEPER_LOCK:
        if _SWEEPER_STARTED:
            return
        def run():
            while True:
                try:
                    sweep(data_dir)
                except Exception:
                    pass
                time.sleep(max(5, float(interval or 30)))
        _SWEEPER_THREAD = threading.Thread(target=run, name="arcade-queue-sweeper", daemon=True)
        _SWEEPER_THREAD.start()
        _SWEEPER_STARTED = True
