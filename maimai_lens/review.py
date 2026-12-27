# -*- coding: utf-8 -*-
"""PC review data: overview, activities, courses, distributions and history.

The review is derived only from the current QR extraction and its local
history snapshots.  It intentionally does not expose or read another player.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from . import history, player, progress, scores

RANK_NAMES = ["初心者", "初段", "二段", "三段", "四段", "五段", "六段",
              "七段", "八段", "九段", "十段", "皆传"]
NON_PLAY_ACTIVITY_IDS = {10, 80, 90, 140}
CST = timezone(timedelta(hours=8))
BOUNDARIES = [
    "二维码给的是当前最佳成绩、最近 15 条活动和 32 条课程记录；看不到过去每一局的成绩，也没有当时的 Rating 或 B50。",
    "「之前打的成绩」只包括历史最佳、带日期的课程记录和最近活动；更早的逐局记录补不回来。",
    "历史记录从现在开始：每次扫码绑定和每次自动/手动刷新会记一条，过去的 Rating / B50 补不回来。",
    "找不到可靠的课程名时，保留「课程记录 #ID」；找不到谱面资料时保留「未收录」标记，不猜。",
    "总达成率、总 Sync 和总 DX 分用账号当前的汇总；总达成率平均不含宴。",
    "这里不显示排名或百分位，只显示当前账号的成绩和统计。",
    "PC、FC、FS、AP 来自最近一次扫码同步；自动更新只刷新达成率、DX 和 B50，不一定是最新 PC。",
]


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _user(raw):
    return (((raw or {}).get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {}


def _rank_name(value):
    n = _int(value, -1)
    if 0 <= n < len(RANK_NAMES):
        return RANK_NAMES[n]
    return "未定级"


def course_rank_label(value):
    return _rank_name(value)


def class_rank_label(value):
    n = _int(value, 0)
    return "未定级" if n == 0 else "Class %d" % n


def course_record_name(course_id):
    """Map the standard 初段..十段 course ids only.

    Course ids ending in 004..010 are the standard grade courses (for
    example 551004 / 551010 correspond to 四段 / 十段).  Other course types
    (101.., 2xx, 3xx etc.) have no reliable local mapping and stay explicit.
    """
    n = _int(course_id, 0) % 1000
    if 1 <= n <= 10:
        return RANK_NAMES[n]
    return None


def _parse_cst(ts):
    try:
        return datetime.fromtimestamp(float(ts), tz=CST)
    except (TypeError, ValueError, OSError):
        return None


def _date_text(value):
    if not value:
        return None
    return str(value)


def _score_key(music_id, level):
    return (_int(music_id), _int(level))


def _activity_rows(raw, rows, index, score_by_key):
    activity = (((raw or {}).get("api") or {}).get("GetUserActivityApi") or {}).get("userActivity") or {}
    play_list = activity.get("playList") or []
    out = []
    filtered = 0
    for item in play_list:
        if not isinstance(item, dict):
            continue
        aid = _int(item.get("id"), -1)
        music_id = _int(item.get("param1"))
        level = _int(item.get("param2"), -1)
        if aid in NON_PLAY_ACTIVITY_IDS or music_id <= 0 or not (0 <= level <= 4):
            filtered += 1
            continue
        feature = scores.find_feature(index, music_id, level)
        is_utage = bool(feature and feature.get("difficulty_name") == "宴") or level >= 10
        title = (feature.get("title") if feature else None) or scores.TITLE_OVERRIDES.get(music_id, "未收录曲目 #%s" % music_id)
        difficulty_name = (feature.get("difficulty_name") if feature else None) or (
            "宴" if is_utage else (player.LEVEL_NAMES[level] if level < len(player.LEVEL_NAMES) else str(level))
        )
        level_text = feature.get("level") if feature else None
        current = score_by_key.get(_score_key(music_id, level))
        ts = item.get("sortNumber")
        out.append({
            "id": aid,
            "time": ts,
            "time_text": (_parse_cst(ts).strftime("%Y-%m-%d %H:%M:%S") if _parse_cst(ts) else None),
            "music_id": music_id,
            "song_id": str(feature.get("song_id")) if feature else str(music_id),
            "level": level,
            "title": title,
            "difficulty": difficulty_name,
            "level_text": level_text,
            "chart_id": feature.get("chart_id") if feature else None,
            "is_utage": bool(is_utage),
            "current": ({"achievement": current.get("achievement"),
                         "play_count": current.get("play_count"),
                         "rating": current.get("rating")} if current else None),
        })
    # Newest activity first: the API's playList is chronological ascending.
    out.sort(key=lambda row: (row.get("time") is not None, row.get("time") or 0), reverse=True)
    return out, {
        "source_count": len(play_list),
        "returned_count": len(out),
        "filtered_count": filtered,
        "note": "最近 15 条活动，不是每一局成绩；已去掉非游玩记录。",
    }


def _recent_day_rows(raw, rows, index, score_by_key):
    """All known plays from the latest play day, without song/difficulty dedupe.

    ``GetUserActivityApi.userActivity`` has two complementary lists:
    ``playList`` carries individual activity rows (music + level + time) while
    ``musicList`` carries the songs played (music + time; no level).  A player
    can have several songs today that only appear in ``musicList``.  Union
    them, take the latest day with any play, and don't cap or merge repeated
    songs / difficulties.  For musicList-only rows, use the last known played
    level for that song, otherwise its current best chart.
    """
    play_rows, _ = _activity_rows(raw, rows, index, score_by_key)
    activity = (((raw or {}).get("api") or {}).get("GetUserActivityApi") or {}).get("userActivity") or {}
    music_list = activity.get("musicList") or []

    records_by_music = defaultdict(list)
    for rec in ((raw or {}).get("api") or {}).get("GetUserMusicApi") or []:
        if isinstance(rec, dict) and _int(rec.get("musicId")) > 0:
            records_by_music[_int(rec.get("musicId"))].append(rec)

    play_by_music = defaultdict(list)
    for row in play_rows:
        play_by_music[row.get("music_id")].append(row)

    out = [dict(row, source="playList") for row in play_rows]
    seen = {(row.get("time"), row.get("music_id"), row.get("level")) for row in out}

    for item in music_list:
        if not isinstance(item, dict):
            continue
        music_id = _int(item.get("id"))
        ts = item.get("sortNumber")
        if music_id <= 0 or not ts:
            continue
        level = None
        candidates = play_by_music.get(music_id) or []
        if candidates:
            latest_play = max(candidates, key=lambda row: row.get("time") or 0)
            level = _int(latest_play.get("level"), -1)
        if level is None:
            records = records_by_music.get(music_id) or []
            if records:
                best = max(records, key=lambda rec: (_int(rec.get("achievement")), _int(rec.get("level"))))
                level = _int(best.get("level"), -1)
        if level is None or not (0 <= level <= 4):
            continue
        key = (ts, music_id, level)
        if key in seen:
            continue
        feature = scores.find_feature(index, music_id, level)
        is_utage = bool(feature and feature.get("difficulty_name") == "宴") or level >= 10
        title = (feature.get("title") if feature else None) or scores.TITLE_OVERRIDES.get(
            music_id, "未收录曲目 #%s" % music_id)
        difficulty_name = (feature.get("difficulty_name") if feature else None) or (
            "宴" if is_utage else (player.LEVEL_NAMES[level] if level < len(player.LEVEL_NAMES) else str(level)))
        current = score_by_key.get(_score_key(music_id, level))
        parsed = _parse_cst(ts)
        if not parsed:
            continue
        out.append({
            "id": None,
            "time": ts,
            "time_text": parsed.strftime("%Y-%m-%d %H:%M:%S"),
            "music_id": music_id,
            "song_id": str(feature.get("song_id")) if feature else str(music_id),
            "level": level,
            "title": title,
            "difficulty": difficulty_name,
            "level_text": feature.get("level") if feature else None,
            "chart_id": feature.get("chart_id") if feature else None,
            "is_utage": bool(is_utage),
            "current": ({"achievement": current.get("achievement"),
                         "play_count": current.get("play_count"),
                         "rating": current.get("rating")} if current else None),
            "source": "musicList",
        })
        seen.add(key)

    dated = [row for row in out if row.get("time") is not None]
    if not dated:
        return [], {
            "date": None, "date_label": None, "returned_count": 0,
            "music_list_count": 0, "play_list_count": 0,
            "note": "最近一个有游玩记录的日子还没有记录。",
        }
    latest = max(_parse_cst(row["time"]).date() for row in dated)
    today = [row for row in dated if _parse_cst(row["time"]).date() == latest]
    today.sort(key=lambda row: row.get("time") or 0, reverse=True)
    music_today = sum(1 for row in today if row.get("source") == "musicList")
    play_today = sum(1 for row in today if row.get("source") == "playList")
    return today, {
        "date": latest.isoformat(),
        "date_label": latest.strftime("%m-%d"),
        "music_list_count": music_today,
        "play_list_count": play_today,
        "returned_count": len(today),
        "note": "最近一个有游玩记录的日子；musicList + playList 合并，同歌/同难度不合并。",
    }


def _course_rows(raw):
    records = (((raw or {}).get("api") or {}).get("GetUserCourseApi") or {}).get("userCourseList") or []
    out = []
    mapped = 0
    for item in records:
        if not isinstance(item, dict):
            continue
        course_id = _int(item.get("courseId"))
        name = course_record_name(course_id)
        if name:
            mapped += 1
        out.append({
            "course_id": course_id,
            "course_name": name or ("课程记录 #%s" % course_id),
            "mapped": bool(name),
            "best_achievement": player.achievement_value(item.get("bestAchievement"))
                if item.get("bestAchievement") is not None else None,
            "best_achievement_date": _date_text(item.get("bestAchievementDate")),
            "clear_date": _date_text(item.get("clearDate")),
            "is_last_clear": bool(item.get("isLastClear")),
            "play_count": _int(item.get("playCount")),
            "last_play_date": _date_text(item.get("lastPlayDate")),
            "best_deluxscore": item.get("bestDeluxscore"),
        })
    out.sort(key=lambda row: (row.get("last_play_date") or "", row.get("best_achievement_date") or ""), reverse=True)
    return out, {
        "count": len(out),
        "mapped_count": mapped,
        "unmapped_count": len(out) - mapped,
        "note": "能确认的标准段位课程会显示段位；其他课程保留原编号。",
    }


def _favorite_rows(raw, index):
    api = ((raw or {}).get("api") or {}).get("GetUserFavoriteItemApi") or {}
    source = api.get("1") or api.get(1) or {}
    items = source.get("userFavoriteItemList") or []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        song_id = _int(item.get("id"))
        feature = scores.feature_for_song(index, song_id)
        out.append({
            "song_id": song_id,
            "order_id": item.get("orderId"),
            "title": (feature.get("title") if feature else None) or ("未收录曲目 #%s" % song_id),
            "chart_id": feature.get("chart_id") if feature else None,
        })
    other = api.get("2") or api.get(2) or {}
    return out, {
        "song_count": len(out),
        "item_count": len(other.get("userFavoriteItemList") or []),
    }


def _recommend_rows(raw, index):
    api = ((raw or {}).get("api") or {}).get("GetUserRecommendRateMusicApi") or {}
    items = api.get("userRecommendRateMusicIdList") or []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        music_id = _int(item.get("musicId"))
        level = _int(item.get("level"))
        feature = scores.find_feature(index, music_id, level)
        out.append({
            "music_id": music_id,
            "level": level,
            "title": (feature.get("title") if feature else None) or ("未收录曲目 #%s" % music_id),
            "difficulty": (feature.get("difficulty_name") if feature else None) or (
                player.LEVEL_NAMES[level] if level < len(player.LEVEL_NAMES) else str(level)),
            "level_text": feature.get("level") if feature else None,
            "chart_id": feature.get("chart_id") if feature else None,
            "average_achievement": player.achievement_value(item.get("averageAchievement"))
                if item.get("averageAchievement") is not None else None,
        })
    return out, {"count": len(out)}


def _rank_distribution(score_rows):
    counts = Counter(str(row.get("rate") or "—") for row in score_rows)
    order = list(reversed(player.RATE_NAMES))
    out = [{"rank": r, "count": counts.get(r, 0)} for r in order]
    if counts.get("—"):
        out.append({"rank": "—", "count": counts["—"]})
    return out


def _difficulty_distribution(score_rows, user):
    levels = list(player.LEVEL_NAMES)
    counts = Counter()
    pc = Counter()
    for row in score_rows:
        idx = _int(row.get("difficulty_index"), -1)
        if 0 <= idx < len(levels):
            counts[idx] += 1
        pc[idx] += max(0, _int(row.get("play_count")))
    total_fields = ["totalBasicAchievement", "totalAdvancedAchievement", "totalExpertAchievement",
                    "totalMasterAchievement", "totalReMasterAchievement"]
    out = []
    for idx, name in enumerate(levels):
        total_ach = _int(user.get(total_fields[idx]), 0)
        count = counts[idx]
        out.append({
            "difficulty": name,
            "count": count,
            "pc": pc[idx],
            "total_achievement": total_ach / 10000.0,
            "average_achievement": (total_ach / count / 10000.0) if count else None,
        })
    # Utage scores are kept in all-scores/PC totals but have no rating/achievement aggregate.
    out.append({
        "difficulty": "宴",
        "count": sum(1 for row in score_rows if row.get("is_utage")),
        "pc": sum(max(0, _int(row.get("play_count"))) for row in score_rows if row.get("is_utage")),
        "total_achievement": None,
        "average_achievement": None,
        "excluded_from_rating": True,
    })
    return out


def _level_distribution(score_rows):
    buckets = defaultdict(lambda: {"count": 0, "pc": 0, "achievement_sum": 0.0, "achievement_count": 0})
    for row in score_rows:
        lv = row.get("level_num")
        if lv is None:
            key = "unknown"
        else:
            key = str(max(0, int(float(lv))))
        b = buckets[key]
        b["count"] += 1
        b["pc"] += max(0, _int(row.get("play_count")))
        if not row.get("is_utage"):
            b["achievement_sum"] += float(row.get("achievement") or 0.0)
            b["achievement_count"] += 1
    out = []
    for key in sorted((k for k in buckets if k != "unknown"), key=lambda v: int(v)):
        b = buckets[key]
        out.append({
            "level": key,
            "count": b["count"],
            "pc": b["pc"],
            "average_achievement": (b["achievement_sum"] / b["achievement_count"]) if b["achievement_count"] else None,
        })
    if "unknown" in buckets:
        b = buckets["unknown"]
        out.append({"level": "未收录", "count": b["count"], "pc": b["pc"], "average_achievement": None})
    return out


def _combo_distribution(score_rows):
    # Shared with the scores/tables FC/AP statistics so the two pages cannot
    # drift apart.
    return progress.combo_distribution(score_rows)


def _sync_distribution(score_rows):
    return progress.sync_distribution(score_rows)


def build_review(raw, rows, uid=None, data_dir=None):
    """Build the complete PC review payload for one bound player."""
    raw = raw or {}
    user = _user(raw)
    index = scores.index_features(rows)
    score_rows = scores.build_scores(raw, rows, feature_index=index)
    score_by_key = {_score_key(row.get("music_id"), row.get("raw_level")): row for row in score_rows}
    totals = scores.totals(score_rows)

    counts_by_level = Counter(_int(row.get("raw_level")) for row in score_rows if not row.get("is_utage"))
    rated_count = sum(counts_by_level[i] for i in range(5))
    total_ach = _int(user.get("totalAchievement"), 0)
    total_average = (total_ach / rated_count / 10000.0) if rated_count else None

    difficulty_distribution = _difficulty_distribution(score_rows, user)
    level_distribution = _level_distribution(score_rows)
    rank_distribution = _rank_distribution(score_rows)
    combo_distribution = _combo_distribution(score_rows)
    sync_distribution = _sync_distribution(score_rows)
    top_played = sorted(
        (row for row in score_rows if row.get("play_count", 0) > 0),
        key=lambda row: (row.get("play_count") or 0, row.get("achievement") or 0),
        reverse=True,
    )[:10]
    activities, activity_meta = _activity_rows(raw, rows, index, score_by_key)
    today_activities, today_meta = _recent_day_rows(raw, rows, index, score_by_key)
    courses, course_meta = _course_rows(raw)
    favorites, favorite_meta = _favorite_rows(raw, index)
    recommendations, recommendation_meta = _recommend_rows(raw, index)
    history_entries = history.load_history(uid if uid is not None else raw.get("user_id"), data_dir)
    history_recent = history_entries[-30:]

    return {
        "ok": True,
        "user_id": str(uid if uid is not None else raw.get("user_id") or ""),
        "user_name": user.get("userName"),
        "summary": {
            "rating": user.get("playerRating"),
            "highest_rating": user.get("highestRating"),
            "b35": user.get("playerOldRating"),
            "b15": user.get("playerNewRating"),
            "course_rank": user.get("courseRank"),
            "course_rank_name": course_rank_label(user.get("courseRank")),
            "class_rank": user.get("classRank"),
            "class_rank_name": class_rank_label(user.get("classRank")),
            "score_count": totals["score_count"],
            "rated_count": rated_count,
            "utage_count": totals["utage_count"],
            "total_pc": totals["total_pc"],
            "total_sync": user.get("totalSync"),
            "total_dx": user.get("totalDeluxscore"),
            "total_achievement": total_ach,
            "total_achievement_average": total_average,
            "first_play_date": user.get("firstPlayDate"),
            "last_play_date": user.get("lastPlayDate"),
            "last_login_date": user.get("lastLoginDate"),
            "last_region_name": user.get("lastRegionName"),
        },
        "difficulty_distribution": difficulty_distribution,
        "level_distribution": level_distribution,
        "rank_distribution": rank_distribution,
        "combo_distribution": combo_distribution,
        "sync_distribution": sync_distribution,
        "top_played": top_played,
        "activities": activities,
        "activity_meta": activity_meta,
        "today_activities": today_activities,
        "today_meta": today_meta,
        "courses": courses,
        "course_meta": course_meta,
        "favorites": favorites,
        "favorite_meta": favorite_meta,
        "recommendations": recommendations,
        "recommendation_meta": recommendation_meta,
        "history": history_recent,
        "history_count": len(history_entries),
        "boundaries": BOUNDARIES,
    }
