# -*- coding: utf-8 -*-
"""QQ-bot bridge: one-time bind codes, QQ/player bindings and B50 summaries.

Security/privacy design:
- 6-digit codes are kept only as keyed HMAC digests, never in plaintext.
- The QQ openid is not stored either; bindings store an HMAC digest and a short
  non-reversible hint.  A nickname (optional) is stored for display.
- The local SQLite database, the HMAC secret and the local bridge token are all
  mode 600 under ``data/qq_bridge/``.
- The website API binds only through the ml_sid -> uid session.  The CLI (or
  the loopback-only bridge server) is the only path that takes a QQ openid.

The module deliberately has no dependency on the web server, so the CLI can
use the same store while the service is running.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from . import b50, player, scores
from .paths import DATA_DIR

CODE_TTL_SECONDS = 600
CODE_GENERATE_LIMIT = 5
CODE_GENERATE_WINDOW = 600
BIND_ATTEMPT_LIMIT = 10
BIND_ATTEMPT_WINDOW = 600
BIND_GLOBAL_ATTEMPT_LIMIT = 300
DEFAULT_PUBLIC_URL = "https://maimai-lens.top"

_OPENID_RE = re.compile(r"^[A-Za-z0-9_.:@-]{4,256}$")
_CODE_RE = re.compile(r"^[0-9]{6}$")


class QQBridgeError(Exception):
    """A user-safe QQ bridge failure."""

    def __init__(self, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)
        self.retry_after = retry_after


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(float(epoch), timezone.utc).replace(microsecond=0).isoformat()


def _valid_openid(value) -> bool:
    return bool(_OPENID_RE.fullmatch(str(value or "").strip()))


def _clean_nickname(value) -> str:
    text = "".join(ch for ch in str(value or "") if ch == " " or (ch >= "!" and ch.isprintable()))
    return text.strip()[:40]


def _public_url() -> str:
    return (os.environ.get("MAIMAI_LENS_PUBLIC_URL") or DEFAULT_PUBLIC_URL).rstrip("/")


def _in_window_retry(rows, window: float, now: float) -> int:
    if not rows:
        return 0
    oldest = min(float(row[0]) for row in rows)
    return max(1, int(window - (now - oldest) + 0.999))


def _format_time(value) -> str:
    text = str(value or "").strip()
    if not text:
        return "—"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return text


def format_b50_text(summary: dict) -> str:
    """Group-friendly B50 summary; never includes uid/openid/code."""
    summary = summary or {}
    name = summary.get("player_name") or "未命名玩家"
    rating = summary.get("rating")
    lines = ["舞萌 B50 摘要", "玩家：%s" % name, "Rating：%s" % (rating if rating is not None else "—")]
    if summary.get("rating_b35") is not None or summary.get("rating_b15") is not None:
        lines.append("B35 %s / B15 %s" % (
            summary.get("rating_b35") if summary.get("rating_b35") is not None else "—",
            summary.get("rating_b15") if summary.get("rating_b15") is not None else "—",
        ))
    lines.append("B35 %s 首 / B15 %s 首" % (
        summary.get("b35_count", 0), summary.get("b15_count", 0)))
    highest = summary.get("highest_achievement")
    if highest:
        lines.append("最高达成率（非宴）：%.4f%% · %s（%s %s）" % (
            float(highest.get("achievement") or 0),
            highest.get("title") or "—",
            highest.get("difficulty") or "—",
            _level_text(highest.get("level")),
        ))
    refreshed = []
    if summary.get("last_updated_at"):
        refreshed.append("成绩更新 " + _format_time(summary.get("last_updated_at")))
    if summary.get("full_scan_at"):
        refreshed.append("完整扫码 " + _format_time(summary.get("full_scan_at")))
    if refreshed:
        lines.append("最近刷新：" + "；".join(refreshed))
    for key, label in (("b35_top", "B35 前 3"), ("b15_top", "B15 前 3")):
        entries = summary.get(key) or []
        if not entries:
            continue
        lines.append(label + "：")
        for index, entry in enumerate(entries, start=1):
            lines.append("%d. %s · %s %s · %.4f%% · rating %s" % (
                index,
                entry.get("title") or "—",
                entry.get("difficulty") or "—",
                _level_text(entry.get("level")),
                float(entry.get("achievement") or 0),
                entry.get("rating") if entry.get("rating") is not None else "—",
            ))
    site = summary.get("website_url") or (_public_url() + "/#/b50")
    lines.append("完整 B50：%s" % site)
    return "\n".join(lines)


def _level_text(value) -> str:
    try:
        return "%.1f" % float(value)
    except (TypeError, ValueError):
        return "?"


class QQBridge:
    def __init__(self, data_dir=None, now=None):
        self.data_dir = Path(data_dir).expanduser() if data_dir is not None else Path(DATA_DIR)
        self.root = self.data_dir / "qq_bridge"
        self.db_path = self.root / "bridge.sqlite"
        self.secret_path = self.root / "secret"
        self.token_path = self.root / "token"
        self._clock = now if callable(now) else time.time
        self._secret_cache = None
        self._token_cache = None
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass
        self._init_db()

    # ------------------------------------------------------------ files
    def _read_secret(self, path: Path, cache_attr: str) -> str:
        cached = getattr(self, cache_attr)
        if cached:
            return cached
        try:
            value = path.read_text(encoding="utf-8").strip()
            if value:
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass
                setattr(self, cache_attr, value)
                return value
        except OSError:
            pass
        value = secrets.token_hex(32)
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            try:
                value = path.read_text(encoding="utf-8").strip()
            except OSError:
                value = ""
        else:
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(value)
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
        if not value:
            raise QQBridgeError("storage", "本地 QQ 绑定数据不可用，请稍后重试")
        setattr(self, cache_attr, value)
        return value

    def secret(self) -> str:
        return self._read_secret(self.secret_path, "_secret_cache")

    def internal_token(self) -> str:
        return self._read_secret(self.token_path, "_token_cache")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS codes (
                    code_hash TEXT PRIMARY KEY,
                    uid TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    used_at REAL,
                    used_by_hash TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_codes_uid ON codes(uid)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS bindings (
                    uid TEXT PRIMARY KEY,
                    openid_hash TEXT NOT NULL UNIQUE,
                    nickname TEXT NOT NULL DEFAULT '',
                    group_hash TEXT NOT NULL DEFAULT '',
                    bound_at REAL NOT NULL
                )
            """)
            # 同一网站账号可以绑定多个 QQ 入口（美咕噜 / 奶萌是不同的
            # AppID，同一个 QQ 用户会拿到不同的 openid）。bindings 保留
            # 第一条主绑定，额外的 robot/入口放在这里；解绑时一起清掉。
            conn.execute("""
                CREATE TABLE IF NOT EXISTS binding_aliases (
                    openid_hash TEXT PRIMARY KEY,
                    uid TEXT NOT NULL,
                    nickname TEXT NOT NULL DEFAULT '',
                    group_hash TEXT NOT NULL DEFAULT '',
                    bound_at REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_binding_aliases_uid ON binding_aliases(uid)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS code_requests (
                    uid TEXT NOT NULL,
                    requested_at REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_code_requests_uid ON code_requests(uid, requested_at)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS bind_attempts (
                    openid_hash TEXT NOT NULL,
                    attempted_at REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_bind_attempts_openid ON bind_attempts(openid_hash, attempted_at)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS short_states (
                    openid_hash TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY(openid_hash, kind)
                )
            """)
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    # ------------------------------------------------------------- hashes
    def _hmac(self, kind: str, value: str) -> str:
        key = self.secret().encode("utf-8")
        msg = (kind + ":" + str(value)).encode("utf-8")
        return hmac.new(key, msg, hashlib.sha256).hexdigest()

    def code_hash(self, code: str) -> str:
        return self._hmac("code", str(code))

    def openid_hash(self, openid: str) -> str:
        return self._hmac("openid", str(openid))

    def group_hash(self, openid: str) -> str:
        return self._hmac("group", str(openid)) if openid else ""

    # -------------------------------------------------------------- store
    @staticmethod
    def _cleanup(conn, now: float) -> None:
        # Expired/used codes are deleted as soon as their 10-minute window
        # ends; older rate-limit counters are retained for a day.
        cutoff = float(now) - 86400
        conn.execute("DELETE FROM codes WHERE expires_at < ?", (float(now),))
        conn.execute("DELETE FROM code_requests WHERE requested_at < ?", (cutoff,))
        conn.execute("DELETE FROM bind_attempts WHERE attempted_at < ?", (cutoff,))
        conn.execute("DELETE FROM short_states WHERE expires_at < ?", (float(now),))

    def _binding_public(self, row) -> dict:
        if row is None:
            return {"bound": False}
        return {
            "bound": True,
            "nickname": row["nickname"] or "",
            "hint": "标识 " + str(row["openid_hash"])[:8],
            "boundAt": _iso(row["bound_at"]),
        }

    def _attempt_retry(self, conn, openid_hash: str, now: float) -> int:
        rows = conn.execute(
            "SELECT attempted_at FROM bind_attempts WHERE openid_hash=? AND attempted_at>?",
            (openid_hash, now - BIND_ATTEMPT_WINDOW),
        ).fetchall()
        if not rows:
            return 0
        return _in_window_retry(rows, BIND_ATTEMPT_WINDOW, now) if len(rows) >= BIND_ATTEMPT_LIMIT else 0

    def _global_attempt_retry(self, conn, now: float) -> int:
        rows = conn.execute(
            "SELECT attempted_at FROM bind_attempts WHERE attempted_at>?",
            (now - BIND_ATTEMPT_WINDOW,),
        ).fetchall()
        if not rows:
            return 0
        return _in_window_retry(rows, BIND_ATTEMPT_WINDOW, now) if len(rows) >= BIND_GLOBAL_ATTEMPT_LIMIT else 0

    @staticmethod
    def _record_attempt(conn, openid_hash: str, now: float) -> None:
        conn.execute(
            "INSERT INTO bind_attempts(openid_hash, attempted_at) VALUES(?,?)",
            (openid_hash, now),
        )

    # -------------------------------------------------------------- codes
    def generate_code(self, uid, now=None) -> dict:
        uid = str(uid or "").strip()
        if not uid:
            raise QQBridgeError("session", "未绑定玩家：请先完成 B50 二维码绑定")
        now = float(self._clock() if now is None else now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._cleanup(conn, now)
            rows = conn.execute(
                "SELECT requested_at FROM code_requests WHERE uid=? AND requested_at>?",
                (uid, now - CODE_GENERATE_WINDOW),
            ).fetchall()
            if len(rows) >= CODE_GENERATE_LIMIT:
                retry = _in_window_retry(rows, CODE_GENERATE_WINDOW, now)
                conn.execute("ROLLBACK")
                raise QQBridgeError("code_rate_limited", "生成绑定码太频繁，请稍后再试", retry)
            conn.execute("DELETE FROM codes WHERE uid=? AND used_at IS NULL", (uid,))
            code = None
            code_digest = None
            for _ in range(80):
                candidate = "%06d" % secrets.randbelow(1000000)
                digest = self.code_hash(candidate)
                if conn.execute("SELECT 1 FROM codes WHERE code_hash=?", (digest,)).fetchone() is None:
                    code, code_digest = candidate, digest
                    break
            if code is None:
                conn.execute("ROLLBACK")
                raise QQBridgeError("code_generation", "绑定码生成失败，请稍后重试")
            expires_at = now + CODE_TTL_SECONDS
            conn.execute(
                "INSERT INTO codes(code_hash, uid, created_at, expires_at) VALUES(?,?,?,?)",
                (code_digest, uid, now, expires_at),
            )
            conn.execute(
                "INSERT INTO code_requests(uid, requested_at) VALUES(?,?)",
                (uid, now),
            )
            conn.execute("COMMIT")
            return {
                "code": code,
                "expires_at": expires_at,
                "expiresAt": _iso(expires_at),
                "expiresIn": CODE_TTL_SECONDS,
            }
        except QQBridgeError:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def bind(self, code, openid, nickname="", group_openid="", now=None) -> dict:
        code = str(code or "").strip()
        openid = str(openid or "").strip()
        group_openid = str(group_openid or "").strip()
        if not _valid_openid(openid):
            raise QQBridgeError("invalid_openid", "QQ 标识无法识别，请由 QQ 机器人重试")
        if group_openid and not _valid_openid(group_openid):
            raise QQBridgeError("invalid_group", "群标识无法识别，请由 QQ 机器人重试")
        now = float(self._clock() if now is None else now)
        openid_digest = self.openid_hash(openid)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._cleanup(conn, now)
            retry = self._attempt_retry(conn, openid_digest, now)
            if retry:
                conn.execute("ROLLBACK")
                raise QQBridgeError("too_many_attempts", "绑定尝试次数过多，请稍后再试", retry)
            retry = self._global_attempt_retry(conn, now)
            if retry:
                conn.execute("ROLLBACK")
                raise QQBridgeError("too_many_attempts", "绑定尝试次数过多，请稍后再试", retry)
            # Invalid/expired/used codes deliberately share one message so the
            # bridge does not reveal whether a code existed.
            row = None
            if _CODE_RE.fullmatch(code):
                row = conn.execute(
                    "SELECT uid, used_at, expires_at FROM codes WHERE code_hash=?",
                    (self.code_hash(code),),
                ).fetchone()
            if row is None or row["used_at"] is not None or float(row["expires_at"]) <= now:
                self._record_attempt(conn, openid_digest, now)
                conn.execute("COMMIT")
                raise QQBridgeError("invalid_code", "绑定码无效、已过期或已被使用，请回网站 B50 页重新生成")
            uid = str(row["uid"])
            by_openid = conn.execute(
                "SELECT uid, openid_hash, nickname, bound_at FROM bindings WHERE openid_hash=?",
                (openid_digest,),
            ).fetchone()
            by_openid_alias = False
            if by_openid is None:
                by_openid = conn.execute(
                    "SELECT uid, openid_hash, nickname, bound_at FROM binding_aliases WHERE openid_hash=?",
                    (openid_digest,),
                ).fetchone()
                by_openid_alias = by_openid is not None
            by_uid = conn.execute(
                "SELECT uid, openid_hash FROM bindings WHERE uid=?",
                (uid,),
            ).fetchone()
            if by_openid is not None and str(by_openid["uid"]) != uid:
                self._record_attempt(conn, openid_digest, now)
                conn.execute("COMMIT")
                raise QQBridgeError(
                    "qq_bound_other",
                    "该 QQ 已绑定其他网站账号，请先在原网站账号解绑后再生成绑定码",
                )
            if by_uid is None and by_openid_alias:
                # Defensive: a stale alias without a primary row is promoted
                # to a normal binding below.
                conn.execute("DELETE FROM binding_aliases WHERE openid_hash=?", (openid_digest,))
                by_openid = None
            already = by_openid is not None
            alias_added = False
            if by_uid is None:
                conn.execute(
                    "INSERT INTO bindings(uid, openid_hash, nickname, group_hash, bound_at) VALUES(?,?,?,?,?)",
                    (uid, openid_digest, _clean_nickname(nickname), self.group_hash(group_openid), now),
                )
            elif by_openid is None:
                # 网站账号已有主绑定（例如美咕噜），把另一个机器人/入口
                # 的 openid 作为别名挂到同一账号；两个 bot 都能查分。
                conn.execute(
                    "INSERT INTO binding_aliases(openid_hash, uid, nickname, group_hash, bound_at) VALUES(?,?,?,?,?)",
                    (openid_digest, uid, _clean_nickname(nickname), self.group_hash(group_openid), now),
                )
                alias_added = True
            conn.execute(
                "UPDATE codes SET used_at=?, used_by_hash=? WHERE code_hash=?",
                (now, openid_digest, self.code_hash(code)),
            )
            conn.execute("DELETE FROM codes WHERE uid=? AND used_at IS NULL", (uid,))
            conn.execute("DELETE FROM bind_attempts WHERE openid_hash=?", (openid_digest,))
            conn.execute("DELETE FROM short_states WHERE openid_hash=?", (openid_digest,))
            conn.execute("COMMIT")
            binding = self.status_by_uid(uid)
            if alias_added:
                message = "绑定成功：%s 已追加到当前网站账号，可同时用多个 QQ 机器人查询" % (
                    _clean_nickname(nickname) or "QQ 用户"
                )
            elif already:
                message = "该 QQ 已绑定当前网站账号（绑定码已使用）"
            else:
                message = "绑定成功：%s 已关联到当前网站账号，现在在群里直接发“B50”即可查询" % (
                    binding.get("nickname") or "QQ 用户"
                )
            return {
                "ok": True,
                "already_bound": already,
                "message": message,
                "binding": binding,
            }
        except QQBridgeError:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # ----------------------------------------------------------- bindings
    def status_by_uid(self, uid) -> dict:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT uid, openid_hash, nickname, bound_at FROM bindings WHERE uid=?",
                (str(uid),),
            ).fetchone()
        return self._binding_public(row)

    def uid_for_openid(self, openid) -> str | None:
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT uid FROM bindings WHERE openid_hash=? "
                "UNION ALL SELECT uid FROM binding_aliases WHERE openid_hash=? LIMIT 1",
                (self.openid_hash(openid), self.openid_hash(openid)),
            ).fetchone()
        return str(row["uid"]) if row else None

    def status_by_openid(self, openid) -> dict:
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            return {"bound": False}
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT uid, openid_hash, nickname, bound_at FROM bindings WHERE openid_hash=?",
                (self.openid_hash(openid),),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT uid, openid_hash, nickname, bound_at FROM binding_aliases WHERE openid_hash=?",
                    (self.openid_hash(openid),),
                ).fetchone()
        return self._binding_public(row)

    def unbind_by_uid(self, uid) -> dict:
        uid = str(uid or "")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT uid, openid_hash FROM bindings WHERE uid=?", (uid,)).fetchone()
            aliases = conn.execute("SELECT openid_hash FROM binding_aliases WHERE uid=?", (uid,)).fetchall()
            if row or aliases:
                for item in ([row] if row else []) + aliases:
                    conn.execute("DELETE FROM short_states WHERE openid_hash=?", (item["openid_hash"],))
                conn.execute("DELETE FROM binding_aliases WHERE uid=?", (uid,))
                conn.execute("DELETE FROM bindings WHERE uid=?", (uid,))
            conn.execute("DELETE FROM codes WHERE uid=? AND used_at IS NULL", (uid,))
            conn.execute("COMMIT")
        return {
            "ok": True,
            "unbound": bool(row or aliases),
            "message": "已解绑 QQ" if (row or aliases) else "尚未绑定 QQ",
        }

    def unbind_by_openid(self, openid) -> dict:
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            return {"ok": True, "unbound": False, "message": "尚未绑定 QQ"}
        digest = self.openid_hash(openid)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT uid FROM bindings WHERE openid_hash=?",
                (digest,),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT uid FROM binding_aliases WHERE openid_hash=?",
                    (digest,),
                ).fetchone()
            if row:
                uid = str(row["uid"])
                primary = conn.execute(
                    "SELECT openid_hash FROM bindings WHERE uid=?", (uid,),
                ).fetchone()
                aliases = conn.execute(
                    "SELECT openid_hash FROM binding_aliases WHERE uid=?", (uid,),
                ).fetchall()
                hashes = ([primary] if primary else []) + aliases
                for item in hashes:
                    conn.execute("DELETE FROM short_states WHERE openid_hash=?", (item["openid_hash"],))
                    conn.execute("DELETE FROM bind_attempts WHERE openid_hash=?", (item["openid_hash"],))
                conn.execute("DELETE FROM binding_aliases WHERE uid=?", (uid,))
                conn.execute("DELETE FROM bindings WHERE uid=?", (uid,))
                conn.execute("DELETE FROM codes WHERE uid=? AND used_at IS NULL", (uid,))
            conn.execute("COMMIT")
        return {
            "ok": True,
            "unbound": bool(row),
            "message": "已解绑 QQ" if row else "尚未绑定 QQ",
        }

    # --------------------------------------------------------- short state
    def get_state(self, openid, kind="game", now=None):
        """Read a short-lived per-openid state; never stores the openid itself."""
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            return None
        now = float(self._clock() if now is None else now)
        digest = self.openid_hash(openid)
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT state_json, expires_at FROM short_states WHERE openid_hash=? AND kind=?",
                (digest, str(kind)),
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= now:
                conn.execute("DELETE FROM short_states WHERE openid_hash=? AND kind=?", (digest, str(kind)))
                return None
        try:
            value = json.loads(row["state_json"])
        except (TypeError, ValueError):
            return None
        return value if isinstance(value, dict) else None

    def set_state(self, openid, kind, state, ttl=1800, now=None):
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            raise QQBridgeError("invalid_openid", "QQ 标识无法识别，请由 QQ 机器人重试")
        now = float(self._clock() if now is None else now)
        expires_at = now + max(1.0, float(ttl))
        payload = json.dumps(state or {}, ensure_ascii=False)
        digest = self.openid_hash(openid)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._cleanup(conn, now)
            conn.execute(
                "INSERT INTO short_states(openid_hash, kind, state_json, updated_at, expires_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(openid_hash, kind) DO UPDATE SET "
                "state_json=excluded.state_json, updated_at=excluded.updated_at, expires_at=excluded.expires_at",
                (digest, str(kind), payload, now, expires_at),
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        return _iso(expires_at)

    def clear_state(self, openid, kind=None, now=None):
        openid = str(openid or "").strip()
        if not _valid_openid(openid):
            return
        digest = self.openid_hash(openid)
        with closing(self._connect()) as conn:
            if kind is None:
                conn.execute("DELETE FROM short_states WHERE openid_hash=?", (digest,))
            else:
                conn.execute("DELETE FROM short_states WHERE openid_hash=? AND kind=?", (digest, str(kind)))

    # ------------------------------------------------------------- B50
    def _load_rows(self):
        return b50.load_features(self.data_dir / "features.jsonl")

    def b50_for_uid(self, uid, rows=None) -> dict:
        rows = rows if rows is not None else self._load_rows()
        raw = player.load_raw(uid, self.data_dir)
        if not raw:
            raise QQBridgeError("missing_data", "绑定关系还在，但找不到该网站账号的成绩数据，请重新扫码绑定 B50 后再试")
        profile = player.build_profile(raw, rows)
        normalized = scores.build_scores(raw, rows)
        non_utage = [item for item in normalized if not item.get("is_utage")]
        highest = max(non_utage, key=lambda item: float(item.get("achievement") or 0)) if non_utage else None
        def top(entries):
            ordered = sorted(
                entries or [],
                key=lambda item: (item.get("dx_rating") is not None, item.get("dx_rating") or 0),
                reverse=True,
            )
            return [{
                "title": item.get("title") or "",
                "difficulty": item.get("level_index") or "",
                "level": item.get("level_value"),
                "achievement": item.get("achievements"),
                "rating": item.get("dx_rating"),
                "rate": item.get("rate"),
            } for item in ordered[:3]]
        meta = player.data_meta(raw)
        return {
            "player_name": (profile.get("user") or {}).get("name") or "未命名玩家",
            "rating": profile.get("rating"),
            "rating_b35": profile.get("rating_b35"),
            "rating_b15": profile.get("rating_b15"),
            "b35_count": len(profile.get("b35") or []),
            "b15_count": len(profile.get("b15") or []),
            "b35_top": top(profile.get("b35")),
            "b15_top": top(profile.get("b15")),
            "highest_achievement": ({
                "title": highest.get("title") or "",
                "difficulty": highest.get("difficulty") or "",
                "level": highest.get("level_num"),
                "achievement": highest.get("achievement"),
                "rate": highest.get("rate"),
            } if highest else None),
            "score_count": len(profile.get("scores") or []),
            "total_pc": profile.get("total_pc"),
            "full_scan_at": meta.get("full_scan_at"),
            "last_updated_at": meta.get("last_updated_at"),
            "website_url": _public_url() + "/#/b50",
        }

    def b50_for_openid(self, openid, rows=None) -> dict:
        uid = self.uid_for_openid(openid)
        if not uid:
            raise QQBridgeError(
                "not_bound",
                "该 QQ 尚未绑定网站账号。请先到网站 B50 页生成绑定码（%s），再在群里直接发“绑定 123456”。" %
                (_public_url() + "/#/b50"),
            )
        return self.b50_for_uid(uid, rows=rows)

    def b50_text_for_openid(self, openid, rows=None) -> str:
        return format_b50_text(self.b50_for_openid(openid, rows=rows))
