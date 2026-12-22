#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a synthetic demo player (no personal data) from features.jsonl.

Used for the "体验模式" button and for previewing the UI without a QR code.
The data is fabricated; song/chart metadata comes from the local features.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from maimai_lens import player  # noqa: E402

NEW_VERSIONS = ("maimai DX PRiSM PLUS", "maimai DX CiRCLE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "features.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data" / "players" / "demo" / "raw.json"))
    ap.add_argument("--seed", type=int, default=20261222)
    args = ap.parse_args()

    rows = [json.loads(line) for line in open(args.features, encoding="utf-8") if line.strip()]
    eligible = [r for r in rows if (r.get("level_num") or 0) >= 10.0 and r.get("parse_status", "ok") == "ok" and 1 <= int(r.get("difficulty", 0)) <= 5]
    rng = random.Random(args.seed)
    chosen = rng.sample(eligible, min(420, len(eligible)))
    new_rows = [r for r in chosen if r.get("version") in NEW_VERSIONS]
    # Make sure the B15 side has enough candidates to pick 15.
    if len(new_rows) < 40:
        extra = [r for r in eligible if r.get("version") in NEW_VERSIONS and r not in chosen]
        chosen += rng.sample(extra, min(40 - len(new_rows), len(extra)))

    scores, b35, b15 = [], [], []
    for r in sorted(chosen, key=lambda x: (x["song_id"], x["difficulty"])):
        ach = round(min(100.8, max(80.0, rng.gauss(97.8, 2.6))), 4)
        pc = max(1, int(rng.expovariate(1 / 18.0)))
        scores.append({
            "musicId": int(r["song_id"]), "level": int(r["difficulty"]) - 1,
            "playCount": pc, "achievement": int(round(ach * 10000)),
            "comboStatus": rng.choice([0, 0, 0, 1, 2, 3, 4]),
            "syncStatus": rng.choice([0, 0, 1, 2, 3, 4, 5]),
            "deluxscoreMax": rng.randint(1500, 3000), "scoreRank": rng.randint(8, 13),
            "extNum1": 0, "extNum2": 0,
        })
        entry = {"musicId": int(r["song_id"]), "level": int(r["difficulty"]) - 1,
                 "achievement": int(round(ach * 10000)), "romVersion": 1}
        bucket = b15 if r.get("version") in NEW_VERSIONS else b35
        bucket.append((player.single_rating(ach, float(r["level_num"])), entry))

    b35.sort(key=lambda x: -x[0])
    b15.sort(key=lambda x: -x[0])
    b35, b15 = b35[:35], b15[:15]
    r35 = sum(x[0] for x in b35)
    r15 = sum(x[0] for x in b15)
    total = r35 + r15

    raw = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "user_id": "demo",
        "api": {
            "GetUserDataApi": {"userId": "demo", "banState": 0, "userData": {
                "userName": "体验玩家", "playerRating": total, "playerOldRating": r35,
                "playerNewRating": r15, "highestRating": total, "courseRank": 9,
                "classRank": 0, "playCount": 640, "currentPlayCount": 12,
                "firstPlayDate": "2026-01-01 10:00:00", "lastPlayDate": "2026-12-20 21:00:00",
                "lastLoginDate": "2026-12-20 20:00:00", "lastRegionName": "演示", "point": 300,
                "totalPoint": 12000, "totalAwake": 88,
            }},
            "GetUserRatingApi": {"userId": "demo", "userRating": {
                "rating": 0,
                "ratingList": [x[1] for x in b35],
                "newRatingList": [x[1] for x in b15],
                "nextRatingList": [x[1] for x in b35[:20]],
                "nextNewRatingList": [x[1] for x in b15[:10]],
                "udemae": {},
            }},
            "GetUserMusicApi": scores,
        },
        "errors": {},
        "payload_used": {},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"demo player: {len(scores)} scores, {r35}+{r15}={total}, saved {out}")


if __name__ == "__main__":
    main()
