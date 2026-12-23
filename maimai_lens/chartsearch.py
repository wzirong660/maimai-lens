# -*- coding: utf-8 -*-
"""Server-side chart search over the CN library with explicit metadata gaps.

Feature rows are the canonical chart records.  Artist is joined from the
optional maimai music metadata; missing fields stay missing.  CN database
songs that have no feature rows (currently 12025) become catalog-only rows:
title/artist/category/version are searchable, but BPM and constant/level are
never invented.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import paths, regions, scores


class CatalogUnavailable(RuntimeError):
    pass


def _norm(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"\[(?:DX|SD|宴)\]", "", text)
    return re.sub(r"[\s　.!！?？,，、'\"`’‘:：()（）\[\]【】/・\-_]", "", text).casefold()


def _music_id(row: dict):
    try:
        song_id = int(row.get("song_id"))
    except (TypeError, ValueError):
        return None
    title = str(row.get("title") or "")
    if title.endswith("[DX]"):
        return song_id - 10000
    if title.endswith("[SD]") or title.endswith("[宴]"):
        return song_id
    return song_id


def _meta_artists(data_dir: Path) -> dict:
    path = data_dir / "region_sources" / "meta.compacted.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for item in payload.get("musics") or []:
        try:
            out[int(item[0])] = str(item[2] or "")
        except (TypeError, ValueError):
            continue
    return out


def _cn_db(data_dir: Path) -> list[dict]:
    path = data_dir / "region_sources" / "maidata.json"
    if not path.is_file():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return rows if isinstance(rows, list) else []


def _stats_songs(data_dir: Path) -> set[str]:
    path = data_dir / "chart_stats.json"
    if not path.is_file():
        return set()
    try:
        charts = (json.loads(path.read_text(encoding="utf-8")) or {}).get("charts") or {}
    except (OSError, ValueError):
        return set()
    return {str(k) for k in charts.keys()}


def _aliases(data_dir: Path) -> dict:
    path = data_dir / "aliases.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def build_catalog(rows, data_dir=None) -> list[dict]:
    """Return searchable chart records plus catalog-only CN songs."""
    data_dir = Path(data_dir or paths.DATA_DIR)
    artists = _meta_artists(data_dir)
    stats_songs = _stats_songs(data_dir)
    alias_map = _aliases(data_dir)
    out = []
    seen_chart_ids = set()
    duplicates = 0
    for index, row in enumerate(rows):
        chart_key = str(row.get("chart_id") or "")
        if chart_key and chart_key in seen_chart_ids:
            duplicates += 1
            continue
        if chart_key:
            seen_chart_ids.add(chart_key)
        song_id = str(row.get("song_id") or "")
        artist = artists.get(_music_id(row), "") if _music_id(row) is not None else ""
        out.append({
            "kind": "chart",
            "index": index,
            "chart_id": row.get("chart_id"),
            "song_id": song_id,
            "title": row.get("title") or "",
            "artist": artist or "",
            "category": row.get("category") or "",
            "charter": (str(row.get("charter") or "").strip() if str(row.get("charter") or "").strip() not in ("", "-") else ""),
            "version": row.get("version") or "",
            "bpm": row.get("bpm"),
            "bpm_min": row.get("bpm_min"),
            "bpm_max": row.get("bpm_max"),
            "difficulty_name": row.get("difficulty_name") or "",
            "difficulty": row.get("difficulty"),
            "level": row.get("level") or "",
            "level_num": row.get("level_num"),
            "regions": list(row.get("regions") or []),
            "stats_missing": song_id not in stats_songs,
            "missing_features": False,
            "aliases": list(alias_map.get(song_id) or []) if isinstance(alias_map.get(song_id), list) else [],
        })
    # A CN database song with no feature rows is searchable as a catalog-only
    # record.  It never contributes a numeric constant or BPM.
    feature_titles = {_norm(r.get("title")) for r in rows}
    for item in _cn_db(data_dir):
        title = str(item.get("title") or "")
        if not title or _norm(title) in feature_titles:
            continue
        overridden = next((sid for sid, t in scores.TITLE_OVERRIDES.items() if _norm(t) == _norm(title)), None)
        levels = [
            item.get("dx_lev_bas"), item.get("dx_lev_adv"),
            item.get("dx_lev_exp"), item.get("dx_lev_mas"),
        ]
        level_text = [str(v) for v in levels if v not in (None, "")]
        out.append({
            "kind": "missing",
            "index": None,
            "chart_id": None,
            "song_id": str(overridden) if overridden is not None else "",
            "title": title,
            "artist": str(item.get("artist") or ""),
            "category": str(item.get("category") or ""),
            "charter": "",
            "version": str(item.get("version") or ""),
            "bpm": None,
            "bpm_min": None,
            "bpm_max": None,
            "difficulty_name": "",
            "difficulty": None,
            "level": "",
            "level_num": None,
            "level_labels": level_text,
            "regions": ["cn"],
            "stats_missing": (str(overridden) not in stats_songs) if overridden is not None else None,
            "missing_features": True,
            "aliases": [],
        })
    return out


def _number(value, name):
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("%s 必须是数字" % name)


def _meta_norm(value) -> str:
    return unicodedata.normalize("NFKC", str(value or "")).strip().casefold()


def _same_meta(value, needle) -> bool:
    return _meta_norm(value) == _meta_norm(needle)


def _bpm_matches(row, bpm_min, bpm_max):
    low = row.get("bpm_min")
    high = row.get("bpm_max")
    if low is not None and high is None:
        high = low
    if high is not None and low is None:
        low = high
    if low is None or high is None:
        return False
    try:
        low = float(low); high = float(high)
    except (TypeError, ValueError):
        return False
    if bpm_min is not None and high < bpm_min:
        return False
    if bpm_max is not None and low > bpm_max:
        return False
    return True


def search(catalog, *, q="", region="cn", difficulty="", artist="", charter="", version="",
           category="", bpm_min=None, bpm_max=None, level_min=None, level_max=None,
           chart_stats=None, page=1, page_size=80) -> dict:
    region = regions.normalize_mode(region)
    bpm_min = _number(bpm_min, "BPM 下限")
    bpm_max = _number(bpm_max, "BPM 上限")
    level_min = _number(level_min, "定数下限")
    level_max = _number(level_max, "定数上限")
    if bpm_min is not None and bpm_max is not None and bpm_min > bpm_max:
        raise ValueError("BPM 下限不能大于上限")
    if level_min is not None and level_max is not None and level_min > level_max:
        raise ValueError("定数下限不能大于上限")
    q = (q or "").strip().lower()
    difficulty = (difficulty or "").strip()
    out = []
    for row in catalog:
        if region != "all" and region not in (row.get("regions") or []):
            continue
        if q:
            hay = [row.get("title"), row.get("song_id"), row.get("chart_id")] + (row.get("aliases") or [])
            if q not in "\n".join(str(v or "") for v in hay).lower():
                continue
        if difficulty and row.get("difficulty_name") != difficulty:
            continue
        if str(artist or "").strip() and not _same_meta(row.get("artist"), artist):
            continue
        if str(charter or "").strip() and not _same_meta(row.get("charter"), charter):
            continue
        if str(version or "").strip() and not _same_meta(row.get("version"), version):
            continue
        if str(category or "").strip() and not _same_meta(row.get("category"), category):
            continue
        if bpm_min is not None or bpm_max is not None:
            if not _bpm_matches(row, bpm_min, bpm_max):
                continue
        if level_min is not None or level_max is not None:
            try:
                lv = float(row.get("level_num"))
            except (TypeError, ValueError):
                continue
            if level_min is not None and lv < level_min:
                continue
            if level_max is not None and lv > level_max:
                continue
        out.append(row)
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 80)))
    total = len(out)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    return {
        "ok": True,
        "total": total,
        "charts": sum(1 for row in out if row.get("kind") == "chart"),
        "missing": sum(1 for row in out if row.get("kind") == "missing"),
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "region": region,
        "items": out[start:start + page_size],
        "catalog_total": len(catalog),
    }


def load_catalog(rows, data_dir=None):
    return build_catalog(rows, data_dir=data_dir)
