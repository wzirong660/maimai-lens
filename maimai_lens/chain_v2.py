# -*- coding: utf-8 -*-
"""Chain model V2: select candidates by a mixed hit score and schedule a load.

The legacy chain model optimises configuration similarity plus level gaps.
This module keeps the same target-configuration segments but adds an explicit
stamina cost, a player stamina profile, trainability and a per-session load
budget.  It never changes the floor: every step still has to be >= min_level.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import ability, b50, multichain, player

try:  # numpy is optional for the rest of the project, but required for segments
    import numpy as np
except Exception:  # pragma: no cover - exercised only without numpy
    np = None

MODEL_ID = "v2"
BASE_SESSION_LOAD = 8.5
MAX_SESSIONS = 3
MIN_HIT = 0.70
MIN_HIT_NEAR = 0.55

# Weights are deliberately shown in the API and in the planning report.
# light/heavy adjust the buffer weight and the session budget; standard is the
# balanced default.  Each profile sums to 1.0.
WEIGHTS = {
    "light": {"sim": 0.40, "weak": 0.15, "train": 0.20, "buffer": 0.25},
    "standard": {"sim": 0.45, "weak": 0.15, "train": 0.20, "buffer": 0.20},
    "heavy": {"sim": 0.48, "weak": 0.15, "train": 0.20, "buffer": 0.17},
}
TODAY_FACTORS = {"light": 0.75, "standard": 1.0, "heavy": 1.25}
TODAY_LABELS = {"light": "轻", "standard": "标准", "heavy": "重"}
CONTROL_KEYS = {"score_map", "weak_map", "bucket_res", "weak_total", "ability_groups"}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _f(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = row.get(key)
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def chart_stamina_cost(row: dict) -> float:
    """Transparent single-chart stamina/density cost, around 0.6-1.6 points.

    Components (all from features.jsonl):
      duration, total notes, NPS, 2s/4s peaks, BPM, hold+slide sustain share,
      long-note/peak fine tags, with a rest-segment relief.
    A typical high-level median is around 0.90; long dense charts can reach
    about 1.5.
    """
    duration = _f(row, "duration")
    notes = _f(row, "total_notes")
    nps = _f(row, "notes_per_sec")
    peak2 = _f(row, "peak_density_2s")
    peak4 = _f(row, "peak_density_4s")
    bpm = _f(row, "bpm_max")
    hold = _f(row, "hold_duration_seconds")
    slide = _f(row, "slide_duration_seconds")
    fine = row.get("fine_tags") or {}
    sustain_share = (hold + slide) / duration if duration > 0 else 0.0
    base = (
        0.28 * (duration / 60.0) / 2.3
        + 0.18 * notes / 1000.0
        + 0.18 * nps / 7.0
        + 0.13 * peak2 / 35.0
        + 0.05 * peak4 / 55.0
        + 0.05 * bpm / 180.0
        + 0.06 * sustain_share / 0.35
        + 0.04 * _f(fine, "长条耐力")
        + 0.03 * _f(fine, "峰值密度")
    )
    rest_ratio = _f(row, "rest_total") / duration if duration > 0 else 0.0
    relief = 0.10 * clamp((rest_ratio - 0.35) / 0.4)
    return round(base * (1.0 - relief), 4)


def stamina_band(cost: float) -> str:
    if cost <= 0.80:
        return "低"
    if cost <= 1.05:
        return "中"
    return "高"


def _stats_entry(stats, chart):
    if not stats:
        return None
    arr = stats.get(str(chart.get("song_id")))
    if not arr:
        return None
    difficulty = int(chart.get("difficulty") or 0)
    if difficulty < 1 or difficulty > len(arr):
        return None
    entry = arr[difficulty - 1]
    if not entry or not entry.get("avg"):
        return None
    return entry


def _play_days(last_play: str, now: Optional[datetime] = None) -> Optional[float]:
    if not last_play:
        return None
    try:
        stamp = datetime.strptime(str(last_play), "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None
    return max(0.0, ((now or datetime.now()) - stamp).total_seconds() / 86400.0)


def build_player_profile(uid: Optional[str], raw: Optional[dict], rows: Sequence[dict],
                         stats: Optional[dict], today: str = "standard",
                         now: Optional[datetime] = None) -> dict:
    """Estimate a player's stamina capacity and relative weak tags.

    The stamina part is the weighted residual (player achievement minus the
    population average) on high-cost / dense / long / sustain-heavy charts,
    relative to the player's own all-chart residual.  PC experience and recent
    activity only affect confidence.  Sparse data uses a conservative 0.90
    factor.  ``today`` is a manual override for today's session.
    """
    today = today if today in TODAY_FACTORS else "standard"
    profile = {
        "uid": str(uid or ""),
        "source": "default",
        "matched": 0,
        "pc": 0,
        "today": today,
        "today_label": TODAY_LABELS[today],
        "today_factor": TODAY_FACTORS[today],
        "stamina_factor": 0.90,
        "confidence": 0.0,
        "components": {},
        "ability_groups": {},
        "weak_top": [],
        "last_play_date": "",
        "last_play_days": None,
        "recency_factor": 1.0,
        "score_map": {},
        "weak_map": {},
        "weak_total": 0.0,
        "bucket_res": {},
        "overall_residual": 0.0,
        "b50_min": None,
        "b50_max": None,
        "stable_level": None,
        "stable_level_any": None,
        "stable_count": 0,
        "stable_basis": "no_data",
    }
    if not raw:
        return profile

    api = raw.get("api") or {}
    user_data = (api.get("GetUserDataApi") or {}).get("userData") or {}
    scores = b50.normalize_scores(api.get("GetUserMusicApi") or [])
    score_map = {}
    for score in scores:
        sid = str(score.get("song_id"))
        diff = int(score.get("difficulty") or 0)
        score_map[(sid, diff)] = float(score.get("achievement") or 0.0)
        score_map[(str(int(sid) % 10000), diff)] = float(score.get("achievement") or 0.0)
    profile["score_map"] = score_map
    profile["pc"] = sum(int(score.get("play_count") or 0) for score in scores)
    profile["last_play_date"] = str(user_data.get("lastPlayDate") or "")
    days = _play_days(profile["last_play_date"], now)
    profile["last_play_days"] = round(days, 1) if days is not None else None
    recency = 1.0
    if days is None:
        recency = 0.5
    elif days > 90:
        recency = 0.3
    elif days > 30:
        recency = 0.6
    elif days > 14:
        recency = 0.85
    profile["recency_factor"] = recency

    records = b50.match(scores, list(rows))
    profile["matched"] = len(records)
    if not records:
        return profile

    # B50 lower band and the highest level where the player has at least three
    # 100.5%+ results (fallback: highest level with any 100.5%+ through this
    # level).  This is the player's "stable" ability anchor; the comfort band
    # never goes below the B50 lower edge.
    try:
        rating = player.build_b50(raw, rows)
        levels = []
        for section in ("b35", "b15"):
            for item in rating.get(section) or []:
                try:
                    value = float(item.get("level_value"))
                except (TypeError, ValueError):
                    continue
                if value > 0:
                    levels.append(value)
        if levels:
            profile["b50_min"] = round(min(levels), 2)
            profile["b50_max"] = round(max(levels), 2)
    except Exception:
        pass
    counts = defaultdict(int)
    for record in records:
        chart = record.get("chart") or {}
        level = _f(chart, "level_num")
        if float(record.get("achievement") or 0.0) >= 100.5:
            counts[round(level, 2)] += 1
    stable = [level for level, count in counts.items() if count >= 3]
    any_stable = [level for level, count in counts.items() if count >= 1]
    profile["stable_level_any"] = round(max(any_stable), 2) if any_stable else None
    if stable:
        profile["stable_level"] = round(max(stable), 2)
        profile["stable_basis"] = ">=3"
        profile["stable_count"] = counts[max(stable)]
    elif any_stable:
        profile["stable_level"] = round(max(any_stable), 2)
        profile["stable_basis"] = "any"
        profile["stable_count"] = counts[max(any_stable)]

    residuals = []
    buckets = defaultdict(list)
    for record in records:
        chart = record.get("chart") or {}
        entry = _stats_entry(stats, chart)
        if not entry:
            continue
        diff = float(record.get("achievement") or 0.0) - float(entry.get("avg"))
        residuals.append((diff, chart_stamina_cost(chart), chart))
        buckets[int(math.floor(_f(chart, "level_num")))].append(diff)
    if not residuals:
        return profile

    base = statistics.mean(item[0] for item in residuals)
    profile["overall_residual"] = round(base, 4)
    profile["bucket_res"] = {
        str(level): round(statistics.mean(values), 3)
        for level, values in buckets.items()
        if len(values) >= 3
    }

    def group_delta(condition) -> Tuple[float, int]:
        values = [item[0] for item in residuals if condition(item[2])]
        if not values:
            return 0.0, 0
        return statistics.mean(values) - base, len(values)

    groups = {
        "high_cost": group_delta(lambda chart: chart_stamina_cost(chart) >= 1.05),
        "density": group_delta(lambda chart: _f(chart, "notes_per_sec") >= 7.5),
        "duration": group_delta(lambda chart: _f(chart, "duration") >= 160.0),
        "sustain": group_delta(lambda chart: _f(chart, "sustain_time_share") >= 0.45),
        "bpm": group_delta(lambda chart: _f(chart, "bpm_max") >= 200.0),
    }
    summary = ability.ability_summary(records, stats or {})
    profile["ability_groups"] = {
        key: round(float(value), 3) for key, value in (summary.get("groups") or {}).items()
    }
    endurance = float((summary.get("groups") or {}).get("耐力", 0.0)) - base
    # high cost / density rules dominate, but the ability 耐力 group and the
    # four raw groups are all visible and contribute.
    stamina_residual = (
        0.25 * groups["high_cost"][0]
        + 0.20 * groups["density"][0]
        + 0.15 * groups["duration"][0]
        + 0.15 * groups["sustain"][0]
        + 0.10 * groups["bpm"][0]
        + 0.15 * endurance
    )
    profile["components"] = {
        "high_cost": {"delta": round(groups["high_cost"][0], 3), "count": groups["high_cost"][1]},
        "density": {"delta": round(groups["density"][0], 3), "count": groups["density"][1]},
        "duration": {"delta": round(groups["duration"][0], 3), "count": groups["duration"][1]},
        "sustain": {"delta": round(groups["sustain"][0], 3), "count": groups["sustain"][1]},
        "bpm": {"delta": round(groups["bpm"][0], 3), "count": groups["bpm"][1]},
        "endurance_group": {"delta": round(endurance, 3), "count": summary.get("matched", 0)},
    }
    profile["stamina_residual"] = round(stamina_residual, 3)

    enough = groups["high_cost"][1] >= 3 and len(residuals) >= 20
    if enough:
        profile["stamina_factor"] = round(clamp(1.0 + stamina_residual / 10.0, 0.85, 1.15), 3)
        sample_conf = min(1.0, groups["high_cost"][1] / 25.0)
        pc_conf = min(1.0, profile["pc"] / 3000.0)
        profile["confidence"] = round(sample_conf * (0.6 + 0.4 * pc_conf) * recency, 2)
        profile["source"] = "scores"
    else:
        profile["source"] = "sparse_default"
        profile["stamina_factor"] = 0.90
        profile["confidence"] = round(min(0.25, len(records) / 80.0), 2)

    # Relative weakness: tags below this player's median tag residual.  This
    # still produces a usable signal for players whose absolute residuals are
    # all positive and avoids the single global "耐力" label.
    tags = summary.get("tags") or []
    if tags:
        median = statistics.median([float(item.get("res") or 0.0) for item in tags])
        weak = {}
        for item in tags:
            if float(item.get("weight") or 0.0) < 3.0:
                continue
            gap = median - float(item.get("res") or 0.0)
            if gap > 0.0:
                weak[str(item.get("tag"))] = round(gap, 4)
        if not weak:
            weak = {str(item.get("tag")): 1.0 for item in tags[:10]}
        total = sum(weak.values())
        profile["weak_map"] = weak
        profile["weak_total"] = round(total, 4)
        profile["weak_top"] = [
            {"tag": tag, "gap": round(value, 3)}
            for tag, value in sorted(weak.items(), key=lambda item: (-item[1], item[0]))[:8]
        ]
    return profile


def public_profile(profile: dict) -> dict:
    """JSON-safe subset of a profile for API responses."""
    return {
        key: value for key, value in profile.items()
        if key not in CONTROL_KEYS
    }


def ability_band(profile: dict, target_level: float) -> dict:
    """Derive the player's comfort band from B50 lower edge and stable ability.

    The comfort/challenge split is derived adaptively by _band_slot_plan from
    target, band, stamina budget and candidates; this function only derives the
    band anchors.  Data-poor profiles use a target-relative fallback rather
    than a global low-level floor.
    """
    target = float(target_level or 0.0)
    stable = profile.get("stable_level")
    b50_min = profile.get("b50_min")
    target_minus_nine = math.floor((target - 0.9) * 2.0) / 2.0
    confidence = float(profile.get("confidence") or 0.0)
    stable_ceiling = (float(stable) + 1.0) if stable is not None else target - 0.5
    comfort_high = min(target - 0.5, target_minus_nine, stable_ceiling)
    comfort_high = max(1.0, comfort_high)
    base_low = float(b50_min) if b50_min is not None else max(1.0, target - 2.0)
    comfort_low = min(base_low, comfort_high, target - 0.5)
    comfort_low = max(1.0, comfort_low)
    return {
        "comfort_low": round(comfort_low, 2),
        "comfort_high": round(comfort_high, 2),
        "target_level": round(target, 2),
        "stable_level": stable,
        "b50_min": b50_min,
        "confidence": round(confidence, 2),
        "pc": int(profile.get("pc") or 0),
        "stable_count": int(profile.get("stable_count") or 0),
        "stable_basis": str(profile.get("stable_basis") or ""),
        "source": "player" if (b50_min is not None or stable is not None) else "fallback",
    }


def _target_level_allowed(rows: Sequence[dict], target_pos: int, target_level: float,
                          index, floor: float, steps: int) -> bool:
    """Allow same-target-level peers only for a near-target or scarce pool."""
    below = 0
    for row_i, row in enumerate(rows):
        if row_i == target_pos:
            continue
        level = row.get("level_num")
        if level is None or multichain._is_utage(row):
            continue
        if float(level) < floor - 1e-9 or float(level) >= target_level - 1e-9:
            continue
        if index is not None and index.chart_pos.get(str(row.get("chart_id") or "")) is None:
            continue
        below += 1
    return bool(floor >= target_level - 0.25 - 1e-9
                or (floor > 0.0 and below < max(0, int(steps) - 1)))


def _band_slot_plan(want: int, band: dict, target_level: float,
                     comfort: List[dict], challenge: List[dict],
                     session_capacity: float) -> Tuple[int, int]:
    """Derive the comfort/challenge split from target, band, load and candidates.

    The split is deliberately derived rather than a fixed ratio.  The target's
    distance above the comfort band, band width, top-candidate hit quality,
    stamina cost pressure, session capacity and candidate availability all
    move the share.
    The target itself always consumes one challenge slot.
    """
    slots = max(0, int(want) - 1)
    if slots <= 0:
        return 0, 0
    comfort_high = float(band["comfort_high"])
    comfort_low = float(band["comfort_low"])
    target = max(1.0, float(target_level))
    rel_gap = max(0.0, target - comfort_high) / target
    rel_width = max(0.0, comfort_high - comfort_low) / target
    challenge_share = 0.32 + 0.80 * rel_gap + 0.30 * rel_width
    n = min(4, slots)
    qc = comfort[:n]
    qh = challenge[:n]
    if qc and qh:
        quality_diff = (
            statistics.mean(float(c["hit_score"]) for c in qh)
            - statistics.mean(float(c["hit_score"]) for c in qc)
        )
        challenge_share += 0.15 * clamp(quality_diff)
        cost_comfort = statistics.mean(float(c["stamina_cost"]) for c in qc)
        cost_challenge = statistics.mean(float(c["stamina_cost"]) for c in qh)
        cost_ratio = clamp((cost_challenge - cost_comfort) / max(0.5, cost_comfort), -1.0, 1.0)
        challenge_share -= 0.10 * cost_ratio
    if session_capacity > 0:
        per_slot = float(session_capacity) / max(1, int(want))
        pool = comfort[:n] + challenge[:n]
        if pool:
            average = statistics.mean(float(c["stamina_cost"]) for c in pool)
            pressure = clamp((average - per_slot) / max(0.5, per_slot), -1.0, 1.0)
            challenge_share -= 0.06 * pressure
    pool_size = len(comfort) + len(challenge)
    if pool_size > 0:
        challenge_share += 0.10 * clamp(
            (len(challenge) - len(comfort)) / float(pool_size), -1.0, 1.0
        )
    challenge_share = clamp(challenge_share, 0.20, 0.62)
    challenge_total = max(1, min(int(want) - 1, int(round(float(want) * challenge_share))))
    comfort_slots = max(0, int(want) - challenge_total)
    return comfort_slots, challenge_total - 1


def _pick_by_band(candidates: List[dict], target_level: float, want: int,
                  band: dict, pass_floor: float,
                  allow_target_level: bool, allow_fill: bool,
                  min_hit: float, session_capacity: float = 0.0) -> dict:
    """Select candidates into comfort/challenge quotas (target excluded)."""
    want = max(1, int(want))
    comfort_low = max(float(pass_floor), float(band["comfort_low"]))
    comfort_high = float(band["comfort_high"])
    available = []
    for candidate in candidates:
        level = float(candidate.get("level_num") or 0.0)
        if level < pass_floor - 1e-9 or level > target_level + 1e-9:
            continue
        if not allow_target_level and level >= target_level - 1e-9:
            continue
        if float(candidate.get("hit_score") or 0.0) < min_hit:
            continue
        if float(candidate.get("trainability") or 0.0) <= 0.0:
            continue
        available.append(candidate)
    comfort = [c for c in available if comfort_low - 1e-9 <= float(c.get("level_num") or 0.0) <= comfort_high + 1e-9]
    challenge = [c for c in available if float(c.get("level_num") or 0.0) > comfort_high + 1e-9]
    comfort.sort(key=lambda c: (-c["hit_score"], -c["similarity"], c["level_num"], c.get("chart_id") or ""))
    challenge.sort(key=lambda c: (-c["hit_score"], -c["similarity"], c["level_num"], c.get("chart_id") or ""))
    comfort_slots, challenge_candidates = _band_slot_plan(
        want, band, target_level, comfort, challenge, session_capacity
    )
    chosen_comfort = comfort[:comfort_slots]
    chosen_challenge = challenge[:challenge_candidates]
    selected = chosen_comfort + chosen_challenge
    if allow_fill and len(selected) < want - 1:
        used = {str(c.get("chart_id") or "") for c in selected}
        rest = [c for c in available if str(c.get("chart_id") or "") not in used]
        rest.sort(key=lambda c: (-c["hit_score"], -c["similarity"], c["level_num"], c.get("chart_id") or ""))
        selected += rest[:max(0, want - 1 - len(selected))]
    ok = (len(chosen_comfort) >= comfort_slots
          and len(chosen_challenge) >= challenge_candidates)
    # Keep the final target out of the candidate count; the caller appends it.
    return {
        "selected": selected,
        "ok": bool(ok),
        "comfort_slots": comfort_slots,
        "challenge_slots": challenge_candidates,
        "comfort_count": len(chosen_comfort),
        "challenge_count": len(chosen_challenge),
        "target_challenge": True,
        "total": len(selected) + 1,
        "candidates": len(available),
    }


def _selection_plans(profile: dict, target_level: float, min_level: float,
                     min_level_explicit: bool, locked: bool) -> dict:
    """Return the ordered selection plans for suggestion/lock/ability modes."""
    band = ability_band(profile, target_level)
    ability_low = float(band["comfort_low"])
    suggestion = float(min_level or 0.0)
    if locked:
        floor = max(ability_low, suggestion) if suggestion > 0 else ability_low
        return {
            "band": band,
            "mode": "locked",
            "suggestion": suggestion if suggestion > 0 else None,
            "suggestion_floor": floor,
            "plans": [{"floor": floor, "allow_fill": True, "source": "locked"}],
        }
    if min_level_explicit and suggestion > ability_low + 1e-9:
        return {
            "band": band,
            "mode": "suggested",
            "suggestion": suggestion,
            "suggestion_floor": suggestion,
            "plans": [
                {"floor": suggestion, "allow_fill": False, "source": "suggested"},
                {"floor": ability_low, "allow_fill": True, "source": "ability"},
            ],
        }
    return {
        "band": band,
        "mode": "suggested" if min_level_explicit else "ability",
        "suggestion": suggestion if min_level_explicit and suggestion > 0 else None,
        "suggestion_floor": ability_low,
        "plans": [{"floor": ability_low, "allow_fill": True, "source": "ability"}],
    }


def _score_for(profile: dict, chart: dict) -> Optional[float]:
    sid = str(chart.get("song_id"))
    diff = int(chart.get("difficulty") or 0)
    scores = profile.get("score_map") or {}
    value = scores.get((sid, diff))
    if value is None:
        try:
            value = scores.get((str(int(sid) % 10000), diff))
        except (TypeError, ValueError):
            value = None
    return float(value) if value is not None else None


def _predicted_achievement(profile: dict, chart: dict, stats: Optional[dict],
                           current: Optional[float]) -> Optional[float]:
    if current is not None:
        return current
    entry = _stats_entry(stats, chart)
    if not entry:
        return None
    level = int(math.floor(_f(chart, "level_num")))
    offset = (profile.get("bucket_res") or {}).get(str(level))
    if offset is None:
        offset = profile.get("overall_residual", 0.0)
    return clamp(float(entry.get("avg") or 0.0) + float(offset or 0.0), 0.0, 100.5)


def trainability(current: Optional[float], predicted: Optional[float]) -> float:
    """Reward the 97-100% band, cap already-maxed charts, avoid too-hard ones."""
    expected = current if current is not None else predicted
    if expected is None:
        return 0.55
    if expected >= 100.5:
        return 0.0
    if expected >= 100.0:
        return 0.15
    if expected >= 99.0:
        return 0.55
    if expected >= 97.0:
        return 1.0
    if expected >= 94.0:
        return 0.75
    if expected >= 90.0:
        return 0.45
    return 0.20


def _weakness(profile: dict, chart: dict) -> float:
    weak = profile.get("weak_map") or {}
    total = float(profile.get("weak_total") or 0.0)
    if not weak or total <= 0:
        return 0.0
    fine = chart.get("fine_tags") or {}
    score = sum(float(value) * float(fine.get(tag, 0.0)) for tag, value in weak.items())
    return round(clamp(score / total), 4)


def _buffer(cost: float) -> float:
    return round(clamp((1.55 - cost) / 0.90), 4)


def _epoch_millis(row: dict) -> int:
    try:
        return int(row.get("_row_index") or 0)
    except (TypeError, ValueError):
        return 0


def _order_candidates(candidates: List[dict]) -> List[dict]:
    """Warm up cheaply, then alternate main-load songs with buffers.

    The top quarter of selected costs is treated as main load.  Buffers are
    interleaved after the two warm-up songs so two high-cost songs do not sit
    back-to-back unless the pool has no cheaper separators.
    """
    ordered = sorted(candidates, key=lambda c: (c["stamina_cost"], c["level_num"], -c["hit_score"]))
    if len(ordered) < 3:
        return ordered
    costs = sorted(c["stamina_cost"] for c in ordered)
    high_cut = costs[max(0, int(round((len(costs) - 1) * 0.75)))]
    warmup = ordered[:2]
    rest = ordered[2:]
    lows = [c for c in rest if c["stamina_cost"] < high_cut]
    highs = [c for c in rest if c["stamina_cost"] >= high_cut]
    sequence = list(warmup)
    while lows or highs:
        if lows:
            sequence.append(lows.pop(0))
        if highs:
            sequence.append(highs.pop(0))
    for i, step in enumerate(sequence):
        step["_scheduled_role"] = "热身/缓冲" if i < 2 else (
            "主练" if step["stamina_cost"] >= high_cut else "缓冲")
    return sequence


def _session_plan(steps: List[dict], capacity: float) -> List[dict]:
    sessions: List[dict] = []
    current: List[int] = []
    current_load = 0.0
    current_duration = 0.0
    current_notes = 0
    for index, step in enumerate(steps):
        cost = float(step.get("stamina_cost") or 0.0)
        if current and current_load + cost > float(capacity) + 1e-9:
            sessions.append({
                "index": len(sessions) + 1,
                "steps": current,
                "load": round(current_load, 2),
                "duration": round(current_duration, 1),
                "notes": current_notes,
                "load_ratio": round(current_load / capacity, 3) if capacity > 0 else 0.0,
            })
            current = []
            current_load = 0.0
            current_duration = 0.0
            current_notes = 0
        current.append(index + 1)
        current_load += cost
        current_duration += _f(step, "duration")
        current_notes += int(_f(step, "total_notes"))
    if current:
        sessions.append({
            "index": len(sessions) + 1,
            "steps": current,
            "load": round(current_load, 2),
            "duration": round(current_duration, 1),
            "notes": current_notes,
            "load_ratio": round(current_load / capacity, 3) if capacity > 0 else 0.0,
        })
    return sessions


def _select_and_schedule(candidates: List[dict], target_step: dict, want: int,
                         profile: dict, session_capacity: float,
                         today: str) -> dict:
    """Select top hit candidates, order them, and split into at most 3 classes."""
    selected = sorted(candidates, key=lambda c: (-c["hit_score"], -c["_sim"],
                                                 c["level_num"], c.get("chart_id") or ""))
    selected = selected[:max(0, int(want) - 1)]
    while True:
        ordered = _order_candidates(selected)
        path = ordered + [target_step]
        sessions = _session_plan(path, session_capacity)
        if len(sessions) <= MAX_SESSIONS or not selected:
            break
        # Keep the best hit songs; drop the weakest selected candidate.
        selected = sorted(selected, key=lambda c: (-c["hit_score"], -c["_sim"]))[:-1]
    for i, step in enumerate(path[:-1]):
        if i < 2:
            step["role"] = "热身/缓冲"
        else:
            step["role"] = step.get("_scheduled_role") or "主练"
    path[-1]["role"] = "目标"
    return {
        "selected": selected,
        "path": path,
        "sessions": sessions,
        "wanted": max(0, int(want) - 1),
    }


def _step_from_row(row: dict, target: bool = False) -> dict:
    return {
        "index": row.get("_row_index"),
        "chart_id": row.get("chart_id"),
        "song_id": row.get("song_id"),
        "title": row.get("title"),
        "difficulty_name": row.get("difficulty_name"),
        "level": row.get("level"),
        "level_num": float(row.get("level_num") or 0.0),
        "duration": row.get("duration"),
        "total_notes": row.get("total_notes"),
        "notes_per_sec": row.get("notes_per_sec"),
        "peak_density_2s": row.get("peak_density_2s"),
        "is_target": bool(target),
    }


def _candidate_metrics(profile: dict, stats: Optional[dict], row: dict, similarity: float,
                       weights: dict) -> dict:
    current = _score_for(profile, row)
    predicted = _predicted_achievement(profile, row, stats, current)
    train = trainability(current, predicted)
    weak = _weakness(profile, row)
    cost = chart_stamina_cost(row)
    buffer = _buffer(cost)
    hit = (
        float(weights["sim"]) * float(similarity)
        + float(weights["weak"]) * float(weak)
        + float(weights["train"]) * float(train)
        + float(weights["buffer"]) * float(buffer)
    )
    return {
        "current_achievement": round(current, 4) if current is not None else None,
        "predicted_achievement": round(predicted, 3) if predicted is not None else None,
        "trainability": round(train, 4),
        "weakness": round(weak, 4),
        "stamina_cost": cost,
        "stamina_band": stamina_band(cost),
        "buffer": buffer,
        "hit_score": round(hit, 4),
    }


def build_multichain_v2(rows: Sequence[dict], target: dict, index,
                        profile: dict, steps: int = 10,
                        min_level: float = 0.0,
                        allow_target_level: Optional[bool] = None,
                        today: str = "standard",
                        stats: Optional[dict] = None,
                        weights: Optional[dict] = None,
                        min_level_explicit: bool = False,
                        lock_min_level: bool = False) -> dict:
    """Select+schedule V2 chains, grouped by the target's configuration clusters."""
    if np is None:
        raise multichain.SegmentsUnavailable("分段多链需要 numpy；请安装 web 依赖")
    target_id = str(target.get("chart_id") or "")
    target_index = index.chart_index(target_id)
    if target_index is None:
        raise multichain.SegmentsUnavailable("目标谱不在分段索引中")
    target_level = float(target.get("level_num") or 0.0)
    tvecs = index.vectors[target_index]
    tnps = index.nps[target_index]
    tpeak = index.peak[target_index]
    sim = index.cosine_matrix(tvecs)
    clusters = multichain._cluster_segments(sim, multichain.CLUSTER_THRESHOLD)
    if not clusters:
        raise multichain.SegmentsUnavailable("目标无法拆分配置")

    def rep_of(group: Sequence[int]) -> int:
        return max(group, key=lambda i: (float(tnps[i]), float(tpeak[i]), -i))

    cluster_rows = []
    for group in clusters:
        group = sorted(group)
        rep = rep_of(group)
        cluster_rows.append({"group": group, "rep": rep})
    cluster_rows.sort(key=lambda item: (-float(tnps[item["rep"]]), -float(tpeak[item["rep"]]), item["rep"]))

    target_pos = None
    for i, row in enumerate(rows):
        if str(row.get("chart_id") or "") == target_id:
            target_pos = i
            break
    if target_pos is None:
        raise multichain.SegmentsUnavailable("找不到目标谱面")
    plan_info = _selection_plans(profile, target_level, min_level,
                                 min_level_explicit, lock_min_level)
    band = plan_info["band"]
    plans = plan_info["plans"]
    collect_floor = min(float(plan["floor"]) for plan in plans)
    allow_any_target_level = (
        bool(allow_target_level) if allow_target_level is not None
        else any(_target_level_allowed(rows, target_pos, target_level, index,
                                       float(plan["floor"]), int(steps))
                 for plan in plans)
    )

    today = today if today in TODAY_FACTORS else "standard"
    weights = weights or WEIGHTS[today]
    target_step = _step_from_row(target, True)
    target_step["index"] = target_pos
    target_metrics = _candidate_metrics(profile, stats, target, 1.0, weights)
    target_step.update(target_metrics)
    target_step["role"] = "目标"
    target_step["similarity"] = 1.0
    target_step["match_segment"] = None
    session_capacity = BASE_SESSION_LOAD * float(profile.get("stamina_factor") or 0.9) * TODAY_FACTORS[today]

    chains: List[dict] = []
    skipped: List[dict] = []
    for cluster in cluster_rows:
        group = cluster["group"]
        rep = cluster["rep"]
        rep_vec = tvecs[rep]
        best_sims, best_seg = index.best_matches(rep_vec)
        candidates: List[dict] = []
        for row_i, row in enumerate(rows):
            if row_i == target_pos:
                continue
            chart_id = str(row.get("chart_id") or "")
            pos = index.chart_pos.get(chart_id)
            if pos is None:
                continue
            level = row.get("level_num")
            if level is None or multichain._is_utage(row):
                continue
            level = float(level)
            if level < collect_floor - 1e-9 or level > target_level + 1e-9:
                continue
            if not allow_any_target_level and level >= target_level - 1e-9:
                continue
            similarity = float(best_sims[pos])
            if similarity < 0.28:
                continue
            metrics = _candidate_metrics(profile, stats, row, similarity, weights)
            if metrics["trainability"] <= 0.0:
                continue
            candidate = dict(row)
            candidate.update(metrics)
            candidate["similarity"] = similarity
            candidate["_sim"] = similarity
            candidate["_seg"] = int(best_seg[pos])
            candidate["_row_index"] = row_i
            candidate["_index_pos"] = pos
            candidate["_chart"] = row
            candidates.append(candidate)
        if not candidates:
            skipped.append({
                "segments": group,
                "tags": multichain._top_tags(
                    {multichain.TAG_NAMES[i]: float(rep_vec[i]) for i in range(len(multichain.TAG_NAMES))}, 4),
                "reason": "没有达到命中/可练性门槛的高段候选",
            })
            continue
        want = max(2, int(steps) - (2 if today == "light" else 0))
        pick = None
        used_plan = None
        for plan in plans:
            allow_plan_target = (
                bool(allow_target_level) if allow_target_level is not None
                else _target_level_allowed(rows, target_pos, target_level, index,
                                           float(plan["floor"]), int(steps))
            )
            pass_hit = (MIN_HIT_NEAR if float(plan["floor"]) >= target_level - 0.25 - 1e-9
                        else MIN_HIT)
            attempt = _pick_by_band(candidates, target_level, want, band, float(plan["floor"]),
                                    allow_plan_target, bool(plan["allow_fill"]), pass_hit,
                                    session_capacity=session_capacity)
            if plan["allow_fill"] or attempt["ok"]:
                pick = attempt
                used_plan = plan
                break
        if pick is None:
            plan = plans[-1]
            pick = _pick_by_band(candidates, target_level, want, band, float(plan["floor"]),
                                 bool(allow_any_target_level), bool(plan["allow_fill"]), MIN_HIT,
                                 session_capacity=session_capacity)
            used_plan = plan
        selected = _select_and_schedule(pick["selected"], target_step, want, profile, session_capacity, today)
        path = selected["path"]
        steps_out: List[dict] = []
        sims: List[float] = []
        hits: List[float] = []
        weaks: List[float] = []
        trains: List[float] = []
        for step in path:
            is_target = bool(step.get("is_target"))
            out = {
                "index": step.get("index"),
                "chart_id": step.get("chart_id"),
                "song_id": step.get("song_id"),
                "title": step.get("title"),
                "difficulty_name": step.get("difficulty_name"),
                "level": step.get("level"),
                "level_num": float(step.get("level_num") or 0.0),
                "coarse_class": step.get("coarse_class"),
                "is_target": is_target,
                "similarity": 1.0 if is_target else round(float(step.get("similarity") or 0.0), 4),
                "role": step.get("role") or "",
                "stamina_cost": round(float(step.get("stamina_cost") or 0.0), 4),
                "stamina_band": step.get("stamina_band") or stamina_band(float(step.get("stamina_cost") or 0.0)),
                "weakness": round(float(step.get("weakness") or 0.0), 4),
                "trainability": round(float(step.get("trainability") or 0.0), 4),
                "hit_score": round(float(step.get("hit_score") or 0.0), 4),
                "current_achievement": step.get("current_achievement"),
                "predicted_achievement": step.get("predicted_achievement"),
                "buffer": round(float(step.get("buffer") or 0.0), 4),
            }
            if not is_target:
                seg_i = int(step.get("_seg") or 0)
                seg_duration = float(step.get("duration") or 0.0)
                t0, t1 = multichain._segment_range(seg_i, seg_duration, index.nseg)
                idx_pos = int(step.get("_index_pos") or 0)
                out["match_segment"] = {
                    "index": seg_i + 1,
                    "t0": round(t0, 1),
                    "t1": round(t1, 1),
                    "nps": round(float(index.nps[idx_pos][seg_i]), 2),
                    "peak": float(index.peak[idx_pos][seg_i]),
                }
                sims.append(float(step.get("similarity") or 0.0))
                hits.append(float(step.get("hit_score") or 0.0))
                weaks.append(float(step.get("weakness") or 0.0))
                trains.append(float(step.get("trainability") or 0.0))
            steps_out.append(out)
        total_duration = sum(_f(step, "duration") for step in path)
        total_notes = sum(int(_f(step, "total_notes")) for step in path)
        costs = [float(step.get("stamina_cost") or 0.0) for step in path]
        peak2 = max((_f(step, "peak_density_2s") for step in path), default=0.0)
        average_nps = (statistics.mean(_f(step, "notes_per_sec") for step in path) if path else 0.0)
        tags = multichain._top_tags(
            {multichain.TAG_NAMES[i]: float(rep_vec[i]) for i in range(len(multichain.TAG_NAMES))}, 4)
        final_candidates = [step for step in path if not step.get("is_target")]
        comfort_count = sum(
            1 for step in final_candidates
            if band["comfort_low"] - 1e-9 <= float(step.get("level_num") or 0.0) <= band["comfort_high"] + 1e-9
            and float(step.get("level_num") or 0.0) >= float(used_plan["floor"]) - 1e-9
        )
        challenge_count = sum(
            1 for step in final_candidates
            if float(step.get("level_num") or 0.0) > band["comfort_high"] + 1e-9
        )
        suggestion_fallback = bool(
            plan_info["mode"] == "suggested" and len(plans) > 1
            and used_plan.get("source") == "ability"
        )
        chains.append({
            "model": MODEL_ID,
            "label": " · ".join(tag["name"] for tag in tags) or "综合配置",
            "tags": tags,
            "segments": [
                multichain._segment_brief(int(seg_i), float(target.get("duration") or 0.0), index.nseg,
                                          tnps[seg_i], tpeak[seg_i], vec=tvecs[seg_i])
                for seg_i in group
            ],
            "representative": multichain._segment_brief(rep, float(target.get("duration") or 0.0), index.nseg,
                                                        tnps[rep], tpeak[rep], vec=tvecs[rep]),
            "steps": len(steps_out),
            "requested_steps": int(steps),
            "wanted_steps": int(want),
            "min_gap": 0.0,
            "max_gap": 1.6,
            "average_similarity": round(statistics.mean(sims), 4) if sims else 0.0,
            "average_hit": round(statistics.mean(hits), 4) if hits else 0.0,
            "average_weakness": round(statistics.mean(weaks), 4) if weaks else 0.0,
            "average_trainability": round(statistics.mean(trains), 4) if trains else 0.0,
            "total_duration": round(total_duration, 1),
            "total_notes": total_notes,
            "average_nps": round(average_nps, 2),
            "peak_density_2s": round(peak2, 1),
            "stamina_load": round(sum(costs), 2),
            "load_capacity": round(session_capacity, 2),
            "session_count": len(selected["sessions"]),
            "split_recommended": len(selected["sessions"]) > 1,
            "sessions": selected["sessions"],
            "ability_band": band,
            "comfort_low": band["comfort_low"],
            "comfort_high": band["comfort_high"],
            "comfort_count": comfort_count,
            "challenge_count": challenge_count + 1,
            "target_challenge": 1,
            "distribution": {
                "comfort": comfort_count,
                "challenge": challenge_count + 1,
                "target": 1,
                "total": len(steps_out),
            },
            "floor_used": round(float(used_plan["floor"]), 2),
            "min_level_mode": plan_info["mode"],
            "suggestion_fallback": suggestion_fallback,
            "path": steps_out,
        })
    if not chains:
        raise ValueError("no feasible V2 multi-chain path found")
    return {
        "ok": True,
        "model": MODEL_ID,
        "target": {
            "chart_id": target_id,
            "title": target.get("title"),
            "difficulty_name": target.get("difficulty_name"),
            "level": target.get("level"),
            "level_num": target_level,
            "duration": float(target.get("duration") or 0.0),
            "index": target_pos,
        },
        "segment_count": index.nseg,
        "chain_count": len(chains),
        "chains": chains,
        "skipped": skipped,
        "settings": {
            "steps": int(steps),
            "min_level": float(min_level or 0.0),
            "min_gap": 0.0,
            "max_gap": 1.6,
        },
        "today_stamina": today,
        "weights": dict(weights),
        "session_load_capacity": round(session_capacity, 2),
        "stamina_profile": public_profile(profile),
        "ability_band": band,
        "min_level_mode": plan_info["mode"],
        "min_level_suggestion": plan_info["suggestion"],
        "min_level_suggestion_floor": round(float(plan_info["suggestion_floor"]), 2),
        "min_level_locked": bool(lock_min_level),
        "suggestion_fallback": any(chain.get("suggestion_fallback") for chain in chains),
    }


def _whole_chart_similarity(target: dict, row: dict) -> float:
    from . import chain as chain_mod
    weights = [0.0 if name in chain_mod.SUPPRESS_TAGS else chain_mod.VECTOR_WEIGHTS[name]
               for name in chain_mod.VECTOR_NAMES]
    return round(
        chain_mod.SIM_COS_WEIGHT * chain_mod.weighted_cosine(target["vector"], row["vector"], weights)
        + chain_mod.SIM_JACCARD_WEIGHT * chain_mod.jaccard(target["active_tags"], row["active_tags"]),
        4,
    )


def build_single_v2(rows: Sequence[dict], target: dict, profile: dict,
                    steps: int = 10, min_level: float = 0.0,
                    allow_target_level: Optional[bool] = None,
                    today: str = "standard",
                    stats: Optional[dict] = None,
                    weights: Optional[dict] = None,
                    min_level_explicit: bool = False,
                    lock_min_level: bool = False) -> dict:
    """Whole-chart single fallback using the same V2 hit/load model.

    No segment index is required.  It applies the same floor and 100.5%+
    exclusion; the target remains the final step.
    """
    target_id = str(target.get("chart_id") or "")
    target_level = float(target.get("level_num") or 0.0)
    target_pos = None
    for i, row in enumerate(rows):
        if str(row.get("chart_id") or "") == target_id:
            target_pos = i
            break
    if target_pos is None:
        raise ValueError("找不到目标谱面")
    plan_info = _selection_plans(profile, target_level, min_level,
                                 min_level_explicit, lock_min_level)
    band = plan_info["band"]
    plans = plan_info["plans"]
    collect_floor = min(float(plan["floor"]) for plan in plans)
    allow_any_target_level = (
        bool(allow_target_level) if allow_target_level is not None
        else any(_target_level_allowed(rows, target_pos, target_level, None,
                                       float(plan["floor"]), int(steps))
                 for plan in plans)
    )
    today = today if today in TODAY_FACTORS else "standard"
    weights = weights or WEIGHTS[today]
    target_step = _step_from_row(target, True)
    target_step["index"] = target_pos
    target_metrics = _candidate_metrics(profile, stats, target, 1.0, weights)
    target_step.update(target_metrics)
    target_step["role"] = "目标"
    target_step["similarity"] = 1.0
    session_capacity = BASE_SESSION_LOAD * float(profile.get("stamina_factor") or 0.9) * TODAY_FACTORS[today]
    candidates: List[dict] = []
    for row_i, row in enumerate(rows):
        if row_i == target_pos:
            continue
        if row.get("level_num") is None or multichain._is_utage(row):
            continue
        level = float(row.get("level_num") or 0.0)
        if level < collect_floor - 1e-9 or level > target_level + 1e-9:
            continue
        if not allow_any_target_level and level >= target_level - 1e-9:
            continue
        similarity = _whole_chart_similarity(target, row)
        if similarity < 0.28:
            continue
        metrics = _candidate_metrics(profile, stats, row, similarity, weights)
        if metrics["trainability"] <= 0.0:
            continue
        candidate = dict(row)
        candidate.update(metrics)
        candidate["similarity"] = similarity
        candidate["_sim"] = similarity
        candidate["_row_index"] = row_i
        candidates.append(candidate)
    want = max(2, int(steps) - (2 if today == "light" else 0))
    pick = None
    used_plan = None
    for plan in plans:
        allow_plan_target = (
            bool(allow_target_level) if allow_target_level is not None
            else _target_level_allowed(rows, target_pos, target_level, None,
                                       float(plan["floor"]), int(steps))
        )
        pass_hit = (MIN_HIT_NEAR if float(plan["floor"]) >= target_level - 0.25 - 1e-9
                    else MIN_HIT)
        attempt = _pick_by_band(candidates, target_level, want, band, float(plan["floor"]),
                                allow_plan_target, bool(plan["allow_fill"]), pass_hit,
                                session_capacity=session_capacity)
        if plan["allow_fill"] or attempt["ok"]:
            pick = attempt
            used_plan = plan
            break
    if pick is None:
        plan = plans[-1]
        pick = _pick_by_band(candidates, target_level, want, band, float(plan["floor"]),
                             bool(allow_any_target_level), bool(plan["allow_fill"]), MIN_HIT,
                             session_capacity=session_capacity)
        used_plan = plan
    selected = _select_and_schedule(pick["selected"], target_step, want, profile, session_capacity, today)
    steps_out = []
    sims = []
    hits = []
    for step in selected["path"]:
        is_target = bool(step.get("is_target"))
        item = {
            "index": step.get("_row_index") if not is_target else target_pos,
            "chart_id": step.get("chart_id"),
            "song_id": step.get("song_id"),
            "title": step.get("title"),
            "difficulty_name": step.get("difficulty_name"),
            "level": step.get("level"),
            "level_num": float(step.get("level_num") or 0.0),
            "coarse_class": step.get("coarse_class"),
            "is_target": is_target,
            "similarity": 1.0 if is_target else round(float(step.get("similarity") or 0.0), 4),
            "role": step.get("role") or "",
            "stamina_cost": round(float(step.get("stamina_cost") or 0.0), 4),
            "stamina_band": step.get("stamina_band") or stamina_band(float(step.get("stamina_cost") or 0.0)),
            "weakness": round(float(step.get("weakness") or 0.0), 4),
            "trainability": round(float(step.get("trainability") or 0.0), 4),
            "hit_score": round(float(step.get("hit_score") or 0.0), 4),
            "current_achievement": step.get("current_achievement"),
            "predicted_achievement": step.get("predicted_achievement"),
            "buffer": round(float(step.get("buffer") or 0.0), 4),
        }
        if not is_target:
            sims.append(float(step.get("similarity") or 0.0))
            hits.append(float(step.get("hit_score") or 0.0))
        steps_out.append(item)
    path = selected["path"]
    total_duration = sum(_f(step, "duration") for step in path)
    total_notes = sum(int(_f(step, "total_notes")) for step in path)
    costs = [float(step.get("stamina_cost") or 0.0) for step in path]
    tags = [{"name": str(tag), "value": 0.0} for tag in (target.get("top_fine_tags") or [])[:4]]
    final_candidates = [step for step in path if not step.get("is_target")]
    comfort_count = sum(
        1 for step in final_candidates
        if band["comfort_low"] - 1e-9 <= float(step.get("level_num") or 0.0) <= band["comfort_high"] + 1e-9
        and float(step.get("level_num") or 0.0) >= float(used_plan["floor"]) - 1e-9
    )
    challenge_count = sum(
        1 for step in final_candidates
        if float(step.get("level_num") or 0.0) > band["comfort_high"] + 1e-9
    )
    suggestion_fallback = bool(
        plan_info["mode"] == "suggested" and len(plans) > 1
        and used_plan.get("source") == "ability"
    )
    chain = {
        "model": MODEL_ID,
        "label": "整谱单链（V2）",
        "tags": tags,
        "segments": [],
        "representative": {},
        "steps": len(steps_out),
        "requested_steps": int(steps),
        "wanted_steps": int(want),
        "min_gap": 0.0,
        "max_gap": 1.6,
        "average_similarity": round(statistics.mean(sims), 4) if sims else 0.0,
        "average_hit": round(statistics.mean(hits), 4) if hits else 0.0,
        "average_weakness": round(statistics.mean(float(s.get("weakness") or 0.0) for s in steps_out[:-1]), 4) if steps_out[:-1] else 0.0,
        "average_trainability": round(statistics.mean(float(s.get("trainability") or 0.0) for s in steps_out[:-1]), 4) if steps_out[:-1] else 0.0,
        "total_duration": round(total_duration, 1),
        "total_notes": total_notes,
        "average_nps": round(statistics.mean(_f(step, "notes_per_sec") for step in path), 2),
        "peak_density_2s": round(max((_f(step, "peak_density_2s") for step in path), default=0.0), 1),
        "stamina_load": round(sum(costs), 2),
        "load_capacity": round(session_capacity, 2),
        "session_count": len(selected["sessions"]),
        "split_recommended": len(selected["sessions"]) > 1,
        "sessions": selected["sessions"],
        "ability_band": band,
        "comfort_low": band["comfort_low"],
        "comfort_high": band["comfort_high"],
        "comfort_count": comfort_count,
        "challenge_count": challenge_count + 1,
        "target_challenge": 1,
        "distribution": {
            "comfort": comfort_count,
            "challenge": challenge_count + 1,
            "target": 1,
            "total": len(steps_out),
        },
        "floor_used": round(float(used_plan["floor"]), 2),
        "min_level_mode": plan_info["mode"],
        "suggestion_fallback": suggestion_fallback,
        "path": steps_out,
    }
    return {
        "ok": True,
        "model": MODEL_ID,
        "target": {
            "chart_id": target_id,
            "title": target.get("title"),
            "difficulty_name": target.get("difficulty_name"),
            "level": target.get("level"),
            "level_num": target_level,
            "duration": float(target.get("duration") or 0.0),
            "index": target_pos,
        },
        "segment_count": 0,
        "chain_count": 1,
        "chains": [chain],
        "skipped": [],
        "settings": {
            "steps": int(steps),
            "min_level": float(min_level or 0.0),
            "min_gap": 0.0,
            "max_gap": 1.6,
        },
        "today_stamina": today,
        "weights": dict(weights),
        "session_load_capacity": round(session_capacity, 2),
        "stamina_profile": public_profile(profile),
        "ability_band": band,
        "min_level_mode": plan_info["mode"],
        "min_level_suggestion": plan_info["suggestion"],
        "min_level_suggestion_floor": round(float(plan_info["suggestion_floor"]), 2),
        "min_level_locked": bool(lock_min_level),
        "suggestion_fallback": bool(chain.get("suggestion_fallback")),
    }
