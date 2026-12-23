# -*- coding: utf-8 -*-
"""Compact per-player snapshots for the PC review page.

A snapshot is recorded after every full bind and every automatic/manual
score refresh.  QR data only contains the current best scores, so earlier
per-play history cannot be reconstructed; this file is append-only from the
first deployment of this feature onward.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .paths import DATA_DIR

HISTORY_FILE = "history.jsonl"
SNAPSHOT_FIELDS = (
    "at", "rating", "b35", "b15", "total_pc", "course_rank",
    "score_count", "highest_rating", "source",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def snapshot_summary(raw: dict) -> dict:
    """Build the compact snapshot keys from a raw QR extraction."""
    api = (raw or {}).get("api") or {}
    user = ((api.get("GetUserDataApi") or {}).get("userData") or {})
    scores = api.get("GetUserMusicApi") or []
    meta = raw.get("data_meta") or {}
    total_pc = 0
    for score in scores:
        try:
            total_pc += max(0, int(score.get("playCount") or 0))
        except (TypeError, ValueError):
            continue
    at = meta.get("last_updated_at") or meta.get("full_scan_at") or raw.get("fetched_at") or _now_iso()
    return {
        "at": at,
        "rating": user.get("playerRating"),
        "b35": user.get("playerOldRating"),
        "b15": user.get("playerNewRating"),
        "total_pc": total_pc,
        "course_rank": user.get("courseRank"),
        "score_count": len(scores),
        "highest_rating": user.get("highestRating"),
        "source": meta.get("source") or ("full_scan" if raw.get("fetched_at") else None),
    }


def history_path(uid, data_dir=None) -> Path:
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    return root / "players" / str(uid) / HISTORY_FILE


def record_snapshot(uid, raw: dict, data_dir=None) -> Path | None:
    """Append one snapshot.  Never called for a failed refresh or a QR enable."""
    if uid is None or not raw:
        return None
    path = history_path(uid, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(snapshot_summary(raw), ensure_ascii=False, separators=(",", ":"))
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def load_history(uid, data_dir=None) -> list[dict]:
    path = history_path(uid, data_dir)
    out: list[dict] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out
