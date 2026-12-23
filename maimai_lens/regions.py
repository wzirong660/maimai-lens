# -*- coding: utf-8 -*-
"""Region availability for charts: CN / JP / international / US.

Availability comes from maimai_music_metadata's per-chart ``availableRegions``.
CN is additionally cross-checked against the CrazyKidCN CN song database.  A
chart is only considered CN when the CN database has the matching SD/DX chart
and difficulty slot.  Utage has no difficulty fields in the CN database, so its
CN availability is deliberately not trusted (it stays available in JP/intl/US
when metadata says so, but not in CN).

This module is the single runtime source for region checks.  Rows loaded from
features are annotated with ``regions`` so callers can pass already-filtered
rows into the chain search code.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

from . import chain, paths

REGION_ORDER = ("cn", "jp", "intl", "us")
REGION_LABELS = {
    "cn": "国服",
    "jp": "日服",
    "intl": "国际服",
    "us": "美服",
}
REGION_MODES = ("cn", "jp", "intl", "us", "all")
REGION_MODE_LABELS = {
    "cn": "国服",
    "jp": "日服",
    "intl": "国际服",
    "us": "美服",
    "all": "全部",
}
DIFFICULTY_INDEX = {
    "Basic": 0,
    "Advanced": 1,
    "Expert": 2,
    "Master": 3,
    "Re:MASTER": 4,
}
DIFFICULTY_SLOTS = ("bas", "adv", "exp", "mas", "remas")


class RegionUnavailable(ValueError):
    """Target (or the selected query) is not available in the requested region."""


def normalize_mode(mode: Optional[str]) -> str:
    text = str(mode if mode is not None else "cn").strip().lower() or "cn"
    if text not in REGION_MODES:
        raise ValueError("区域模式只能是 cn / jp / intl / us / all")
    return text


def _norm(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return text


def _chart_type_and_music_id(row: dict):
    title = str(row.get("title") or "")
    song_id = str(row.get("song_id") or "").strip()
    try:
        numeric = int(song_id)
    except (TypeError, ValueError):
        return 3, None
    if title.endswith("[DX]"):
        return 1, numeric - 10000
    if title.endswith("[SD]"):
        return 0, numeric
    if title.endswith("[宴]"):
        return 2, numeric
    return 3, numeric


def _cn_entry_index(cn_rows: Iterable[dict]) -> dict:
    index = defaultdict(list)
    for row in cn_rows:
        index[_norm(row.get("title"))].append(row)
    return index


def _cn_match(index: dict, title: str, artist: str, chart_type: int, diff_index: int):
    """Return the matching CN database entry for a title/type/difficulty.

    CN database has no song IDs.  Matching uses exact normalized title, plus
    artist to disambiguate the only duplicate title (Link), then the chart-type
    level field.  No fuzzy title matching is used.
    """
    if chart_type not in (0, 1) or diff_index < 0 or diff_index >= len(DIFFICULTY_SLOTS):
        return None
    entries = index.get(_norm(title)) or []
    if not entries:
        return None
    if len(entries) > 1:
        if not artist:
            # Ambiguous title with no artist context: do not guess.
            return None
        exact = [r for r in entries if _norm(r.get("artist")) == _norm(artist)]
        if not exact:
            return None
        entries = exact
    prefix = "dx_lev_" if chart_type == 1 else "lev_"
    slot = DIFFICULTY_SLOTS[diff_index]
    for entry in entries:
        if entry.get(prefix + slot):
            return entry
    return None


def build_region_data(meta: dict, cn_rows: Iterable[dict], features_rows: Iterable[dict]) -> dict:
    """Build per-chart/song region data and statistics.

    This is intentionally pure (no network/filesystem) so tests and the build
    script use the same matching rules.
    """
    cn_rows = list(cn_rows)
    features_rows = list(features_rows)
    cn_index = _cn_entry_index(cn_rows)

    meta_music = {}
    meta_charts = {}
    for item in meta.get("musics") or []:
        music_id = int(item[0])
        meta_music[music_id] = item
        for chart in item[6]:
            meta_charts[(music_id, int(chart[0]), int(chart[1]))] = chart

    chart_map = {}
    songs = {}
    stats = defaultdict(int)
    status_counts = defaultdict(int)
    for row in features_rows:
        chart_id = str(row.get("chart_id"))
        chart_type, music_id = _chart_type_and_music_id(row)
        diff_name = str(row.get("difficulty_name") or "")
        diff_index = DIFFICULTY_INDEX.get(diff_name, -1) if chart_type in (0, 1) else 10
        if chart_type == 2:
            diff_index = 10

        meta_chart = None
        if music_id is not None:
            meta_chart = meta_charts.get((music_id, chart_type, diff_index))
        meta_item = meta_music.get(music_id) if music_id is not None else None
        metadata_found = meta_chart is not None
        metadata_regions = list(meta_chart[8] or []) if meta_chart else []

        cn_entry = None
        if chart_type in (0, 1) and diff_index in range(len(DIFFICULTY_SLOTS)):
            if meta_item:
                cn_entry = _cn_match(
                    cn_index, meta_item[1], meta_item[2], chart_type, diff_index,
                )
            else:
                clean_title = str(row.get("title") or "")
                clean_title = re.sub(r"\[(?:DX|SD|宴)\]$", "", clean_title)
                cn_entry = _cn_match(cn_index, clean_title, "", chart_type, diff_index)

        regions = set(metadata_regions)
        cn_db_found = cn_entry is not None if chart_type in (0, 1) else None
        if chart_type in (0, 1):
            # CN database is authoritative for CN on SD/DX: a metadata CN without
            # a CN chart is rejected; a CN database chart is accepted even if
            # metadata disagrees.
            if cn_db_found:
                regions.add("cn")
            else:
                regions.discard("cn")
        elif chart_type == 2:
            # Utage is not represented by difficulty fields in the CN database,
            # so never treat it as CN without an independent confirmation.
            regions.discard("cn")

        if metadata_found:
            if chart_type == 2:
                cn_status = "utage_unverified"
            elif cn_db_found:
                cn_status = "confirmed"
            elif "cn" in metadata_regions:
                cn_status = "rejected_by_cn_db"
            else:
                cn_status = "not_cn"
        else:
            if cn_db_found:
                cn_status = "cn_db_only"
            else:
                cn_status = "unknown"

        ordered = [region for region in REGION_ORDER if region in regions]
        info = {
            "regions": ordered,
            "metadata_regions": [r for r in REGION_ORDER if r in set(metadata_regions)],
            "cn_status": cn_status,
            "metadata_found": metadata_found,
            "cn_db_found": cn_db_found,
            "cn_removed": bool(metadata_regions and "cn" in metadata_regions and "cn" not in regions),
            "utage": chart_type == 2,
            "chart_type": {0: "sd", 1: "dx", 2: "utage"}.get(chart_type, "unknown"),
            "music_id": music_id,
        }
        chart_map[chart_id] = info

        if metadata_found:
            stats["metadata_found"] += 1
        else:
            stats["metadata_missing"] += 1
        if chart_type == 2:
            stats["utage"] += 1
            if metadata_found:
                stats["utage_metadata"] += 1
            else:
                stats["utage_unknown"] += 1
            if "cn" in metadata_regions:
                stats["utage_cn_unverified"] += 1
        if not ordered:
            stats["unknown_old"] += 1
        for region in ordered:
            stats["region_" + region] += 1
        status_counts[cn_status] += 1
        if info["cn_removed"]:
            stats["cn_removed"] += 1
        if "cn" in ordered:
            stats["cn"] += 1

        # Song-level union.  Metadata music id merges the SD/DX editions of the
        # same song; charts missing from metadata fall back to their feature
        # song id so they remain visible.
        song_key = "m:%s" % music_id if meta_item is not None else "f:%s" % row.get("song_id")
        song_title = meta_item[1] if meta_item is not None else str(row.get("title") or "")
        song = songs.setdefault(song_key, {
            "title": song_title,
            "regions": set(),
            "chart_count": 0,
            "metadata_found": bool(meta_item is not None),
        })
        song["regions"].update(ordered)
        song["chart_count"] += 1

    stats["total"] = len(features_rows)
    # Chart-level statistics count every feature row; unique-chart counts are
    # reported separately because eight feature rows share an existing chart_id.
    stats["cn"] = stats.get("region_cn", 0)
    stats["cn_unique"] = sum(1 for info in chart_map.values() if "cn" in info["regions"])
    stats["cn_verified"] = status_counts.get("confirmed", 0)
    stats["cn_db_only"] = status_counts.get("cn_db_only", 0)
    stats["cn_rejected"] = status_counts.get("rejected_by_cn_db", 0)
    stats["known_non_cn"] = stats["total"] - stats["cn"] - stats["unknown_old"]

    song_list = {}
    for key, item in songs.items():
        regions = [region for region in REGION_ORDER if region in item["regions"]]
        song_list[key] = {
            "title": item["title"],
            "regions": regions,
            "chart_count": item["chart_count"],
            "metadata_found": item["metadata_found"],
        }
    song_with_cn = sum(1 for item in song_list.values() if "cn" in item["regions"])
    stats["songs_total"] = len(song_list)
    stats["songs_with_cn"] = song_with_cn
    stats["songs_without_cn"] = len(song_list) - song_with_cn

    return {
        "schema": 1,
        "stats": dict(stats),
        "cn_status_counts": dict(status_counts),
        "charts": chart_map,
        "songs": song_list,
    }


# ---------------------------------------------------------------- runtime

@lru_cache(maxsize=4)
def _read_region_file(path_text: str) -> dict:
    path = Path(path_text)
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_region_data() -> dict:
    return _read_region_file(str(paths.REGIONS_JSON))


def reload_region_data() -> dict:
    _read_region_file.cache_clear()
    return load_region_data()


def load_region_map() -> dict:
    return load_region_data().get("charts") or {}


def region_info(chart_id) -> dict:
    return load_region_map().get(str(chart_id)) or {}


def chart_regions(chart_id) -> list:
    return list(region_info(chart_id).get("regions") or [])


def annotate_rows(rows: Iterable[dict]) -> list:
    """Attach ``regions`` to feature rows (idempotent)."""
    chart_map = load_region_map()
    for row in rows:
        info = chart_map.get(str(row.get("chart_id"))) or {}
        row["regions"] = list(info.get("regions") or [])
        row["region_status"] = info.get("cn_status") or "unknown"
    return list(rows)


def filter_rows(rows: Iterable[dict], mode: str = "cn") -> list:
    mode = normalize_mode(mode)
    rows = list(rows)
    if mode == "all":
        return rows
    return [row for row in rows if mode in (row.get("regions") or [])]


def region_labels(regions: Iterable[str]) -> list:
    return [REGION_LABELS[r] for r in REGION_ORDER if r in set(regions or [])]


def _unavailable_message(chart_id, mode: str, regions=None) -> str:
    if regions is None:
        regions = chart_regions(chart_id)
    available = [r for r in REGION_ORDER if r in set(regions or [])]
    labels = region_labels(available)
    mode_label = REGION_MODE_LABELS.get(mode, mode)
    if not available:
        return ("这首歌没有区域记录（未收录/旧谱），%s模式不会生成链条；"
                "可以切到全部再试。" % mode_label)
    if mode == "cn":
        if "jp" in available:
            return "这首歌国服没有（日服可用）；可以切到日服或全部再试。"
        if labels:
            return "这首歌国服没有（%s可用）；可以切到其他区域或全部再试。" % "、".join(labels)
        return "这首歌国服没有；可以切到其他区域或全部再试。"
    if mode_label not in labels:
        return "这首歌%s没有（%s可用）；可以切到其他区域或全部再试。" % (
            mode_label, "、".join(labels) or "其他区域",
        )
    return "这首歌当前区域不可用。"


def resolve_target(rows: Iterable[dict], query, difficulty, chart_id, mode: str = "cn"):
    """Resolve a target inside the requested region.

    Query-only searches pick a target from the region-filtered rows.  A
    chart_id is exact: if it exists but is not available in the region, raise a
    player-facing RegionUnavailable instead of silently falling back.
    """
    mode = normalize_mode(mode)
    rows = list(rows)
    if mode == "all":
        return chain.resolve_target(rows, query, difficulty, chart_id)
    scoped = filter_rows(rows, mode)
    try:
        return chain.resolve_target(scoped, query, difficulty, chart_id)
    except SystemExit:
        try:
            target, _ = chain.resolve_target(rows, query, difficulty, chart_id)
        except SystemExit:
            raise
        raise RegionUnavailable(_unavailable_message(target.get("chart_id"), mode))


def resolve_target_or_exit(rows, query, difficulty, chart_id, mode: str = "cn"):
    """CLI wrapper: print a concise Chinese error and exit instead of traceback."""
    try:
        return resolve_target(rows, query, difficulty, chart_id, mode)
    except RegionUnavailable as exc:
        raise SystemExit(str(exc))
