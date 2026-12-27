# -*- coding: utf-8 -*-
"""Explainable "random push" recommendation (CN pool, ability + rating gate).

The old QQ/web random only picked a <100.5% chart from the current B50.  This
module instead evaluates the whole CN chart pool (played and unplayed), aligns
each chart with the player's existing ability groups / fine-tag residuals and
requires a real rating gain.  It is read-only and never writes B50 data.

Definitions (also returned in ``definition``):

* Candidate: CN-available, non-utage chart.  Played scores come from the current
  raw data; unplayed charts are allowed only when ``chart_stats`` can estimate a
  score.
* Strength: weighted fine-tag residual + ability-group residual from
  :func:`maimai_lens.ability.ability_summary`; the score is the chart's expected
  residual minus the player's overall residual mean.
* Eat points: current achievement < 100.5%, and the expected next-threshold
  single rating must strictly beat the current rating (B50 inside) or the
  corresponding B35/B15 floor (B50 outside).  Unplayed charts use an explicitly
  marked estimate and must clear that floor too.
* No qualified candidate -> no recommendation.  There is no fallback to a
  100.5%+ chart or to a low-quality random chart.
"""
from __future__ import annotations

import math
import random

from . import ability, b50, player, regions
from .taxonomy import FINE_GROUP_BY_TAG

MODE_WEIGHTS = {"b50": 0.35, "played_out": 0.40, "unplayed": 0.25}
MODE_LABELS = {"b50": "B50 内", "played_out": "B50 外", "unplayed": "未游玩"}
MODE_ORDER = ("b50", "played_out", "unplayed")
TIER_SIZE = 12
STRONG_VALUE_MIN = 0.25
WEAK_VALUE_MIN = 0.25
MIN_STRENGTH = -0.35
MIN_WEAK_PENALTY = -0.45
ESTIMATE_B50_WEIGHT = 0.75


class RecommendError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _chart_stats_entry(chart_stats, chart):
    if not chart_stats:
        return None
    arr = chart_stats.get(str(chart.get("song_id")))
    if not arr:
        return None
    difficulty = int(chart.get("difficulty") or 0)
    if difficulty < 1 or difficulty > len(arr):
        return None
    entry = arr[difficulty - 1]
    return entry if entry and entry.get("avg") is not None else None


def _ensure_regions(rows):
    if any("regions" not in row for row in rows):
        regions.annotate_rows(rows)
    return rows


def _average(values):
    values = [float(v) for v in values if v is not None]
    return sum(values) / len(values) if values else 0.0


def _min_rating(entries):
    values = [entry.get("dx_rating") for entry in entries
              if entry.get("dx_rating") is not None]
    return min(values) if values else None


def _at_least_rating(score, floor):
    return int(score) > int(floor)


def _score_text(score):
    return "%.4f%%" % float(score)


def _reason_text(candidate):
    bucket = str(candidate.get("bucket") or "b50").upper()
    floor = candidate.get("floor")
    gain = int(candidate.get("gain") or 0)
    if candidate["mode"] == "b50":
        return ("当前在 B50（%s 内）：%s → 下一档 %s，单曲 Rating %s → %s（+%d）。"
                % (bucket, _score_text(candidate["current_ach"]),
                   _score_text(candidate["next_ach"]), candidate["current_rating"],
                   candidate["target_rating"], gain))
    if candidate["mode"] == "played_out":
        return ("当前在 B50 外（已游玩 %s）：下一档 %s 预计 Rating %s，"
                "高于 %s 末位 %s（+%d），可进 B50。"
                % (_score_text(candidate["current_ach"]), _score_text(candidate["next_ach"]),
                   candidate["target_rating"], bucket, floor, gain))
    return ("按当前 B50 表现 + 强项匹配预估 %s（首次游玩，非已知成绩），"
            "预计 Rating %s，高于 %s 末位 %s（+%d）。"
            % (_score_text(candidate["predicted_ach"]), candidate["target_rating"],
               bucket, floor, gain))


def _definition(floors):
    parts = []
    for bucket in ("b35", "b15"):
        if floors.get(bucket) is not None:
            parts.append("%s 末位 %s" % (bucket.upper(), floors.get(bucket)))
    floor_text = " / ".join(parts) or "B50 末位线未知"
    return ("候选 = 当前全 CN 曲池中的非宴谱（不限于 B50）；强项 = 能力组 + 曲目标签强弱项；"
            "吃分 = 已有成绩 <100.5%% 且下一档单曲 Rating 严格超过当前或对应档末位线；"
            "未游玩 = 用当前 B50 表现与强项匹配预估并标注，预估不足或不可估的排除；"
            "≥100.5%% 一律排除。当前 %s。" % floor_text)


def _candidate_result(raw, rows, chart_stats, chart, record, b50map, floors,
                      b15_versions, tag_res, group_res, all_mean, b50_mean,
                      strong_tags, weak_tags, require_strong):
    cid = str(chart.get("chart_id") or "")
    ds = chart.get("level_num")
    if not cid or ds is None:
        return None, "no_level"
    entry = _chart_stats_entry(chart_stats, chart)
    avg = float(entry["avg"]) if entry else None
    code = str(chart.get("category") or "")
    if code == "宴会場":
        return None, "utage"
    tags = {tag: float(value) for tag, value in (chart.get("fine_tags") or {}).items()
            if float(value) > 0.05}
    total_weight = sum(tags.values())
    if total_weight <= 0:
        return None, "no_tags"
    tag_compat = sum(value * float(tag_res.get(tag, 0.0)) for tag, value in tags.items()) / max(total_weight, 0.5)
    group_weight = {}
    for tag, value in tags.items():
        group = FINE_GROUP_BY_TAG.get(tag, "")
        if group == "体能":
            group = "耐力"
        if group and group in group_res:
            group_weight[group] = group_weight.get(group, 0.0) + value
    group_total = sum(group_weight.values())
    group_compat = (sum(group_res.get(group, 0.0) * value for group, value in group_weight.items())
                    / max(group_total, 0.5)) if group_total else tag_compat
    compat = 0.65 * tag_compat + 0.35 * group_compat
    strength = compat - all_mean
    weak_penalty = sum(min(0.0, float(tag["res"])) * tags.get(tag["tag"], 0.0)
                       for tag in weak_tags) / max(total_weight, 0.5)
    if strength < MIN_STRENGTH or weak_penalty < MIN_WEAK_PENALTY:
        return None, "weak_negative"
    strong_hits = [
        {"tag": tag["tag"], "value": round(tags.get(tag["tag"], 0.0), 3),
         "residual": round(float(tag["res"]), 3)}
        for tag in strong_tags if tags.get(tag["tag"], 0.0) >= STRONG_VALUE_MIN
    ]
    if require_strong and strong_tags and not strong_hits:
        return None, "no_strong_hit"
    weak_hits = [
        {"tag": tag["tag"], "value": round(tags.get(tag["tag"], 0.0), 3),
         "residual": round(float(tag["res"]), 3)}
        for tag in weak_tags if tags.get(tag["tag"], 0.0) >= WEAK_VALUE_MIN
    ]
    group_hits = [
        {"group": group, "residual": round(float(group_res.get(group, 0.0)), 3),
         "weight": round(value, 3)}
        for group, value in sorted(group_weight.items(), key=lambda item: -group_res.get(item[0], 0.0))
        if group_res.get(group, 0.0) > 0 and value >= 0.35
    ][:3]
    in_b50 = cid in b50map
    if record is not None:
        ach = float(record.get("achievement") or 0.0)
        if ach >= 100.5:
            return None, "maxed"
        next_step = next((step for step in ability.RATING_THRESHOLDS if step > ach), None)
        if next_step is None:
            return None, "no_next"
        current_rating = int(flat_entry_rating(b50map.get(cid), ach, float(ds)))
        target_rating = player.single_rating(next_step, float(ds))
        if target_rating <= current_rating:
            return None, "no_rating_gain"
        bucket = str((b50map.get(cid) or {}).get("bucket") or
                     ("b15" if chart.get("version") in b15_versions else "b35"))
        floor = floors.get(bucket) if floors.get(bucket) is not None else floors.get("all")
        if floor is None:
            return None, "no_floor"
        if in_b50:
            mode = "b50"
            gain = target_rating - current_rating
        else:
            if not _at_least_rating(target_rating, floor):
                return None, "floor_not_cleared"
            mode = "played_out"
            gain = target_rating - int(floor)
        mode_label = MODE_LABELS[mode]
        return _base_candidate(
            chart, cid, ds, tags, strength, compat, strong_hits, weak_hits, group_hits,
            mode, bucket, floor, current_rating=current_rating, target_rating=target_rating,
            gain=gain, current_ach=ach, next_ach=next_step, predicted_ach=None,
            estimated=False, in_b50=in_b50,
        ), None
    if avg is None:
        return None, "unplayed_no_stats"
    predicted = avg + ESTIMATE_B50_WEIGHT * b50_mean + strength
    if predicted >= 100.5:
        return None, "estimated_maxed"
    if predicted < 0:
        return None, "estimated_invalid"
    bucket = "b15" if chart.get("version") in b15_versions else "b35"
    floor = floors.get(bucket) if floors.get(bucket) is not None else floors.get("all")
    if floor is None:
        return None, "no_floor"
    predicted_rating = player.single_rating(predicted, float(ds))
    if not _at_least_rating(predicted_rating, floor):
        return None, "floor_not_cleared"
    gain = predicted_rating - int(floor)
    return _base_candidate(
        chart, cid, ds, tags, strength, compat, strong_hits, weak_hits, group_hits,
        "unplayed", bucket, floor, current_rating=None, target_rating=predicted_rating,
        gain=gain, current_ach=None, next_ach=None, predicted_ach=predicted,
        estimated=True, in_b50=False,
    ), None


def flat_entry_rating(entry, ach, ds):
    if entry and entry.get("dx_rating") is not None:
        return int(entry["dx_rating"])
    return player.single_rating(ach, ds)


def _base_candidate(chart, cid, ds, tags, strength, compat, strong_hits, weak_hits,
                    group_hits, mode, bucket, floor, current_rating, target_rating,
                    gain, current_ach, next_ach, predicted_ach, estimated, in_b50):
    candidate = {
        "chart_id": cid,
        "song_id": str(chart.get("song_id") or ""),
        "title": chart.get("title") or "—",
        "difficulty": chart.get("difficulty"),
        "difficulty_name": chart.get("difficulty_name") or "难度未知",
        "level_num": float(ds),
        "version": chart.get("version") or "",
        "mode": mode,
        "mode_label": MODE_LABELS[mode],
        "in_b50": bool(in_b50),
        "bucket": bucket,
        "bucket_label": str(bucket).upper(),
        "floor": int(floor),
        "current_ach": round(float(current_ach), 4) if current_ach is not None else None,
        "next_ach": round(float(next_ach), 4) if next_ach is not None else None,
        "predicted_ach": round(float(predicted_ach), 4) if predicted_ach is not None else None,
        "current_rating": current_rating,
        "target_rating": int(target_rating),
        "predicted_rating": int(target_rating) if estimated else None,
        "gain": int(gain),
        "estimated": bool(estimated),
        "strong_hits": strong_hits[:4],
        "weak_hits": weak_hits[:4],
        "group_hits": group_hits[:3],
        "strength": round(float(strength), 4),
        "compat": round(float(compat), 4),
    }
    candidate["reason"] = _reason_text(candidate)
    return candidate


def _rank(candidates):
    if not candidates:
        return
    strengths = [c["strength"] for c in candidates]
    gains = [c["gain"] for c in candidates]
    smin, smax = min(strengths), max(strengths)
    gmin, gmax = min(gains), max(gains)
    for c in candidates:
        strength_norm = ((c["strength"] - smin) / (smax - smin)) if smax > smin else 1.0
        gain_norm = ((c["gain"] - gmin) / (gmax - gmin)) if gmax > gmin else 1.0
        c["priority"] = round(0.65 * strength_norm + 0.35 * gain_norm, 4)


def recommend(raw, rows, chart_stats, rng=None, *, tier_size=TIER_SIZE,
              mode_weights=None, require_strong=True):
    """Return one explainable recommendation or an explicit empty state.

    ``rng`` may be a ``random.Random`` (or a module with ``choice``/``choices``);
    passing a seeded RNG makes the 20-sample verification reproducible.
    """
    if not raw:
        raise RecommendError("not_bound", "未绑定：请先到 B50 页绑定二维码")
    rows = _ensure_regions(list(rows))
    if chart_stats and isinstance(chart_stats, dict) and "charts" in chart_stats:
        chart_stats = chart_stats.get("charts") or {}
    rng = rng or random
    weights = dict(MODE_WEIGHTS if mode_weights is None else mode_weights)
    profile = player.build_b50(raw, rows)
    b50_entries = (profile.get("b35") or []) + (profile.get("b15") or [])
    if not b50_entries:
        raise RecommendError("no_b50", "当前没有可用的 B50 数据，无法计算末位线")
    floors = {"b35": _min_rating(profile.get("b35") or []),
              "b15": _min_rating(profile.get("b15") or [])}
    floors["all"] = _min_rating(b50_entries)
    if floors["all"] is None:
        raise RecommendError("no_b50", "当前 B50 没有可计算的 Rating 末位线")
    b50map = {}
    for bucket in ("b35", "b15"):
        for entry in profile.get(bucket) or []:
            cid = str(entry.get("chart_id") or "")
            if cid:
                b50map[cid] = dict(entry, bucket=bucket)
    api = (raw.get("api") or {})
    raw_scores = api.get("GetUserMusicApi") or []
    records = b50.match(b50.normalize_scores(raw_scores), rows)
    by_chart = {str(record["chart"]["chart_id"]): record for record in records}
    summary = ability.ability_summary(records, chart_stats)
    tag_res = {item["tag"]: item["res"] for item in summary.get("tags") or []}
    group_res = summary.get("groups") or {}
    all_residuals = []
    for record in records:
        stat = _chart_stats_entry(chart_stats, record["chart"])
        if stat:
            all_residuals.append(float(record["achievement"]) - float(stat["avg"]))
    b50_residuals = []
    for cid, entry in b50map.items():
        record = by_chart.get(cid)
        stat = _chart_stats_entry(chart_stats, record["chart"]) if record else None
        if record and stat:
            b50_residuals.append(float(record["achievement"]) - float(stat["avg"]))
    all_mean = _average(all_residuals)
    b50_mean = _average(b50_residuals) if b50_residuals else all_mean
    b15_versions = ability.current_b15_versions(raw, rows)
    strong_tags = sorted([item for item in summary.get("tags") or [] if item["res"] > 0],
                         key=lambda item: -item["res"])[:12]
    weak_tags = sorted([item for item in summary.get("tags") or [] if item["res"] < 0],
                       key=lambda item: item["res"])[:12]
    candidates = []
    counts = {"cn_charts": 0, "played": 0, "unplayed": 0}
    for chart in rows:
        if "cn" not in (chart.get("regions") or []):
            continue
        counts["cn_charts"] += 1
        record = by_chart.get(str(chart.get("chart_id") or ""))
        if record is not None:
            counts["played"] += 1
        else:
            counts["unplayed"] += 1
        candidate, _ = _candidate_result(
            raw, rows, chart_stats, chart, record, b50map, floors, b15_versions,
            tag_res, group_res, all_mean, b50_mean, strong_tags, weak_tags,
            require_strong,
        )
        if candidate:
            candidates.append(candidate)
    _rank(candidates)
    pool = {
        "cn_charts": counts["cn_charts"],
        "played": counts["played"],
        "unplayed": counts["unplayed"],
        "eligible": len(candidates),
        "by_mode": {mode: sum(1 for c in candidates if c["mode"] == mode) for mode in MODE_ORDER},
        "floors": {"b35": floors.get("b35"), "b15": floors.get("b15"), "all": floors.get("all")},
    }
    result = {
        "ok": True,
        "recommendation": None,
        "pool": pool,
        "basis": {
            "all_residual_mean": round(all_mean, 4),
            "b50_residual_mean": round(b50_mean, 4),
            "estimate_b50_weight": ESTIMATE_B50_WEIGHT,
            "strong_tags": [{"tag": t["tag"], "residual": t["res"], "group": t.get("group")}
                            for t in strong_tags[:8]],
            "weak_tags": [{"tag": t["tag"], "residual": t["res"], "group": t.get("group")}
                          for t in weak_tags[:8]],
            "groups": group_res,
            "min_strength": MIN_STRENGTH,
            "min_weak_penalty": MIN_WEAK_PENALTY,
            "mode_weights": {mode: float(weights.get(mode, 0.0)) for mode in MODE_ORDER},
            "tier_size": int(tier_size),
        },
        "definition": _definition(floors),
        "player": {
            "name": (((api.get("GetUserDataApi") or {}).get("userData") or {}).get("userName") or "玩家"),
            "rating": profile.get("rating"),
            "rating_b35": profile.get("rating_b35"),
            "rating_b15": profile.get("rating_b15"),
        },
    }
    if not candidates:
        result["empty"] = True
        result["message"] = "当前没有同时满足强项 + 吃分的推荐（已排除 100.5%+、预估不足和无法可靠估计的谱面）。"
        return result
    modes = []
    for mode in MODE_ORDER:
        group = [c for c in candidates if c["mode"] == mode]
        if group and weights.get(mode, 0.0) > 0:
            modes.append(mode)
    if not modes:
        modes = [mode for mode in MODE_ORDER if any(c["mode"] == mode for c in candidates)]
    if len(modes) == 1:
        chosen_mode = modes[0]
    else:
        chosen_mode = rng.choices(modes, weights=[weights.get(mode, 1.0) for mode in modes], k=1)[0]
    group = sorted([c for c in candidates if c["mode"] == chosen_mode],
                   key=lambda c: (-c["priority"], -c["gain"], -c["strength"], c["chart_id"]))
    tier = group[:max(1, int(tier_size))]
    chosen = rng.choice(tier)
    result["recommendation"] = chosen
    result["pool"]["selected_mode"] = chosen_mode
    result["pool"]["tier_size"] = len(tier)
    result["empty"] = False
    return result
