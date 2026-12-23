# -*- coding: utf-8 -*-
"""Long-lived Arcade credential and automatic score refresh.

A QR login creates a short-lived title-server session and the current
``qr_extract`` flow deliberately logs out afterwards so the arcade is not
blocked.  ``maimai-ffi`` can also resolve a QR into an encrypted user id that
can be reused later (it does not expire).  This module stores that credential
locally and uses it to refresh the player's score list without another QR.

The Arcade read-only interface only returns the basic score fields
(achievement and DX score).  It does not return play count / FC / FS, so those
fields are preserved from the last full QR scan.  B50 and Rating are rebuilt
from the refreshed achievements, using the same local rules as the rest of
the app.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import ability, concurrency, player
from .paths import DATA_DIR

CREDENTIAL_FILE = "arcade_credential.json"
REFRESH_STATE_FILE = "auto_refresh_state.json"
CAPTURE_TIMEOUT_SECONDS = 8.0


class ArcadeSyncError(RuntimeError):
    """Raised when the one-time credential or the Arcade endpoint fails."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _player_dir(uid, data_dir=None) -> Path:
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    return root / "players" / str(uid)


def credential_path(uid, data_dir=None) -> Path:
    return _player_dir(uid, data_dir) / CREDENTIAL_FILE


def _proxy():
    return os.environ.get("MAIMAI_LENS_ARCADE_PROXY") or os.environ.get("arcade_provider_http_proxy") or None


def available() -> bool:
    try:
        from maimai_ffi import arcade  # noqa: F401
        return True
    except Exception:
        return False


def load_credential(uid, data_dir=None) -> str | None:
    path = credential_path(uid, data_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict):
        value = data.get("credential")
        return str(value) if value else None
    if isinstance(data, str):
        return data
    return None


def has_credential(uid, data_dir=None) -> bool:
    return bool(load_credential(uid, data_dir))


def save_credential(uid, credential: str, data_dir=None) -> Path:
    path = credential_path(uid, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "credential": str(credential),
        "captured_at": _now_iso(),
        "source": "maimai-ffi",
    }
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    # A fresh credential supersedes any older refresh failure marker.
    clear_refresh_state(uid, data_dir)
    return path


def refresh_state_path(uid, data_dir=None) -> Path:
    return _player_dir(uid, data_dir) / REFRESH_STATE_FILE


def load_refresh_state(uid, data_dir=None) -> dict:
    path = refresh_state_path(uid, data_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_private_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def record_refresh_failure(uid, message: str, data_dir=None) -> Path:
    path = refresh_state_path(uid, data_dir)
    _write_private_json(path, {
        "last_error": str(message or "自动更新失败"),
        "last_error_at": _now_iso(),
    })
    return path


def clear_refresh_state(uid, data_dir=None) -> None:
    try:
        refresh_state_path(uid, data_dir).unlink()
    except OSError:
        pass


async def capture_credential(qr: str) -> str:
    """Resolve a QR into the long-lived encrypted player id.

    This is called only after ``UserLoginApi`` and the full data fetch have
    completed, inside the original login-session window.  The QR is never
    written or logged.  Errors are intentionally reduced to an exception type
    so a vendor error containing request data cannot leak into the status/UI.
    """
    if not qr:
        raise ArcadeSyncError("凭据捕获失败：没有可用的二维码")
    if not available():
        raise ArcadeSyncError("自动更新组件未安装")
    try:
        from maimai_ffi import arcade
        data = await arcade.get_uid_encrypted(str(qr), http_proxy=_proxy())
    except Exception as exc:
        raise ArcadeSyncError("凭据捕获失败：%s" % type(exc).__name__) from exc
    if isinstance(data, (bytes, bytearray)):
        try:
            credential = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ArcadeSyncError("凭据捕获失败：返回值编码异常") from exc
    else:
        credential = str(data) if data else ""
    if not credential:
        raise ArcadeSyncError("凭据捕获失败：未返回长期凭据")
    return credential


async def capture_and_store_credential(uid, qr: str, data_dir=None, timeout=None) -> dict:
    """Capture once after login and persist the long-lived credential.

    This function never raises for normal capture/storage failures.  The caller
    can continue the bind and safe logout; ``state`` records exactly what
    happened.  An existing credential is never removed on failure.
    """
    started = time.monotonic()
    had_credential = has_credential(uid, data_dir)
    state = "failed"
    message = "凭据捕获失败"
    if not qr:
        message = "未能捕获自动更新凭据：没有可用的二维码"
    elif not available():
        state = "unavailable"
        message = "自动更新组件未安装：请先在本地环境安装 maimai-ffi"
    else:
        try:
            credential = await asyncio.wait_for(
                capture_credential(qr),
                timeout=float(timeout or CAPTURE_TIMEOUT_SECONDS),
            )
        except asyncio.TimeoutError:
            state = "timeout"
            message = "凭据捕获超时"
        except ArcadeSyncError as exc:
            message = str(exc)
        except Exception as exc:  # pragma: no cover - defensive; do not leak details
            message = "凭据捕获失败：%s" % type(exc).__name__
        else:
            try:
                save_credential(uid, credential, data_dir)
            except Exception as exc:
                state = "failed"
                message = "凭据保存失败：%s" % type(exc).__name__
            else:
                state = "ok"
                message = "长期只读凭据已保存，自动更新已启用"
    has_now = has_credential(uid, data_dir)
    if state != "ok":
        if has_now:
            message = message + "；沿用已有凭据"
        else:
            message = message + "，自动更新未启用"
    return {
        "state": state,
        "message": message,
        "at": _now_iso(),
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "had_credential": bool(had_credential),
        "has_credential": bool(has_now),
    }


async def _fetch_scores(credential: str) -> list[dict]:
    from maimai_ffi import arcade
    scores = await arcade.get_user_scores(credential.encode(), http_proxy=_proxy())
    return list(scores or [])


def _achievement(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v > 200:
        v /= 10000.0
    return v


def score_rank_index(achievement: float) -> int:
    """Raw scoreRank / RATE_NAMES index for an achievement percentage."""
    thresholds = (
        (100.5, 13), (100.0, 12), (99.5, 11), (99.0, 10), (98.0, 9),
        (97.0, 8), (94.0, 7), (90.0, 6), (80.0, 5), (75.0, 4),
        (70.0, 3), (60.0, 2), (50.0, 1),
    )
    for threshold, rank in thresholds:
        if achievement >= threshold:
            return rank
    return 0


def _feature_index(rows):
    index = {}
    for row in rows:
        index.setdefault((str(row["song_id"]), int(row["difficulty"])), row)
    return index


def _find_chart(index, music_id, level):
    direct = index.get((str(int(music_id)), int(level) + 1))
    if direct is not None:
        return direct
    return index.get((str(int(music_id) % 10000), int(level) + 1))


def _int_value(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def merge_arcade_scores(raw: dict, rows, arcade_scores: list[dict]) -> dict:
    """Merge basic Arcade scores into raw.json.

    Existing play count / FC / FS are kept.  A chart with a lower achievement
    is never allowed to replace a higher local best.  New charts are added
    with ``playCount=0`` because this read-only endpoint has no PC data.
    """
    api = raw.setdefault("api", {})
    records = api.get("GetUserMusicApi")
    if not isinstance(records, list):
        records = []
        api["GetUserMusicApi"] = records
    chart_index = _feature_index(rows)
    record_index = {}
    for record in records:
        try:
            record_index[(int(record["musicId"]), int(record["level"]))] = record
        except (KeyError, TypeError, ValueError):
            continue

    updated = 0
    added = 0
    for score in arcade_scores:
        if not isinstance(score, dict):
            continue
        music_id = _int_value(score.get("musicId"))
        level = _int_value(score.get("level"))
        if music_id is None or level is None:
            continue
        if _find_chart(chart_index, music_id, level) is None:
            continue
        achievement = _achievement(score.get("achievement"))
        if achievement is None:
            continue
        dx_score = _int_value(score.get("dx_score"))
        if dx_score is None:
            dx_score = _int_value(score.get("deluxscoreMax"))
        play_count = _int_value(score.get("playCount"))
        if play_count is None:
            play_count = _int_value(score.get("play_count"))

        key = (music_id, level)
        record = record_index.get(key)
        if record is None:
            record = {
                "musicId": music_id,
                "level": level,
                "playCount": play_count if play_count is not None else 0,
                "achievement": int(round(achievement * 10000)),
                "comboStatus": _int_value(score.get("comboStatus")) or 0,
                "syncStatus": _int_value(score.get("syncStatus")) or 0,
                "deluxscoreMax": dx_score if dx_score is not None else 0,
                "scoreRank": score_rank_index(achievement),
                "extNum1": 0,
                "extNum2": 0,
            }
            records.append(record)
            record_index[key] = record
            added += 1
            continue

        changed = False
        previous = _achievement(record.get("achievement")) or 0.0
        if achievement > previous + 1e-9:
            record["achievement"] = int(round(achievement * 10000))
            record["scoreRank"] = score_rank_index(achievement)
            changed = True
        if dx_score is not None and dx_score > int(record.get("deluxscoreMax") or 0):
            record["deluxscoreMax"] = dx_score
            changed = True
        if play_count is not None and play_count > int(record.get("playCount") or 0):
            record["playCount"] = play_count
            changed = True
        if changed:
            updated += 1

    return {"updated": updated, "added": added, "total": len(records)}


def _sort_key(candidate):
    # Official B50 tie-breaks on achievement at the same rating.
    return (-candidate["rating"], -candidate["ach"], -candidate["ds"],
            candidate["music_id"], candidate["level"])


def rebuild_rating(raw: dict, rows) -> dict:
    """Recompute the official-shaped B35/B15 lists and Rating from scores.

    For the current rules this reproduces the official rating exactly for the
    account we tested.  FC/AP bonuses are not available from the lightweight
    Arcade API; those are already reflected in the last full QR scan, but
    after an automatic refresh this is a locally computed B50.
    """
    api = raw.setdefault("api", {})
    scores = api.get("GetUserMusicApi") or []
    chart_index = _feature_index(rows)
    current_versions = ability.current_b15_versions(raw, rows)

    old_rating = ((api.get("GetUserRatingApi") or {}).get("userRating") or {})
    old_rom = {}
    version_to_rom = {}
    for entry in (old_rating.get("ratingList") or []) + (old_rating.get("newRatingList") or []):
        music_id = _int_value(entry.get("musicId"))
        level = _int_value(entry.get("level"))
        rom = entry.get("romVersion")
        if music_id is None or level is None:
            continue
        old_rom[(music_id, level)] = rom
        chart = _find_chart(chart_index, music_id, level)
        version = (chart or {}).get("version")
        if version and rom is not None:
            try:
                version_to_rom[version] = max(int(version_to_rom.get(version, 0)), int(rom))
            except (TypeError, ValueError):
                pass

    candidates = []
    for score in scores:
        if not isinstance(score, dict):
            continue
        music_id = _int_value(score.get("musicId"))
        level = _int_value(score.get("level"))
        if music_id is None or level is None:
            continue
        chart = _find_chart(chart_index, music_id, level)
        if chart is None or "宴" in str(chart.get("difficulty_name") or ""):
            continue
        ds = chart.get("level_num")
        if ds is None:
            continue
        achievement = _achievement(score.get("achievement"))
        if achievement is None:
            continue
        candidates.append({
            "music_id": music_id,
            "level": level,
            "achievement": achievement,
            "ach": achievement,
            "ds": float(ds),
            "rating": player.single_rating(achievement, float(ds)),
            "version": chart.get("version"),
            "bucket": "b15" if chart.get("version") in current_versions else "b35",
        })

    def make_entries(bucket, count):
        chosen = sorted([c for c in candidates if c["bucket"] == bucket], key=_sort_key)[:count]
        entries = []
        for c in chosen:
            rom = old_rom.get((c["music_id"], c["level"]))
            if rom is None:
                rom = version_to_rom.get(c["version"])
            if rom is None:
                rom = 25500 if bucket == "b15" else 25000
            entries.append({
                "musicId": c["music_id"],
                "level": c["level"],
                "romVersion": int(rom),
                "achievement": int(round(c["achievement"] * 10000)),
            })
        return entries, sum(c["rating"] for c in chosen)

    b35, b35_total = make_entries("b35", 35)
    b15, b15_total = make_entries("b15", 15)
    total = b35_total + b15_total

    rating_api = api.setdefault("GetUserRatingApi", {})
    user_rating = rating_api.setdefault("userRating", {})
    user_rating["ratingList"] = b35
    user_rating["newRatingList"] = b15

    data_api = api.setdefault("GetUserDataApi", {})
    user_data = data_api.setdefault("userData", {})
    user_data["playerRating"] = total
    user_data["playerOldRating"] = b35_total
    user_data["playerNewRating"] = b15_total
    user_data["musicRating"] = total
    try:
        if int(user_data.get("highestRating") or 0) < total:
            user_data["highestRating"] = total
    except (TypeError, ValueError):
        user_data["highestRating"] = total
    return {"rating": total, "rating_b35": b35_total, "rating_b15": b15_total,
            "b35": b35, "b15": b15}


def _write_raw(uid, raw, data_dir=None) -> Path:
    path = _player_dir(uid, data_dir) / "raw.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("raw.json.tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    return path


def refresh_player_sync(uid, data_dir=None, rows=None, *, wait: bool = True) -> dict:
    """Fetch Arcade scores and update one player's raw.json.

    A QR bind for this uid holds the same lock through its raw.json write and
    its background safe logout.  Manual /api/refresh passes wait=False so it
    can return 409 immediately during that window; background auto-refresh
    keeps the default wait=True.
    """
    with concurrency.player_lock(uid, blocking=wait):
        try:
            result = _refresh_player_sync_locked(uid, data_dir, rows)
        except Exception as exc:
            # Keep the last successful raw.json untouched.  The separate state
            # file is what makes the B50 page show "自动更新失效".
            if available() and load_credential(uid, data_dir):
                try:
                    record_refresh_failure(uid, str(exc), data_dir)
                except Exception:
                    pass
            raise
        else:
            clear_refresh_state(uid, data_dir)
            return result


def _refresh_player_sync_locked(uid, data_dir=None, rows=None) -> dict:
    if not available():
        raise ArcadeSyncError("自动更新组件未安装：请安装 maimai-ffi（pip install -e '.[arcade]'）")
    credential = load_credential(uid, data_dir)
    if not credential:
        raise ArcadeSyncError("尚未启用自动更新：请重新扫码启用")
    raw = player.load_raw(uid, data_dir)
    if not raw:
        raise ArcadeSyncError("找不到玩家数据，请先完成一次完整扫码")
    if rows is None:
        from . import b50 as b50_module
        rows = b50_module.load_features()
    try:
        scores = asyncio.run(asyncio.wait_for(_fetch_scores(credential), timeout=90))
    except Exception as exc:
        raise ArcadeSyncError("自动更新失效，请重新扫码启用：读取机台成绩失败（%s）" %
                              type(exc).__name__) from exc
    if not scores:
        raise ArcadeSyncError("自动更新失效，请重新扫码启用：机台接口没有返回成绩")

    merge = merge_arcade_scores(raw, rows, scores)
    rating = rebuild_rating(raw, rows)
    meta = raw.setdefault("data_meta", {})
    if not meta.get("full_scan_at"):
        meta["full_scan_at"] = raw.get("fetched_at")
    now = _now_iso()
    pc_unknown = 0
    for record in raw.get("api", {}).get("GetUserMusicApi") or []:
        try:
            if int(record.get("playCount") or 0) == 0:
                pc_unknown += 1
        except (TypeError, ValueError, AttributeError):
            continue
    meta.update({
        "last_updated_at": now,
        "auto_updated_at": now,
        "source": "arcade_auto",
        "pc_stale": True,
        "auto_scores": len(scores),
        "pc_unknown": pc_unknown,
    })
    _write_raw(uid, raw, data_dir)
    return {
        "ok": True,
        "user_id": str(uid),
        "rating": rating["rating"],
        "rating_b35": rating["rating_b35"],
        "rating_b15": rating["rating_b15"],
        "merge": merge,
        "meta": meta,
    }


def _last_updated(raw: dict):
    meta = raw.get("data_meta") or {}
    value = meta.get("last_updated_at") or raw.get("fetched_at")
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def refresh_all(data_dir=None, rows=None, min_interval_seconds: float = 0) -> list[dict]:
    """Refresh every player that has a stored credential."""
    if not available():
        return []
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    if rows is None:
        from . import b50 as b50_module
        rows = b50_module.load_features()
    results = []
    now = datetime.now(timezone.utc)
    for credential_file in sorted((root / "players").glob("*/" + CREDENTIAL_FILE)):
        uid = credential_file.parent.name
        raw = player.load_raw(uid, root)
        if not raw:
            continue
        if min_interval_seconds > 0:
            updated = _last_updated(raw)
            if updated is not None and (now - updated).total_seconds() < min_interval_seconds:
                continue
        try:
            result = refresh_player_sync(uid, root, rows)
            results.append({"uid": uid, "ok": True, "rating": result["rating"]})
        except Exception as exc:
            results.append({"uid": uid, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
    return results
