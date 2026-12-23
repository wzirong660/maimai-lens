# -*- coding: utf-8 -*-
"""Turn a raw QR extraction into the player profile the web UI consumes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Optional

from .paths import DATA_DIR

LEVEL_NAMES = ["Basic", "Advanced", "Expert", "Master", "Re:Master"]
RATE_NAMES = ["D", "C", "B", "BB", "BBB", "A", "AA", "AAA", "S", "S+", "SS", "SS+", "SSS", "SSS+"]
FC_NAMES = ["", "FC", "FC+", "AP", "AP+"]
SYNC_NAMES = ["", "FS", "FS+", "FDX", "FDX+", "SYNC"]

# (min achievement, coefficient) - same table as maimai-py / Diving-Fish.
SCORE_COEFFICIENT_TABLE = [
    (0, 0), (10, 1.6), (20, 3.2), (30, 4.8), (40, 6.4), (50, 8.0), (60, 9.6),
    (70, 11.2), (75, 12.0), (80, 13.6), (90, 15.2), (94, 16.8), (97, 20.0),
    (98, 20.3), (99, 20.8), (99.5, 21.1), (100, 21.6), (100.5, 22.4),
]


def achievement_value(raw_value) -> float:
    v = float(raw_value)
    if v > 200:
        v /= 10000.0
    return v


def rating_coefficient(achievement: float) -> float:
    c = 0.0
    for threshold, coef in SCORE_COEFFICIENT_TABLE:
        if achievement >= threshold:
            c = coef
        else:
            break
    return c


def single_rating(achievement: float, ds: float) -> int:
    return int(rating_coefficient(achievement) * float(ds) * min(100.5, achievement) / 100)


def _feature_index(rows: Iterable[dict]):
    idx = {}
    for f in rows:
        idx.setdefault((str(f["song_id"]), int(f["difficulty"])), f)
    return idx


def _find_chart(idx, music_id: int, level: int):
    return idx.get((str(music_id), level + 1)) or idx.get((str(music_id % 10000), level + 1))


def _score_type(title: str) -> str:
    upper = (title or "").upper()
    return "DX" if "[DX]" in upper else "STANDARD"


def _ser_b50_entry(entry: dict, idx: dict, score_idx: dict) -> Optional[dict]:
    music_id, level = int(entry["musicId"]), int(entry["level"])
    f = _find_chart(idx, music_id, level)
    ach = achievement_value(entry["achievement"])
    score = score_idx.get((music_id, level)) or {}
    if f is None:
        return {
            "id": music_id, "title": f"#{music_id}", "type": "DX",
            "level": "?", "level_index": LEVEL_NAMES[level] if level < len(LEVEL_NAMES) else str(level),
            "level_value": None, "achievements": ach, "dx_score": None,
            "dx_rating": None, "rate": None, "fc": None, "fs": None, "dx_star": None,
            "play_count": score.get("playCount"),
            "chart_id": None,
            "regions": [],
        }
    ds = float(f["level_num"])
    rating = single_rating(ach, ds)
    return {
        "id": music_id,
        "title": f["title"],
        "type": _score_type(f["title"]),
        "level": f.get("level"),
        "level_index": LEVEL_NAMES[level] if level < len(LEVEL_NAMES) else str(level),
        "level_value": ds,
        "achievements": ach,
        "dx_score": score.get("deluxscoreMax"),
        "dx_rating": rating,
        "rate": RATE_NAMES[score["scoreRank"]] if isinstance(score.get("scoreRank"), int) and 0 <= score["scoreRank"] < len(RATE_NAMES) else None,
        "fc": FC_NAMES[score["comboStatus"]] if isinstance(score.get("comboStatus"), int) and 0 <= score["comboStatus"] < len(FC_NAMES) else None,
        "fs": SYNC_NAMES[score["syncStatus"]] if isinstance(score.get("syncStatus"), int) and 0 <= score["syncStatus"] < len(SYNC_NAMES) else None,
        "dx_star": None,
        "play_count": score.get("playCount"),
        "chart_id": f.get("chart_id"),
        "regions": list(f.get("regions") or []),
    }


def build_b50(raw: dict, rows: Iterable[dict]) -> dict:
    idx = _feature_index(rows)
    api = raw.get("api", {})
    user_data = (api.get("GetUserDataApi") or {}).get("userData") or {}
    rating_api = (api.get("GetUserRatingApi") or {}).get("userRating") or {}
    scores = api.get("GetUserMusicApi") or []
    score_idx = {(int(s.get("musicId", 0)), int(s.get("level", 0))): s for s in scores}

    b35 = [x for x in (_ser_b50_entry(e, idx, score_idx) for e in (rating_api.get("ratingList") or [])) if x]
    b15 = [x for x in (_ser_b50_entry(e, idx, score_idx) for e in (rating_api.get("newRatingList") or [])) if x]
    return {
        "ok": True,
        "rating": user_data.get("playerRating"),
        "rating_b35": user_data.get("playerOldRating"),
        "rating_b15": user_data.get("playerNewRating"),
        "b35": b35,
        "b15": b15,
    }


def build_profile(raw: dict, rows: Iterable[dict]) -> dict:
    """Profile file content: B50 + compact user info + analysis inputs."""
    api = raw.get("api", {})
    user_data = (api.get("GetUserDataApi") or {}).get("userData") or {}
    scores = api.get("GetUserMusicApi") or []
    b50 = build_b50(raw, rows)
    total_pc = sum(int(s.get("playCount") or 0) for s in scores)
    return {
        **b50,
        "user_id": raw.get("user_id") or user_data.get("userId"),
        "user": {
            "name": user_data.get("userName"),
            "rating": user_data.get("playerRating"),
            "rating_b35": user_data.get("playerOldRating"),
            "rating_b15": user_data.get("playerNewRating"),
            "course_rank": user_data.get("courseRank"),
            "class_rank": user_data.get("classRank"),
            "play_count": user_data.get("playCount"),
            "current_play_count": user_data.get("currentPlayCount"),
            "first_play_date": user_data.get("firstPlayDate"),
            "last_play_date": user_data.get("lastPlayDate"),
            "last_login_date": user_data.get("lastLoginDate"),
            "last_region": user_data.get("lastRegionName"),
            "highest_rating": user_data.get("highestRating"),
            "point": user_data.get("point"),
            "total_point": user_data.get("totalPoint"),
            "total_awake": user_data.get("totalAwake"),
            "icon_id": user_data.get("iconId"),
            "nameplate_id": user_data.get("nameplateId"),
            "trophy_id": user_data.get("trophyId"),
            "title_id": user_data.get("titleId"),
        },
        "score_count": len(scores),
        "total_pc": total_pc,
        "scores": scores,
    }


def data_meta(raw: dict) -> dict:
    """Return the local data timestamps used by the web UI."""
    meta = dict(raw.get("data_meta") or {})
    fetched = raw.get("fetched_at")
    if fetched:
        meta.setdefault("full_scan_at", fetched)
        meta.setdefault("last_updated_at", fetched)
    return meta


def load_raw(uid, data_dir: str | Path | None = None) -> Optional[dict]:
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    path = root / "players" / str(uid) / "raw.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_analysis_records(uid, rows: Iterable[dict], data_dir=None):
    """Normalized score records for b50.match() from the player's raw.json."""
    from .b50 import normalize_scores, match

    raw = load_raw(uid, data_dir)
    if raw is None:
        return []
    scores = (raw.get("api") or {}).get("GetUserMusicApi") or []
    return match(normalize_scores(scores), list(rows))
