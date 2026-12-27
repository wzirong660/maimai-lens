# -*- coding: utf-8 -*-
"""Completion tables and FC/AP statistics for the currently bound player.

Completion is based on the CN feature library:
    complete   = has a score and achievement >= 80
    incomplete = has a score and achievement < 80
    unplayed   = no score
Utage is a separate population (not in the CN feature library); scores outside
the CN library (other regions / unknown region / feature-missing songs) are
reported explicitly rather than folded into the denominator.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from . import scores

CLEAR_THRESHOLD = 80.0
FC_LABELS = ("FC", "FC+", "AP", "AP+")
SYNC_LABELS = ("FS", "FS+", "FDX", "FDX+", "SYNC")
STATUS_LABELS = {"complete": "完成", "incomplete": "未完成", "unplayed": "未游玩"}
RANK_LABELS = ("SSS+", "SSS")


def label_counts(score_rows, labels, field):
    counts = Counter(_int((row or {}).get(field + "_code"), -1) for row in score_rows if row)
    names = {"FC": ("fc_code", 1), "FC+": ("fc_code", 2), "AP": ("fc_code", 3), "AP+": ("fc_code", 4),
             "FS": ("sync_code", 1), "FS+": ("sync_code", 2), "FDX": ("sync_code", 3),
             "FDX+": ("sync_code", 4), "SYNC": ("sync_code", 5)}
    # The score rows expose labels; use those where present so this matches
    # review's FC/FS/AP distribution exactly.
    out = {}
    for label in labels:
        out[label] = sum(1 for row in score_rows if (row or {}).get(field) == label)
    return out


def combo_counts(score_rows):
    return {label: sum(1 for row in score_rows if (row or {}).get("fc") == label) for label in FC_LABELS}


def sync_counts(score_rows):
    return {label: sum(1 for row in score_rows if (row or {}).get("fs") == label) for label in SYNC_LABELS}


def combo_distribution(score_rows):
    counts = combo_counts(score_rows)
    return [{"label": label, "count": counts.get(label, 0)} for label in FC_LABELS]


def sync_distribution(score_rows):
    counts = sync_counts(score_rows)
    return [{"label": label, "count": counts.get(label, 0)} for label in SYNC_LABELS]


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _status(achievement):
    return "complete" if achievement >= CLEAR_THRESHOLD else "incomplete"


def _score_fields(score):
    if not score:
        return {"achievement": None, "rating": None, "dx_score": None, "play_count": None,
                "fc": "", "fs": "", "rate": "", "play_count": 0}
    return {
        "achievement": score.get("achievement"), "rating": score.get("rating"),
        "dx_score": score.get("dx_score"), "play_count": score.get("play_count"),
        "fc": score.get("fc") or "", "fs": score.get("fs") or "",
        "rate": score.get("rate") or "",
    }


def _bucket():
    return {"total": 0, "scored": 0, "complete": 0, "incomplete": 0, "unplayed": 0,
            "fc": {label: 0 for label in FC_LABELS},
            "fs": {label: 0 for label in SYNC_LABELS}}


def _add(bucket, score):
    bucket["total"] += 1
    if score:
        bucket["scored"] += 1
        bucket[_status(score.get("achievement") or 0.0)] += 1
        label = score.get("fc") or ""
        if label in bucket["fc"]:
            bucket["fc"][label] += 1
        label = score.get("fs") or ""
        if label in bucket["fs"]:
            bucket["fs"][label] += 1
    else:
        bucket["unplayed"] += 1


def build(rows, raw, catalog=None, aliases=None):
    """Return the full progress summary and the CN table rows."""
    from . import chartsearch
    catalog = catalog if catalog is not None else chartsearch.load_catalog(rows)
    by_chart = {str(r.get("chart_id")): r for r in catalog if r.get("kind") == "chart"}
    score_rows = scores.build_scores(raw, rows)
    cn_all = [r for r in rows if "cn" in (r.get("regions") or []) and r.get("difficulty_name") != "宴"]
    cn_rows = []
    seen_cn = set()
    for row in cn_all:
        key = str(row.get("chart_id") or "")
        if key and key in seen_cn:
            continue
        if key:
            seen_cn.add(key)
        cn_rows.append(row)
    cn_by_id = {str(r.get("chart_id")): r for r in cn_rows}
    score_by_chart = {str(s.get("chart_id")): s for s in score_rows if s.get("chart_id")}
    # Raw score coverage, mutually exclusive.
    coverage = Counter()
    coverage["raw_scores"] = len(score_rows)
    for score in score_rows:
        if score.get("is_utage"):
            coverage["utage"] += 1
        elif not score.get("featured"):
            coverage["missing_features"] += 1
        elif score.get("chart_id") in cn_by_id:
            coverage["cn_matched"] += 1
        else:
            chart = next((r for r in rows if str(r.get("chart_id")) == str(score.get("chart_id"))), None)
            regions = (chart or {}).get("regions") or []
            coverage["other_region" if regions else "unknown_region"] += 1

    status_counts = Counter()
    by_difficulty = defaultdict(_bucket)
    by_level = defaultdict(_bucket)
    by_status = {"complete": _bucket(), "incomplete": _bucket(), "unplayed": _bucket()}
    table = []
    for row in cn_rows:
        chart_id = str(row.get("chart_id"))
        score = score_by_chart.get(chart_id)
        if score:
            status = _status(score.get("achievement") or 0.0)
        else:
            status = "unplayed"
        status_counts[status] += 1
        _add(by_status[status], score)
        _add(by_difficulty[row.get("difficulty_name") or "未收录"], score)
        lv = row.get("level_num")
        level_key = str(max(0, int(float(lv)))) if lv is not None else "未收录"
        _add(by_level[level_key], score)
        meta = by_chart.get(chart_id, {})
        table.append({
            "index": meta.get("index"),
            "chart_id": row.get("chart_id"),
            "song_id": str(row.get("song_id") or ""),
            "title": row.get("title") or "",
            "artist": meta.get("artist") or "",
            "category": meta.get("category") or "",
            "charter": meta.get("charter") or "",
            "version": meta.get("version") or "",
            "difficulty": row.get("difficulty"),
            "difficulty_name": row.get("difficulty_name") or "",
            "level": row.get("level") or "",
            "level_num": row.get("level_num"),
            "stats_missing": bool(meta.get("stats_missing")),
            "status": status,
            "score": _score_fields(score),
            "aliases": list(meta.get("aliases") or []),
        })
    # All-score FC/AP counts intentionally include every raw score row; this is
    # the same population as review's combo/sync distributions.
    fc_all = combo_counts(score_rows)
    fs_all = sync_counts(score_rows)
    cn_score_rows = [s for s in score_rows if s.get("chart_id") in cn_by_id and not s.get("is_utage")]
    utage_score_rows = [s for s in score_rows if s.get("is_utage")]
    fc_cn = combo_counts(cn_score_rows)
    fs_cn = sync_counts(cn_score_rows)
    fc_utage = combo_counts(utage_score_rows)
    fs_utage = sync_counts(utage_score_rows)
    rank_all = Counter(str(s.get("rate") or "") for s in score_rows)
    rank_cn = Counter(str(s.get("rate") or "") for s in cn_score_rows)
    return {
        "definitions": {
            "clear_threshold": CLEAR_THRESHOLD,
            "complete": "当前绑定账号有成绩且达成率 >= 80%",
            "incomplete": "当前绑定账号有成绩且达成率 < 80%",
            "unplayed": "当前绑定账号没有成绩",
            "fc": list(FC_LABELS),
            "sync": list(SYNC_LABELS),
            "utage": "宴不计入 CN 谱面分母，单独统计",
        },
        "coverage": {
            "cn_library": len(cn_rows),
            "cn_rows": len(cn_all),
            "duplicate_chart_ids_ignored": len(cn_all) - len(cn_rows),
            "complete": status_counts.get("complete", 0),
            "incomplete": status_counts.get("incomplete", 0),
            "unplayed": status_counts.get("unplayed", 0),
            "raw_scores": len(score_rows),
            "utage": coverage.get("utage", 0),
            "missing_features": coverage.get("missing_features", 0),
            "other_region": coverage.get("other_region", 0),
            "unknown_region": coverage.get("unknown_region", 0),
            "cn_matched": coverage.get("cn_matched", 0),
            "stats_missing": sum(1 for r in table if r["stats_missing"]),
        },
        "fc": {
            "all": fc_all, "cn": fc_cn, "utage": fc_utage,
            "utage_in_all": True,
            "by_difficulty": by_difficulty,
            "by_level": by_level,
            "by_status": by_status,
        },
        "sync": {"all": fs_all, "cn": fs_cn, "utage": fs_utage},
        "ranks": {"all": dict(rank_all), "cn": dict(rank_cn),
                  "sss_plus": {"all": rank_all.get("SSS+", 0), "cn": rank_cn.get("SSS+", 0)},
                  "sss": {"all": rank_all.get("SSS", 0), "cn": rank_cn.get("SSS", 0)}},
    }, table


def _level_group(row):
    lv = row.get("level_num")
    return str(max(0, int(float(lv)))) if lv is not None else "未收录"


def table(rows, raw, *, status="all", q="", difficulty="", level_min=None, level_max=None,
          combo="", sync="", rank="", page=1, page_size=40, catalog=None) -> dict:
    summary, full = build(rows, raw, catalog=catalog)
    q_text = str(q or "").strip().lower()
    level_min = None if level_min in (None, "") else float(level_min)
    level_max = None if level_max in (None, "") else float(level_max)
    if level_min is not None and level_max is not None and level_min > level_max:
        raise ValueError("等级下限不能大于上限")
    out = []
    for row in full:
        if status and status != "all" and row.get("status") != status:
            continue
        if difficulty and row.get("difficulty_name") != difficulty:
            continue
        if q_text:
            hay = [row.get("title"), row.get("song_id"), row.get("chart_id")] + list(row.get("aliases") or [])
            if q_text not in "\n".join(str(v or "") for v in hay).lower():
                continue
        if level_min is not None or level_max is not None:
            lv = row.get("level_num")
            if lv is None:
                continue
            if level_min is not None and float(lv) < level_min:
                continue
            if level_max is not None and float(lv) > level_max:
                continue
        score = row.get("score") or {}
        if combo:
            if not score or not combo_match(score, combo):
                continue
        if sync:
            if not score or not sync_match(score, sync):
                continue
        if rank:
            if not score or not rank_match(score, rank):
                continue
        out.append(row)
    out.sort(key=lambda r: (-(float(r.get("level_num")) if r.get("level_num") is not None else -1),
                            str(r.get("difficulty_name") or ""), str(r.get("title") or "")))
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 40)))
    total = len(out)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    return {
        "ok": True, "total": total, "page": page, "page_size": page_size, "pages": pages,
        "items": out[start:start + page_size],
        "summary": summary,
    }


def _combo_code(score):
    return {"FC": 1, "FC+": 2, "AP": 3, "AP+": 4}.get(score.get("fc") or "", 0)


def _sync_code(score):
    return {"FS": 1, "FS+": 2, "FDX": 3, "FDX+": 4, "SYNC": 5}.get(score.get("fs") or "", 0)


def combo_match(score, filter_value):
    code = _combo_code(score)
    if filter_value in ("FC", "FC+", "AP", "AP+"):
        return code == {"FC": 1, "FC+": 2, "AP": 3, "AP+": 4}[filter_value]
    if filter_value == "fc":
        return code >= 1
    if filter_value == "ap":
        return code >= 3
    return False


def sync_match(score, filter_value):
    code = _sync_code(score)
    if filter_value in ("FS", "FS+", "FDX", "FDX+", "SYNC"):
        return code == {"FS": 1, "FS+": 2, "FDX": 3, "FDX+": 4, "SYNC": 5}[filter_value]
    if filter_value == "fs":
        return code >= 1
    if filter_value == "fdx":
        return code >= 3
    if filter_value == "sync":
        return code == 5
    return False


def rank_match(score, filter_value):
    rate = str(score.get("rate") or "")
    if filter_value == "SSS+":
        return rate == "SSS+"
    if filter_value == "SSS":
        return rate == "SSS"
    return False
