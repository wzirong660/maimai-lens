#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download and trim the public Arcadegent arcade snapshot into data/arcades/.

The Arcadegent dataset is MPL-2.0.  This script keeps the upstream LICENSE,
manifest and attribution alongside the derived, field-trimmed China file.
Run with --source to use an already-downloaded JSONL instead of the network.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "arcades"
REPO = "https://github.com/Vorest3679/Arcadegent"
BASE = "https://raw.githubusercontent.com/Vorest3679/Arcadegent/main/datasets/arcades"
URLS = {
    "arcades.jsonl": BASE + "/arcades.jsonl",
    "manifest.json": BASE + "/manifest.json",
    "LICENSE": BASE + "/LICENSE",
    "README.md": BASE + "/README.md",
}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "maimai-lens arcade-data-updater"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def machine_group(name: str) -> str:
    lower = (name or "").lower()
    if "maimai" in lower or "舞萌" in (name or ""):
        return "maimai"
    if "太鼓" in (name or ""):
        return "taiko"
    if "chunithm" in lower or "中二" in (name or ""):
        return "chunithm"
    if "sound voltex" in lower:
        return "sdvx"
    if "beatmania iidx" in lower:
        return "iidx"
    if "dancedancerevolution" in lower or lower == "ddr":
        return "ddr"
    if "jubeat" in lower:
        return "jubeat"
    if "wacca" in lower:
        return "wacca"
    if "オンゲキ" in (name or "") or "ongeki" in lower:
        return "ongeki"
    if "gitadora" in lower:
        return "gitadora"
    if "pump it up" in lower:
        return "piu"
    return "exact:" + (name or "").strip()


def trim(row: dict) -> dict:
    return {
        "id": row.get("id"),
        "source": row.get("source"),
        "name": row.get("name"),
        "name_pinyin": row.get("name_pinyin"),
        "address": row.get("address"),
        "transport": row.get("transport"),
        "province": row.get("province_name"),
        "city": row.get("city_name"),
        "county": row.get("county_name"),
        "province_code": row.get("province_code"),
        "city_code": row.get("city_code"),
        "county_code": row.get("county_code"),
        "coord_system": row.get("coord_system"),
        "longitude": row.get("longitude"),
        "latitude": row.get("latitude"),
        "opening_hours": row.get("opening_hours") or [],
        "start_time": row.get("start_time"),
        "end_time": row.get("end_time"),
        "price": row.get("price"),
        "updated_at": row.get("updated_at"),
        "country_code": row.get("country_code"),
        "arcades": [
            {
                "title_id": a.get("title_id"),
                "title_name": a.get("title_name"),
                "machine_group": machine_group(a.get("title_name") or ""),
                "quantity": a.get("quantity"),
                "version": a.get("version"),
                "coin": a.get("coin"),
            }
            for a in (row.get("arcades") or [])
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="local Arcadegent arcades.jsonl (offline update)")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    raw = {}
    for name, url in URLS.items():
        raw[name] = Path(args.source).read_bytes() if args.source and name == "arcades.jsonl" else fetch(url)
    upstream_manifest = json.loads(raw["manifest.json"].decode("utf-8"))
    expected = (((upstream_manifest.get("files") or {}).get("arcades.jsonl") or {}).get("sha256"))
    actual = hashlib.sha256(raw["arcades.jsonl"]).hexdigest()
    if expected and expected != actual:
        raise SystemExit("source sha256 mismatch: expected %s got %s" % (expected, actual))
    rows = [json.loads(line) for line in raw["arcades.jsonl"].decode("utf-8").splitlines() if line.strip()]
    cn = [r for r in rows if r.get("country_code") == "CN"]
    trimmed = [trim(r) for r in cn]
    out.parent.mkdir(parents=True, exist_ok=True)
    data_text = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in trimmed)
    data_bytes = data_text.encode("utf-8")
    gz_bytes = gzip.compress(data_bytes, compresslevel=9, mtime=0)
    (out / "arcades-cn.jsonl.gz").write_bytes(gz_bytes)
    (out / "LICENSE").write_bytes(raw["LICENSE"])
    (out / "SOURCE_README.md").write_bytes(raw["README.md"])
    (out / "arcadegent-manifest.json").write_bytes(raw["manifest.json"])
    groups = Counter()
    for r in trimmed:
        for key in {a.get("machine_group") for a in r.get("arcades") or [] if a.get("machine_group")}:
            groups[key] += 1
    coords = Counter(r.get("coord_system") or "none" for r in trimmed)
    manifest = {
        "name": "maimai-lens arcade china subset",
        "schema_version": 1,
        "license": "MPL-2.0",
        "scope": "CN",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "name": "Arcadegent merged arcade dataset",
            "repository": REPO,
            "data_url": URLS["arcades.jsonl"],
            "upstream_manifest_generated_at": upstream_manifest.get("generated_at"),
            "upstream_snapshot": upstream_manifest.get("generated_at"),
            "upstream_sha256": actual,
            "upstream_rows": len(rows),
            "upstream_license": "MPL-2.0",
            "attribution": [
                {"name": "BEMANICN 全国音游地图", "url": "https://map.bemanicn.com"},
                {"name": "nearcade", "url": "https://nearcade.cn"},
                {"name": "Zenius -I- vanisher.com", "url": "https://zenius-i-vanisher.com/v5.2/arcades.php"},
            ],
            "note": "中国 4,152 家；来源、许可与上游 manifest 随数据保留。",
        },
        "counts": {
            "stores": len(trimmed),
            "maimai": sum(1 for r in trimmed if any(a.get("machine_group") == "maimai" for a in r["arcades"])),
            "coord": dict(coords),
            "maimai_coord": dict(Counter(
                r.get("coord_system") or "none"
                for r in trimmed
                if any(a.get("machine_group") == "maimai" for a in r["arcades"])
            )),
            "machine_groups": groups.most_common(),
        },
        "files": {
            "arcades-cn.jsonl.gz": {
                "rows": len(trimmed),
                "raw_bytes": len(data_bytes),
                "gz_bytes": len(gz_bytes),
                "sha256": hashlib.sha256(gz_bytes).hexdigest(),
            }
        },
        "trimmed_fields": [
            "name", "name_pinyin", "address", "transport", "province/city/county and codes",
            "coord_system", "longitude", "latitude", "opening_hours", "start_time", "end_time",
            "price", "updated_at", "source", "arcades[title_id,title_name,machine_group,quantity,version,coin]",
        ],
        "dropped_fields": ["shop-level comments", "raw source payloads", "images", "owners/claims",
                           "favorites", "internal flags", "machine comments", "created_at", "region_path"],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("stores:", len(trimmed), "maimai:", manifest["counts"]["maimai"])
    print("raw:", len(data_bytes), "gz:", len(gz_bytes))
    print("wrote:", out)


if __name__ == "__main__":
    main()
