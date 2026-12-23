# -*- coding: utf-8 -*-
"""Normalized all-score view used by the 全成绩 page and the chart profile card.

B50/ability code keeps its existing matcher: Utage scores are deliberately
mapped here through the Utage feature row (difficulty index 6) so the "all
scores" page can display all 1613 rows without changing the existing ability
statistics.  A chart that is absent from features.jsonl (currently only the
current-CN track 12025) is kept as an explicit "未收录曲目 #id" row.
"""
from __future__ import annotations

from . import player

FC_NAMES = player.FC_NAMES
SYNC_NAMES = player.SYNC_NAMES
RATE_NAMES = player.RATE_NAMES
LEVEL_NAMES = player.LEVEL_NAMES
# Current-CN track 12025 is present in data/region_sources/maidata.json and
# chart_stats.json but still absent from features.jsonl/regions.  Fill the
# display title only; its chart details and rating stay explicitly missing.
TITLE_OVERRIDES = {12025: "魔法仕掛けのファンタジア"}


def index_features(rows):
    by_chart = {}
    by_song = {}
    for feature in rows:
        song_id = str(feature.get("song_id"))
        try:
            difficulty = int(feature.get("difficulty"))
        except (TypeError, ValueError):
            continue
        by_chart.setdefault((song_id, difficulty), feature)
        by_song.setdefault(song_id, feature)
    return {"by_chart": by_chart, "by_song": by_song}


def find_feature(index, music_id, level):
    """Find a feature row.  Utage raw scores use level 10 / difficulty 11."""
    try:
        music_id = int(music_id)
        level = int(level)
    except (TypeError, ValueError):
        return None
    by_chart = index["by_chart"]
    for sid in (str(music_id), str(music_id % 10000)):
        found = by_chart.get((sid, level + 1))
        if found is not None:
            return found
    if level == 10:
        for sid in (str(music_id), str(music_id % 10000)):
            found = by_chart.get((sid, 6))
            if found is not None:
                return found
    return None


def feature_for_song(index, song_id):
    """First feature row for a song id (used only for titles in favorites)."""
    return index["by_song"].get(str(song_id))


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _rate_from_achievement(ach):
    for threshold, rank in (
        (100.5, 13), (100.0, 12), (99.5, 11), (99.0, 10), (98.0, 9),
        (97.0, 8), (94.0, 7), (90.0, 6), (80.0, 5), (75.0, 4),
        (70.0, 3), (60.0, 2), (50.0, 1),
    ):
        if ach >= threshold:
            return RATE_NAMES[rank]
    return RATE_NAMES[0]


def _rate_name(raw_rank, ach):
    idx = _int(raw_rank, -1)
    if 0 <= idx < len(RATE_NAMES):
        return RATE_NAMES[idx]
    return _rate_from_achievement(ach)


def build_scores(raw, rows, feature_index=None):
    """Return one normalized row per GetUserMusicApi entry, in raw order."""
    index = feature_index or index_features(rows)
    api = (raw or {}).get("api") or {}
    out = []
    for score in api.get("GetUserMusicApi") or []:
        music_id = _int(score.get("musicId"))
        raw_level = _int(score.get("level"))
        feature = find_feature(index, music_id, raw_level)
        ach = player.achievement_value(score.get("achievement"))
        is_utage = bool(feature and feature.get("difficulty_name") == "宴") or raw_level >= 10
        if feature:
            title = feature.get("title") or ("未收录曲目 #%s" % music_id)
            difficulty_name = feature.get("difficulty_name") or (
                "宴" if is_utage else (LEVEL_NAMES[raw_level] if raw_level < len(LEVEL_NAMES) else str(raw_level)))
            level = feature.get("level")
            level_num = feature.get("level_num")
            try:
                level_num = float(level_num) if level_num is not None else None
            except (TypeError, ValueError):
                level_num = None
            chart_id = feature.get("chart_id")
            song_id = str(feature.get("song_id"))
            difficulty_index = _int(feature.get("difficulty")) - 1
            if is_utage:
                difficulty_index = 5
        else:
            title = TITLE_OVERRIDES.get(music_id, "未收录曲目 #%s" % music_id)
            difficulty_name = "宴" if is_utage else (LEVEL_NAMES[raw_level] if raw_level < len(LEVEL_NAMES) else str(raw_level))
            level = None
            level_num = None
            chart_id = None
            song_id = str(music_id)
            difficulty_index = 5 if is_utage else raw_level
        ranking = None
        if feature and not is_utage and level_num is not None:
            ranking = player.single_rating(ach, level_num)
        fc_code = _int(score.get("comboStatus"), -1)
        sync_code = _int(score.get("syncStatus"), -1)
        out.append({
            "music_id": music_id,
            "song_id": song_id,
            "chart_id": chart_id,
            "title": title,
            "difficulty": difficulty_name,
            "difficulty_index": difficulty_index,
            "raw_level": raw_level,
            "level": level,
            "level_num": level_num,
            "achievement": ach,
            "rating": ranking,
            "dx_score": score.get("deluxscoreMax"),
            "play_count": _int(score.get("playCount")),
            "combo_status": fc_code if fc_code >= 0 else 0,
            "sync_status": sync_code if sync_code >= 0 else 0,
            "fc": FC_NAMES[fc_code] if 0 <= fc_code < len(FC_NAMES) else "",
            "fs": SYNC_NAMES[sync_code] if 0 <= sync_code < len(SYNC_NAMES) else "",
            "rate": _rate_name(score.get("scoreRank"), ach),
            "score_rank": _int(score.get("scoreRank"), -1),
            "is_utage": bool(is_utage),
            "rated": bool(feature and not is_utage and ranking is not None),
            "featured": bool(feature),
        })
    return out


def totals(scores):
    """Totals that agree with the raw score rows (PC / count)."""
    total_pc = sum(max(0, _int(s.get("play_count"))) for s in scores)
    utage = sum(1 for s in scores if s.get("is_utage"))
    return {
        "score_count": len(scores),
        "total_pc": total_pc,
        "utage_count": utage,
        "rated_count": len(scores) - utage,
    }
