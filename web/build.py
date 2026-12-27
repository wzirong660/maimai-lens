#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild the offline data files used by the 舞萌链路 PWA.

Reads (read-only):
    data/features.jsonl
    data/regions.json       (per-chart CN/JP/INTL/US availability)
    taxonomy constants from maimai_lens/taxonomy.py

Writes:
    pwa/data/charts.json   trimmed chart records
    pwa/data/taxonomy.js   tag names / weights / display metadata
    pwa/data/version.js    content hash used as the service-worker cache version

Run from anywhere:
    python3 pwa/build.py
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

PWA = Path(__file__).resolve().parent
ROOT = PWA.parent
sys.path.insert(0, str(ROOT))

from maimai_lens.audio import cue_id_for_row  # noqa: E402
from maimai_lens.taxonomy import (  # noqa: E402
    COARSE_CLASS_NAMES,
    FINE_GROUP_BY_TAG,
    FINE_TAG_NAMES,
    GROUP_ORDER,
    GROUP_WEIGHTS,
    VECTOR_NAMES,
    VECTOR_WEIGHTS,
)

# Kept in sync with analysis/path.py.  path.py defines MISSING_TAG_THRESHOLD=0.15
# but its report code actually compares against REPORT_COMMON_TAG_THRESHOLD for
# both common and missing tags; the UI mirrors that behaviour so that the
# raputa path report is reproduced exactly.
# Files whose content must invalidate the service-worker cache.  Data files are
# hashed separately below; B50's live API is deliberately not cached.
SHELL_FILES = [
    "index.html",
    "style.css",
    "path.js",
    "b50.js",
    "b50poster.js",
    "poster.js",
    "chaintree.js",
    "vendor/jsqr.js",
    "vendor/leaflet/leaflet.js",
    "vendor/leaflet/leaflet.css",
    "vendor/leaflet/images/layers.png",
    "vendor/leaflet/images/layers-2x.png",
    "vendor/leaflet/images/marker-icon.png",
    "vendor/leaflet/images/marker-icon-2x.png",
    "vendor/leaflet/images/marker-shadow.png",
    "vendor/leaflet/LICENSE",
    "arcadetools.js",
    "arcades.js",
    "audio.js",
    "app.js",
    "manifest.webmanifest",
    "sw.js",
    "icons/icon-192.png",
    "icons/icon-512.png",
    "icons/apple-touch-icon.png",
    "icons/favicon-32.png",
]

ALGORITHM_META = {
    "simCosWeight": 0.85,
    "simJaccardWeight": 0.15,
    "topTags": 10,
    "commonTagThreshold": 0.30,
    "reportCommonTagThreshold": 0.25,
    "missingTagThreshold": 0.15,
    "minLevelGap": 0.45,
    "maxLevelGap": 1.10,
    "suppressTags": ["持续时间"],
    "tierLabels": [
        "同粗类或共享≥3个目标Top10细标签",
        "共享≥2个目标Top10细标签",
        "共享≥1个目标Top10细标签",
        "仅按相似度（放宽主配置约束）",
    ],
}


def build_charts() -> list[dict]:
    charts = []
    import os
    data_dir = Path(os.environ.get("MAIMAI_LENS_DATA", ROOT / "data"))
    artists = _load_meta_artists(data_dir)
    source = data_dir / "features.jsonl"
    region_map = {}
    region_path = data_dir / "regions.json"
    if region_path.is_file():
        with region_path.open(encoding="utf-8") as rf:
            region_map = (json.load(rf).get("charts") or {})
    else:
        print("warning: %s missing; chart region labels will be empty" % region_path)
    with source.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            try:
                charts.append(
                    {
                        "chart_id": row["chart_id"],
                        "song_id": row["song_id"],
                        "cue_id": cue_id_for_row(row),
                        "title": row["title"],
                        "regions": list((region_map.get(str(row["chart_id"])) or {}).get("regions") or []),
                        "difficulty_name": row["difficulty_name"],
                        "difficulty": row["difficulty"],
                        "level": row["level"],
                        "level_num": row["level_num"],
                        "coarse_class": row["coarse_class"],
                        "vector": [round(float(v), 3) for v in row["vector"]],
                        "active_tags": row["active_tags"],
                        "top_fine_tags": row["top_fine_tags"],
                        "artist": artists.get(_music_id_for_row(row), "") or "",
                        "category": row.get("category") or "",
                        "charter": ((row.get("charter") or "").strip() if (row.get("charter") or "").strip() not in ("", "-") else ""),
                        "version": row.get("version") or "",
                        "bpm": row.get("bpm"),
                        "bpm_min": row.get("bpm_min"),
                        "bpm_max": row.get("bpm_max"),
                        "bpm_changes": row.get("bpm_changes"),
                        "fine_tags": {
                            name: value
                            for name, value in row["fine_tags"].items()
                            if value >= 0.01
                        },
                        "notes_per_sec": row["notes_per_sec"],
                        "peak_density_2s": row["peak_density_2s"],
                        "duration": round(float(row["duration"]), 3),
                        "total_notes": row["total_notes"],
                        "tap": row["tap"],
                        "hold": row["hold"],
                        "slide": row["slide"],
                        "touch": row["touch"],
                        "break": row["break"],
                    }
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise SystemExit("bad features.jsonl line %d: %s" % (line_no, exc))
    return charts



def _load_meta_artists(data_dir: Path) -> dict:
    """Map music id -> artist from the optional compressed music metadata."""
    path = data_dir / "region_sources" / "meta.compacted.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    artists = {}
    for item in payload.get("musics") or []:
        try:
            artists[int(item[0])] = str(item[2] or "")
        except (IndexError, TypeError, ValueError):
            continue
    return artists


def _music_id_for_row(row: dict):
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


def dump_json(path: Path, obj) -> bytes:
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    data = text.encode("utf-8")
    path.write_bytes(data)
    return data


def write_taxonomy_js(path: Path) -> bytes:
    payload = {
        "fineTags": FINE_TAG_NAMES,
        "fineTagGroups": FINE_GROUP_BY_TAG,
        "groupOrder": GROUP_ORDER,
        "groupWeights": GROUP_WEIGHTS,
        "vectorNames": VECTOR_NAMES,
        "vectorWeights": VECTOR_WEIGHTS,
        "coarseClasses": COARSE_CLASS_NAMES,
        "algorithm": ALGORITHM_META,
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    text = (
        "/* AUTO-GENERATED by pwa/build.py from analysis/taxonomy.py. Do not edit. */\n"
        "(function (root) {\n"
        "  'use strict';\n"
        "  var TAXONOMY = " + body + ";\n"
        "  if (typeof module === 'object' && module.exports) module.exports = TAXONOMY;\n"
        "  root.MAIMAI_TAXONOMY = TAXONOMY;\n"
        "})(typeof globalThis !== 'undefined' ? globalThis : this);\n"
    )
    data = text.encode("utf-8")
    path.write_bytes(data)
    return data


def main() -> None:
    data_dir = PWA / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    charts = build_charts()
    charts_bytes = dump_json(data_dir / "charts.json", charts)
    gz_bytes = gzip.compress(charts_bytes, compresslevel=9, mtime=0)
    (data_dir / "charts.json.gz").write_bytes(gz_bytes)
    taxonomy_bytes = write_taxonomy_js(data_dir / "taxonomy.js")
    import os, shutil
    source_data = Path(os.environ.get("MAIMAI_LENS_DATA", ROOT / "data"))
    alias_src = source_data / "aliases.json"
    web_alias = data_dir / "aliases.json"
    if alias_src.exists() and alias_src.resolve() != web_alias.resolve():
        shutil.copyfile(alias_src, web_alias)
    alias_path = web_alias
    alias_bytes = alias_path.read_bytes() if alias_path.exists() else b"{}"

    shell = []
    for name in SHELL_FILES:
        asset = PWA / name
        if not asset.exists():
            raise SystemExit("missing app-shell file: %s" % asset)
        shell.append(name.encode("utf-8") + b"\0" + asset.read_bytes())
    digest = hashlib.sha256(charts_bytes + taxonomy_bytes + alias_bytes + b"".join(shell)).hexdigest()[:12]
    version_js = (
        "/* AUTO-GENERATED by pwa/build.py. Do not edit. */\n"
        "self.MAIMAI_VERSION = %s;\n" % json.dumps(digest)
    )
    (data_dir / "version.js").write_text(version_js, encoding="utf-8")

    print("charts:", len(charts))
    print("charts.json: %.2f MB raw" % (len(charts_bytes) / 1e6))
    print("charts.json.gz: %.2f MB" % (len(gz_bytes) / 1e6))
    print("taxonomy.js: %.1f KB" % (len(taxonomy_bytes) / 1024))
    print("version:", digest)
    print("wrote:", data_dir / "charts.json")
    print("wrote:", data_dir / "charts.json.gz")
    print("wrote:", data_dir / "taxonomy.js")
    print("wrote:", data_dir / "version.js")


if __name__ == "__main__":
    main()
