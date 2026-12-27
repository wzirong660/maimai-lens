#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build data/regions.json from public metadata + CN song database.

Sources:
  - realtvop/maimai_music_metadata: https://meta.salt.realtvop.top/meta.compacted.json
    (chart availableRegions: jp/intl/us/cn)
  - CrazyKidCN/maimaiDX-CN-songs-database: maidata.json + README
    (CN cross-check for SD/DX by title/artist/type/difficulty level fields)

Matching is id/type/difficulty based for metadata: feature DX song_id = meta id
+ 10000, SD = meta id, Utage = meta id + type 2.  CN database has no song IDs;
its exact title (+ artist for the Link duplicate) and chart-type level field are
used as an independent CN check.  Utage is never marked CN from metadata alone
because the CN database has no Utage difficulty fields.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from maimai_lens import paths, regions  # noqa: E402

META_URL = "https://meta.salt.realtvop.top/meta.compacted.json"
CN_DATA_URL = "https://raw.githubusercontent.com/CrazyKidCN/maimaiDX-CN-songs-database/main/maidata.json"
CN_README_URL = "https://raw.githubusercontent.com/CrazyKidCN/maimaiDX-CN-songs-database/main/README.md"
DEFAULT_SOURCE_DIR = ROOT / "data" / "region_sources"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": "maimai-lens-region-builder/1"})
    with urlopen(request, timeout=60) as response, dest.open("wb") as fh:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)


def parse_cn_readme(path: Path) -> dict:
    info = {"source_version": "", "source_updated": ""}
    if not path.is_file():
        return info
    text = path.read_text(encoding="utf-8", errors="replace")
    version = re.search(r"版本:\s*\*\*(.+?)\*\*", text)
    updated = re.search(r"最后更新：\s*([^\n(]+)", text)
    if version:
        info["source_version"] = version.group(1).strip()
    if updated:
        info["source_updated"] = updated.group(1).strip()
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta", type=Path, default=DEFAULT_SOURCE_DIR / "meta.compacted.json")
    parser.add_argument("--cn", type=Path, default=DEFAULT_SOURCE_DIR / "maidata.json")
    parser.add_argument("--cn-readme", type=Path, default=DEFAULT_SOURCE_DIR / "cn_README.md")
    parser.add_argument(
        "--features", type=Path, default=paths.DATA_DIR / "features.jsonl",
    )
    parser.add_argument("--out", type=Path, default=paths.DATA_DIR / "regions.json")
    parser.add_argument("--download", action="store_true",
                        help="download the two source files (and CN README) first")
    parser.add_argument("--print-stats", action="store_true")
    args = parser.parse_args()

    if args.download:
        download(META_URL, args.meta)
        download(CN_DATA_URL, args.cn)
        download(CN_README_URL, args.cn_readme)

    for required in (args.meta, args.cn, args.features):
        if not required.is_file():
            raise SystemExit("找不到输入文件：%s（可加 --download 或手动放置）" % required)

    with args.meta.open(encoding="utf-8") as fh:
        meta = json.load(fh)
    with args.cn.open(encoding="utf-8") as fh:
        cn_rows = json.load(fh)
    with args.features.open(encoding="utf-8") as fh:
        features = [json.loads(line) for line in fh if line.strip()]

    payload = regions.build_region_data(meta, cn_rows, features)
    latest_version = (meta.get("versions") or [None])[-1] if meta.get("versions") else None
    payload["sources"] = {
        "metadata": {
            "name": "realtvop/maimai_music_metadata",
            "url": META_URL,
            "file": str(args.meta),
            "sha256": sha256(args.meta),
            "songs": len(meta.get("musics") or []),
            "chart_count": sum(len(item[6]) for item in meta.get("musics") or []),
            "latest_version": latest_version[0] if latest_version else None,
            "latest_version_date": latest_version[2] if latest_version else None,
        },
        "cn": {
            "name": "CrazyKidCN/maimaiDX-CN-songs-database",
            "url": CN_DATA_URL,
            "file": str(args.cn),
            "sha256": sha256(args.cn),
            "songs": len(cn_rows),
            **parse_cn_readme(args.cn_readme),
        },
        "matching": {
            "metadata": "feature DX song_id = meta id + 10000; SD = meta id; "
                        "type from [DX]/[SD]/[宴] and chart difficulty name; Utage type 2",
            "cn": "exact normalized title + artist disambiguation + type-specific "
                  "level field; UTAGE not verifiable (excluded from CN)",
        },
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    stats = payload["stats"]
    print(json.dumps({
        "out": str(args.out),
        "total": stats.get("total"),
        "cn": stats.get("cn"),
        "jp": stats.get("region_jp"),
        "intl": stats.get("region_intl"),
        "us": stats.get("region_us"),
        "unknown_old": stats.get("unknown_old"),
        "cn_removed": stats.get("cn_removed"),
        "utage_cn_unverified": stats.get("utage_cn_unverified"),
        "songs_total": stats.get("songs_total"),
        "songs_with_cn": stats.get("songs_with_cn"),
        "songs_without_cn": stats.get("songs_without_cn"),
    }, ensure_ascii=False, indent=1))
    if args.print_stats:
        print(json.dumps({"stats": stats, "cn_status_counts": payload["cn_status_counts"]},
                         ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
