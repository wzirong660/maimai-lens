# -*- coding: utf-8 -*-
"""Practice guidance for the analysis page.

This module deliberately reuses the existing chain V2 candidate selection,
ability band and similarity model.  It does not introduce a ranking formula:
it only filters chain-V2's lower candidates to the target's configuration,
and orchestrates them into compact practice cards.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence

from . import chain_v2
from .taxonomy import FINE_GROUP_BY_TAG

GROUP_DISPLAY = {"体能": "耐力", "手": "手序"}
GROUP_PHRASES = {
    "节奏": "变速、Swing、连打等节奏变化容易掉分",
    "双押": "单双押、双押带滑、纵连等同时按下容易掉分",
    "滑键": "长滑、折线、画圈等滑条配置容易掉分",
    "楼梯": "上/下/折返、换手楼梯容易掉分",
    "交互": "单/双交互、顺逆时针交互容易掉分",
    "触摸": "触摸单点/双点、触摸+滑容易掉分",
    "耐力": "长谱、高密度、休息段、长条耐力等耐力配置容易掉分",
    "手序": "单手、跨手、反手、换手、跳跃等手部安排容易掉分",
}


def _is_cn(row: dict) -> bool:
    return "cn" in (row.get("regions") or [])


def _group_display(raw_group: str) -> str:
    text = str(raw_group or "")
    return GROUP_DISPLAY.get(text, text)


def _group_for_tag(tag: str) -> str:
    return _group_display(FINE_GROUP_BY_TAG.get(str(tag), ""))


def _target_tags(target: dict) -> List[str]:
    tags = [str(tag) for tag in (target.get("top_fine_tags") or [])]
    if tags:
        return tags[:10]
    return [str(tag) for tag in (target.get("active_tags") or [])][:10]


def _practice_brief(step: dict, chart: dict, target: dict) -> dict:
    fine = chart.get("fine_tags") or {}
    target_tags = _target_tags(target)
    shared = [tag for tag in target_tags if float(fine.get(tag) or 0.0) > 0.2]
    if not shared:
        shared = [tag for tag in (chart.get("top_fine_tags") or []) if tag in (target.get("active_tags") or [])][:3]
    level = float(step.get("level_num") or chart.get("level_num") or 0.0)
    target_level = float(target.get("level_num") or 0.0)
    return {
        "chart_id": str(chart.get("chart_id") or step.get("chart_id") or ""),
        "song_id": str(chart.get("song_id") or step.get("song_id") or ""),
        "title": chart.get("title") or step.get("title") or "",
        "difficulty_name": chart.get("difficulty_name") or step.get("difficulty_name") or "",
        "level": float(chart.get("level_num") or level),
        "level_num": level,
        "similarity": round(float(step.get("similarity") or 0.0), 3),
        "shared_tags": shared[:4],
        "level_gap": round(target_level - level, 1),
        "current_achievement": step.get("current_achievement"),
        "trainability": round(float(step.get("trainability") or 0.0), 3),
        "regions": list(chart.get("regions") or []),
    }


def lower_practice(target: dict, profile: dict, cn_rows: Sequence[dict],
                   by_id: Dict[str, dict], stats: dict,
                   kind: str = "true", limit: int = 3) -> dict:
    """Return 2-3 lower, CN, target-related charts from chain V2."""
    if not target:
        return {"practice": [], "practice_note": "找不到目标谱面"}
    if not _is_cn(target):
        return {"practice": [], "practice_note": "目标不在国服，未生成 CN 下位练习"}
    target_level = float(target.get("level_num") or 0.0)
    if target_level <= 1.0:
        return {"practice": [], "practice_note": "目标定数太低，暂无合适下位"}
    try:
        result = chain_v2.build_single_v2(
            cn_rows, target, profile, steps=8, stats=stats, today="standard"
        )
        path = ((result.get("chains") or [{}])[0].get("path") or [])
    except Exception:
        return {"practice": [], "practice_note": "暂无合适下位"}

    candidates = []
    seen = set()
    for step in path:
        if step.get("is_target"):
            continue
        chart_id = str(step.get("chart_id") or "")
        if not chart_id or chart_id in seen:
            continue
        chart = by_id.get(chart_id)
        if not chart or not _is_cn(chart):
            continue
        level = float(step.get("level_num") or chart.get("level_num") or 0.0)
        if level >= target_level - 1e-9:
            continue
        if target_level - level > 1.5 + 1e-9:
            continue
        current = step.get("current_achievement")
        if current is not None and float(current) >= 100.5:
            continue
        seen.add(chart_id)
        brief = _practice_brief(step, chart, target)
        candidates.append(brief)

    if not candidates:
        return {"practice": [], "practice_note": "暂无合适下位"}

    related = [item for item in candidates if item.get("shared_tags")]
    if len(related) >= 2:
        candidates = related

    def sort_key(item):
        shared = len(item.get("shared_tags") or [])
        if kind == "no_practice":
            # No-practice targets: establish the same configuration at a
            # lower, comfortable level first.
            return (-shared, item.get("level_num") or 0.0, -(item.get("similarity") or 0.0))
        # True stuck targets: follow the target's configuration most closely.
        return (-shared, -(item.get("similarity") or 0.0), item.get("level_num") or 0.0)

    candidates.sort(key=sort_key)
    practice = candidates[:limit]
    if not practice:
        return {"practice": [], "practice_note": "暂无合适下位"}
    note = "" if len(practice) >= 2 else "仅找到 1 首合适下位"
    return {"practice": practice, "practice_note": note}


def _weak_config_seeds(weak_rows: Sequence[dict], limit: int = 3) -> List[dict]:
    """Group the most-negative fine tags by the existing ability/fine group."""
    ordered = sorted(weak_rows, key=lambda row: float(row.get("res") or 0.0))
    seeds = []
    seen_groups = set()
    for row in ordered:
        if float(row.get("res") or 0.0) >= 0:
            continue
        group = _group_for_tag(row.get("tag") or "")
        if not group or group in seen_groups:
            continue
        siblings = [
            item for item in ordered
            if float(item.get("res") or 0.0) < 0 and _group_for_tag(item.get("tag") or "") == group
        ]
        if not siblings:
            continue
        weight = sum(float(item.get("weight") or 0.0) for item in siblings)
        group_res = (
            sum(float(item.get("res") or 0.0) * float(item.get("weight") or 0.0) for item in siblings) / weight
            if weight else float(row.get("res") or 0.0)
        )
        seeds.append({
            "label": str(row.get("tag") or ""),
            "group": group,
            "summary": GROUP_PHRASES.get(group, "这个配置相对同谱面参考偏低"),
            "res": round(float(row.get("res") or 0.0), 3),
            "group_res": round(group_res, 3),
            "weight": round(weight, 1),
            "tags": [
                {
                    "tag": str(item.get("tag") or ""),
                    "res": round(float(item.get("res") or 0.0), 3),
                    "weight": round(float(item.get("weight") or 0.0), 1),
                    "count": int(item.get("count") or 0),
                }
                for item in siblings[:4]
            ],
        })
        seen_groups.add(group)
        if len(seeds) >= limit:
            break
    return seeds


def build_weak_configs(weak_rows: Sequence[dict], quadrant_rows: Sequence[dict],
                       by_id: Dict[str, dict], cn_rows: Sequence[dict],
                       profile: dict, stats: dict,
                       practice_cache: Optional[dict] = None,
                       limit: int = 3) -> List[dict]:
    """Build compact weak-config cards with 2-3 CN practice charts.

    Practice charts come from the same chain-V2 lower-practice pool used by
    the true-stuck/no-practice cards.  They must directly contain the
    configuration's top weak tag (sibling tags are the fallback), so the
    recommendation is about this weakness rather than an unrelated low chart.
    """
    cache = practice_cache if practice_cache is not None else {}
    seeds = _weak_config_seeds(weak_rows, limit=limit)
    configs = []
    used_practice = set()

    def practice_with_match(item: dict, matches: Sequence[str]) -> dict:
        row = dict(item)
        row["shared_tags"] = list(matches)[:4]
        return row

    for seed in seeds:
        top_tag = seed["label"]
        group_tags = [item["tag"] for item in seed["tags"]]
        top_rows = []
        group_rows = []
        seen = set()
        for cached in cache.values():
            for item in (cached.get("practice") or []):
                chart_id = str(item.get("chart_id") or "")
                if not chart_id or chart_id in seen:
                    continue
                chart = by_id.get(chart_id)
                if not chart or not _is_cn(chart):
                    continue
                fine = chart.get("fine_tags") or {}
                top_matches = [top_tag] if float(fine.get(top_tag) or 0.0) > 0.2 else []
                group_matches = [
                    tag for tag in group_tags if float(fine.get(tag) or 0.0) > 0.2
                ]
                if top_matches:
                    top_rows.append(practice_with_match(item, top_matches))
                    seen.add(chart_id)
                elif group_matches:
                    group_rows.append(practice_with_match(item, group_matches))
                    seen.add(chart_id)

        rows = top_rows if len(top_rows) >= 2 else group_rows
        if not rows:
            # Fallback: inspect a few played targets with the configuration and
            # use their chain-V2 lower pool.  This covers accounts whose weak
            # configs do not appear in the top true-stuck/no-practice cards.
            extra_seen = set()
            for record in quadrant_rows:
                chart = by_id.get(str(record.get("chart_id") or ""))
                if not chart or not _is_cn(chart):
                    continue
                fine = chart.get("fine_tags") or {}
                if float(fine.get(top_tag) or 0.0) <= 0.2:
                    continue
                chart_id = str(chart.get("chart_id") or "")
                if chart_id in extra_seen or chart_id in cache:
                    continue
                extra_seen.add(chart_id)
                practice = lower_practice(chart, profile, cn_rows, by_id, stats, kind="config")
                cache[chart_id] = practice
                for item in (practice.get("practice") or []):
                    candidate = by_id.get(str(item.get("chart_id") or ""))
                    if candidate and float((candidate.get("fine_tags") or {}).get(top_tag) or 0.0) > 0.2:
                        rows.append(practice_with_match(item, [top_tag]))
                if len(rows) >= 3:
                    break

        # Prefer charts that are comfortable/ trainable in chain V2, then the
        # highest-level of those (still below their source target).
        rows.sort(key=lambda item: (
            -(float(item.get("trainability") or 0.0)),
            -(float(item.get("level_num") or 0.0)),
            -(float(item.get("similarity") or 0.0)),
            str(item.get("chart_id") or ""),
        ))
        preferred = [
            item for item in rows
            if str(item.get("chart_id") or "") not in used_practice
        ]
        practice = (preferred if len(preferred) >= 2 else rows)[:3]
        used_practice.update(str(item.get("chart_id") or "") for item in practice)
        config = {
            "label": seed["label"],
            "group": seed["group"],
            "summary": seed["summary"],
            "res": seed["res"],
            "group_res": seed.get("group_res", seed["res"]),
            "weight": seed["weight"],
            "tags": seed["tags"],
            "practice": practice,
            "practice_note": "" if practice else "暂无合适练习谱面",
        }
        configs.append(config)
    return configs
