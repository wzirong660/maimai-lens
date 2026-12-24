# -*- coding: utf-8 -*-
"""Player ability, B50 evaluation, score-gain advice and purple chains.

The numbers here extend the offline poster scripts that used the 水鱼 population
chart stats to answer "how do I compare with players of the same chart?".

Everything is computed from data already present in a QR extraction:

* ``GetUserMusicApi`` - every chart the player has played, with PC.
* ``GetUserRatingApi`` - the official B35 / B15 lists, used for the floors and
  for deciding whether a chart is currently in the ranking.
* ``chart_stats.json`` - population average achievement per chart.

The module is deliberately side-effect free except for reading files passed in
by the caller.  The web server caches the feature rows and chart stats.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict

from .taxonomy import FINE_GROUP_BY_TAG, GROUP_ORDER

# Numeric rom versions >= 25500 are B15 (PRiSM PLUS / CiRCLE).  The feature
# builder stores human-readable versions instead, so map them explicitly.  We
# also learn extra labels from the player's own B15 list, which keeps this
# working when a new version is added without a code change.
CURRENT_B15_VERSIONS = ("maimai DX PRiSM PLUS", "maimai DX CiRCLE")

# Same thresholds and order as the poster scripts.
RATING_THRESHOLDS = (94.0, 95.0, 96.0, 97.0, 98.0, 99.0, 99.5, 100.0, 100.5)
RATE_LABELS = (
    (100.5, "SSS+"), (100.0, "SSS"), (99.5, "SS+"), (99.0, "SS"),
    (98.0, "S+"), (97.0, "S"), (96.0, "AAA"), (95.0, "AA"), (94.0, "A"),
)

# The poster merged 体能 into a single 耐力 axis built from these tags.
STAMINA_TAGS = ("峰值密度", "持续时间", "长条耐力")
ABILITY_GROUPS = ["交互", "楼梯", "双押", "滑键", "触摸", "节奏", "耐力", "手"]
# Display-only labels.  Data keys and calculations deliberately keep the
# original "手" key; the page/image label is "手序" so the term is clearer.
GROUP_LABELS = {"手": "手序"}


def group_label(name) -> str:
    return GROUP_LABELS.get(str(name), str(name))


def _norm_title(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "").lower().strip()
    text = re.sub(r"\[(dx|sd|宴)\]$", "", text).strip()
    return re.sub(r"\s+", " ", text)


def rate_label(achievement: float) -> str:
    for threshold, label in RATE_LABELS:
        if achievement >= threshold:
            return label
    return "B"


def _chart_stats_entry(chart_stats, chart):
    if not chart_stats:
        return None
    arr = chart_stats.get(str(chart["song_id"]))
    if not arr:
        return None
    difficulty = int(chart["difficulty"])
    if difficulty < 1 or difficulty > len(arr):
        return None
    entry = arr[difficulty - 1]
    return entry if entry and entry.get("avg") else None


def current_b15_versions(raw: dict, rows) -> set[str]:
    """Feature version labels that count as the current B15 window."""
    versions = set(CURRENT_B15_VERSIONS)
    api = (raw or {}).get("api") or {}
    rating_api = (api.get("GetUserRatingApi") or {}).get("userRating") or {}
    index = {(str(f["song_id"]), int(f["difficulty"])): f for f in rows}
    for entry in rating_api.get("newRatingList") or []:
        chart = index.get((str(entry.get("musicId")), int(entry.get("level", 0)) + 1))
        version = (chart or {}).get("version")
        if version:
            versions.add(version)
    return versions


def ability_summary(records, chart_stats, min_ach: float = 0.0, min_weight: float = 3.0) -> dict:
    """Weighted achievement residual per fine tag and per coarse group.

    ``records`` are matched records from :func:`maimai_lens.b50.match` (each
    carries ``chart``).  ``matched`` in the result counts only records that
    have a population average and pass ``min_ach``; it is not the number of
    feature-matched charts.  For every such chart we take
    ``achievement - population average`` and weight it by each tag's strength.
    Positive group scores mean the player is above the population average on
    the charts they play in that group.
    """
    accum = defaultdict(lambda: [0.0, 0.0])
    matched = 0
    for record in records:
        achievement = float(record["achievement"])
        if achievement < min_ach:
            continue
        chart = record["chart"]
        entry = _chart_stats_entry(chart_stats, chart)
        if entry is None:
            continue
        matched += 1
        residual = achievement - float(entry["avg"])
        for tag, value in (chart.get("fine_tags") or {}).items():
            if value <= 0.05:
                continue
            accum[tag][0] += float(value) * residual
            accum[tag][1] += float(value)

    tag_table = {
        tag: [total / weight, weight]
        for tag, (total, weight) in accum.items()
        if weight > min_weight
    }

    groups: dict[str, float] = {}
    group_weight: dict[str, float] = {}
    for group in GROUP_ORDER:
        if group == "体能":
            continue
        values = [
            (tag_table[tag][0], tag_table[tag][1])
            for tag in tag_table
            if FINE_GROUP_BY_TAG.get(tag) == group
        ]
        if values:
            weight_sum = sum(weight for _, weight in values)
            groups[group] = sum(value * weight for value, weight in values) / weight_sum
            group_weight[group] = weight_sum
    stamina = [(tag_table[tag][0], tag_table[tag][1]) for tag in STAMINA_TAGS if tag in tag_table]
    if stamina:
        weight_sum = sum(weight for _, weight in stamina)
        groups["耐力"] = sum(value * weight for value, weight in stamina) / weight_sum
        group_weight["耐力"] = weight_sum

    ordered_groups = {name: groups[name] for name in ABILITY_GROUPS if name in groups}
    tags = [
        {
            "tag": tag,
            "res": round(value, 3),
            "weight": round(weight, 1),
            "group": FINE_GROUP_BY_TAG.get(tag, ""),
        }
        for tag, (value, weight) in tag_table.items()
    ]
    tags.sort(key=lambda item: item["res"])
    return {
        "matched": matched,
        "groups": ordered_groups,
        "group_weights": group_weight,
        "tags": tags,
    }


def tag_residual_table(records, chart_stats, min_weight: float = 3.0,
                       min_samples: int = 5) -> dict:
    """Fine-tag table for the analysis page.

    Each row keeps the ability-page residual (relative to the population
    average), plus the raw weighted average, weight and number of charts that
    actually contain the tag.  Tags with fewer than ``min_samples`` charts are
    counted as low-sample and are not ranked.
    """
    from . import b50 as b50_module

    summary = ability_summary(records, chart_stats, min_weight=min_weight)
    raw = {
        tag: (avg, weight)
        for tag, avg, weight in b50_module.weak_tag_table(records, min_weight=0.0)
    }
    counts = defaultdict(int)
    for record in records:
        for tag, value in (record["chart"].get("fine_tags") or {}).items():
            if value > 0.05:
                counts[tag] += 1

    rows = []
    low_sample = 0
    for item in summary["tags"]:
        tag = item["tag"]
        count = counts.get(tag, 0)
        if count < min_samples:
            low_sample += 1
            continue
        avg, _raw_weight = raw.get(tag, (None, 0.0))
        rows.append({
            "tag": tag,
            "res": item["res"],
            "avg": avg,
            "weight": item["weight"],
            "count": count,
        })
    rows.sort(key=lambda row: row["res"])
    return {"rows": rows, "low_sample": low_sample, "min_samples": min_samples}


def b50_evaluation(b50: dict) -> dict:
    """Compact B50 statistics used by the evaluation card."""
    entries = []
    for bucket in ("b35", "b15"):
        for entry in b50.get(bucket) or []:
            if entry.get("level_value") is None or entry.get("achievements") is None:
                continue
            item = dict(entry)
            item["bucket"] = bucket
            item["rate"] = rate_label(float(entry["achievements"]))
            entries.append(item)
    if not entries:
        return {
            "count": 0,
            "rates": {},
            "avg_ach": None,
            "avg_ds": None,
            "avg_rating": None,
            "b35_avg_rating": None,
            "b15_avg_rating": None,
            "high_144": 0,
            "high_145": 0,
            "ssplus": [],
        }

    def avg(values):
        values = [v for v in values if v is not None]
        return sum(values) / len(values) if values else None

    rate_counts = defaultdict(int)
    for entry in entries:
        rate_counts[entry["rate"]] += 1

    def bucket_avg(bucket):
        rows = [e for e in entries if e["bucket"] == bucket]
        return avg([e.get("dx_rating") for e in rows])

    ssplus = sorted(
        [e for e in entries if e["rate"] == "SS+"],
        key=lambda e: (-float(e["achievements"])),
    )
    return {
        "count": len(entries),
        "rates": dict(rate_counts),
        "avg_ach": avg([float(e["achievements"]) for e in entries]),
        "avg_ds": avg([float(e["level_value"]) for e in entries]),
        "avg_rating": avg([e.get("dx_rating") for e in entries]),
        "b35_avg_rating": bucket_avg("b35"),
        "b15_avg_rating": bucket_avg("b15"),
        "b35_count": sum(1 for e in entries if e["bucket"] == "b35"),
        "b15_count": sum(1 for e in entries if e["bucket"] == "b15"),
        "high_144": sum(1 for e in entries if float(e["level_value"]) >= 14.4),
        "high_145": sum(1 for e in entries if float(e["level_value"]) >= 14.5),
        "ssplus": [
            {
                "title": e.get("title"),
                "difficulty_name": e.get("level_index"),
                "level": e.get("level_value"),
                "ach": e.get("achievements"),
                "bucket": e["bucket"],
            }
            for e in ssplus
        ],
    }


def _rating_floor(entries, rows, player_module) -> float:
    index = {(str(r["song_id"]), int(r["difficulty"])): r for r in rows}
    ratings = []
    for entry in entries or []:
        chart = index.get((str(entry.get("musicId")), int(entry.get("level", 0)) + 1))
        if chart is None or chart.get("level_num") is None:
            continue
        ratings.append(
            player_module.single_rating(
                player_module.achievement_value(entry["achievement"]),
                float(chart["level_num"]),
            )
        )
    return float(min(ratings)) if ratings else 0.0


def scores_for_recommendations(raw: dict) -> dict:
    """Index played scores by (musicId, level) for the chain views."""
    api = (raw or {}).get("api") or {}
    scores = api.get("GetUserMusicApi") or []
    return {
        (int(score.get("musicId")), int(score.get("level", 0))): {
            "ach": (float(score["achievement"]) / 10000.0
                    if float(score.get("achievement") or 0) > 200
                    else float(score.get("achievement") or 0)),
            "pc": int(score.get("playCount") or 0),
        }
        for score in scores
    }


def rating_recommendations(raw: dict, rows, records, limit: int = 120) -> list[dict]:
    """Charts whose *next* rating threshold would gain rating.

    Mirrors the old poster logic: only the next threshold is considered, charts
    already in B35/B15 gain the difference, others must beat the current floor
    of their bucket.  The result is sorted by the gain so the first rows are
    the most direct points.
    """
    from . import player

    api = (raw or {}).get("api") or {}
    rating_api = (api.get("GetUserRatingApi") or {}).get("userRating") or {}
    old_list = rating_api.get("ratingList") or []
    new_list = rating_api.get("newRatingList") or []
    old_keys = {(int(e.get("musicId")), int(e.get("level", 0))) for e in old_list}
    new_keys = {(int(e.get("musicId")), int(e.get("level", 0))) for e in new_list}
    floor35 = _rating_floor(old_list, rows, player)
    floor15 = _rating_floor(new_list, rows, player)
    current_versions = current_b15_versions(raw, rows)

    recs = []
    for record in records:
        chart = record.get("chart") or {}
        if chart.get("level_num") is None:
            continue
        achievement = float(record["achievement"])
        next_step = next((t for t in RATING_THRESHOLDS if t > achievement), None)
        if next_step is None:
            continue
        key = (int(record["song_id"]), int(record["difficulty"]) - 1)
        bucket = "b15" if chart.get("version") in current_versions else "b35"
        in_b50 = key in (new_keys if bucket == "b15" else old_keys)
        new_rating = player.single_rating(next_step, float(chart["level_num"]))
        current_rating = player.single_rating(achievement, float(chart["level_num"]))
        floor = floor15 if bucket == "b15" else floor35
        if in_b50:
            gain = new_rating - current_rating
        else:
            gain = max(0.0, new_rating - floor)
        if gain <= 0:
            continue
        recs.append({
            "title": chart.get("title"),
            "difficulty": chart.get("difficulty_name"),
            "difficulty_name": chart.get("difficulty_name"),
            "chart_id": chart.get("chart_id"),
            "song_id": chart.get("song_id"),
            "ds": float(chart["level_num"]),
            "level_num": float(chart["level_num"]),
            "ach": round(achievement, 4),
            "next": next_step,
            "cur": current_rating,
            "new": new_rating,
            "gain": round(gain, 2),
            "bucket": bucket,
            "inb": in_b50,
            "pc": int(record.get("play_count") or 0),
            "version": chart.get("version"),
            "regions": list(chart.get("regions") or []),
        })
    recs.sort(key=lambda r: (-r["gain"], r["next"] - r["ach"], -r["ds"], r["chart_id"] or ""))
    return recs[:limit]


def ability_report(raw: dict, rows, chart_stats, min_ach: float = 0.0, limit: int = 120) -> dict:
    """Everything the ability page needs except the purple chains."""
    from . import b50 as b50_module
    from . import player

    raw_scores = ((raw.get("api") or {}).get("GetUserMusicApi")) or []
    records = b50_module.match(b50_module.normalize_scores(raw_scores), list(rows))
    summary = ability_summary(records, chart_stats, min_ach=min_ach)
    total_scores = len(raw_scores)
    feature_matched = len(records)
    unmatched_chart = max(0, total_scores - feature_matched)
    with_stats = [record for record in records
                  if _chart_stats_entry(chart_stats, record["chart"]) is not None]
    missing_chart_stats = feature_matched - len(with_stats)
    below_min_ach = sum(
        1 for record in with_stats
        if float(record["achievement"]) < min_ach
    )
    stat_matched = summary["matched"]
    profile = player.build_b50(raw, rows)
    evaluation = b50_evaluation(profile)
    recommendations = rating_recommendations(raw, rows, records, limit=limit)
    weak = [item for item in summary["tags"] if item["res"] < 0][:10]
    strong = sorted(
        [item for item in summary["tags"] if item["res"] > 0],
        key=lambda item: -item["res"],
    )[:10]
    return {
        "ok": True,
        # ``count``/``matched`` are kept for older clients.  New callers should
        # use the explicit coverage fields below: ``feature_matched`` means
        # b50.match found a feature row; ``stat_matched`` means a population
        # average existed and the score passed min_ach.
        "count": feature_matched,
        "total_scores": total_scores,
        "feature_matched": feature_matched,
        "stat_matched": stat_matched,
        "unmatched_chart": unmatched_chart,
        "missing_chart_stats": missing_chart_stats,
        "below_min_ach": below_min_ach,
        "excluded_total": total_scores - stat_matched,
        "matched": stat_matched,
        "groups": summary["groups"],
        "group_weights": summary["group_weights"],
        "weak_tags": weak,
        "strong_tags": strong,
        "b50": evaluation,
        "rating": profile.get("rating"),
        "rating_b35": profile.get("rating_b35"),
        "rating_b15": profile.get("rating_b15"),
        "recommendations": recommendations,
        "min_ach": min_ach,
    }


def chain_floor_from_b50(evaluation: dict, default: float = 11.0) -> float:
    """A chain bottom one level under the average B50 difficulty."""
    avg_ds = evaluation.get("avg_ds")
    if not avg_ds:
        return default
    return max(9.0, math.floor((float(avg_ds) - 1.0) * 2) / 2)


def purple_chains(
    raw: dict,
    rows,
    recommendations: list[dict],
    floor: float | None = None,
    count: int = 4,
    max_drop: float = 0.8,
    max_steps: int = 12,
    evaluation: dict | None = None,
) -> dict:
    """Greedy practice chains towards the most rewarding Master charts.

    The greedy module walks down from the target picking the most similar chart
    at a lower level; the chain is reversed so the UI shows easy -> target.
    """
    from . import greedy

    # 宴 charts are event-only and never enter the rating; keep them out of
    # practice chains as well.
    rows = [r for r in rows if "宴" not in (r.get("difficulty_name") or "")]
    if floor is None:
        floor = chain_floor_from_b50(evaluation or {})
    index = {r["chart_id"]: r for r in rows}
    score_index = scores_for_recommendations(raw)
    targets = []
    seen = set()
    for rec in recommendations:
        if rec.get("difficulty_name") != "Master":
            continue
        chart_id = rec.get("chart_id")
        if not chart_id or chart_id in seen or chart_id not in index:
            continue
        seen.add(chart_id)
        targets.append((rec, index[chart_id]))
        if len(targets) >= count:
            break

    chains = []
    for rec, target in targets:
        steps = greedy.greedy_chain(
            target, rows, floor=float(floor), max_drop=float(max_drop),
            max_steps=int(max_steps),
        )
        converted = []
        for step in steps:
            key = (int(step["song_id"]), int(step["difficulty"]) - 1)
            played = score_index.get(key) or {}
            converted.append({
                "chart_id": step.get("chart_id"),
                "song_id": step.get("song_id"),
                "title": step.get("title"),
                "difficulty_name": step.get("difficulty_name"),
                "level_num": step.get("level_num"),
                "ach": round(played["ach"], 4) if "ach" in played else None,
                "pc": played.get("pc"),
                "is_target": step["chart_id"] == target["chart_id"],
                "regions": list(step.get("regions") or []),
            })
        chains.append({
            "title": target.get("title"),
            "difficulty_name": target.get("difficulty_name"),
            "level_num": target.get("level_num"),
            "chart_id": target.get("chart_id"),
            "song_id": target.get("song_id"),
            "ach": rec.get("ach"),
            "pc": rec.get("pc"),
            "gain": rec.get("gain"),
            "next": rec.get("next"),
            "bucket": rec.get("bucket"),
            "inb": rec.get("inb"),
            "steps": converted,
            "floor": float(floor),
            "regions": list(target.get("regions") or []),
        })
    return {"floor": float(floor), "targets": chains}
