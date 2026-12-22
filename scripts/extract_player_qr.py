#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract everything the CN maimai QR login can read for one player.

Requires a Python environment with `nonebot-plugin-rikka-extra` (Python 3.10/3.11)
installed.  The QR code is single-use: this script logs in, reads every known
GetUser* endpoint (plus paginated scores), and then lets the normal logout run.

Usage:
    python scripts/extract_player_qr.py --qr 'SGWCMAID...' --out data/player_raw.json

Raw responses are saved locally and are NOT meant to be committed.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from nonebot_plugin_rikka_extra._client import sdgb_client
from nonebot_plugin_rikka_extra.score import get_all_score
from nonebot_plugin_rikka_extra.sdgb.configs import config

# Endpoints to try.  Order: cheap profile first, scores separately.
USER_ENDPOINTS = [
    "UserExtend",
    "UserOption",
    "UserRating",
    "UserActivity",
    "UserCharge",
    "UserRegion",
    "UserItem",
    "UserCharacter",
    "UserCourse",
    "UserMap",
    "UserFavorite",
    "UserPortrait",
    "UserGhost",
    "UserLoginBonus",
    "UserRecommendRateMusic",
    "UserRecommendSelectMusic",
    "UserScoreRanking",
    "UserFriendSeasonRanking",
    "UserCard",
]


async def call(ctx, api: str, payload: dict):
    """Call one API; returns (data, payload_kind, error)."""
    try:
        raw = await ctx.maimai_client.call_api(ctx.client, api, payload, ctx.user_id)
    except Exception as exc:  # network / decode errors
        return None, None, f"{type(exc).__name__}: {exc}"
    if not raw:
        return None, None, "empty response"
    try:
        return json.loads(raw), ("token" if "token" in payload else "plain"), None
    except Exception as exc:
        return raw, None, f"non-json: {exc}"


async def fetch_all(ctx):
    uid, token = ctx.user_id, ctx.token
    out = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "user_id": uid,
        "api": {},
        "errors": {},
        "payload_used": {},
    }

    # 1) base data + preview
    for api, payload in (
        ("GetUserDataApi", {"userId": uid}),
        ("GetUserPreviewApi", {"userId": uid, "segaIdAuthKey": "", "token": token, "clientId": config.client_id}),
    ):
        data, kind, err = await call(ctx, api, payload)
        if data is None and api == "GetUserDataApi":
            data, kind, err = await call(ctx, api, {"userId": uid, "token": token})
        out["api"][api] = data
        out["payload_used"][api] = kind
        if err:
            out["errors"][api] = err

    # 2) all scores (paginated)
    try:
        scores = await get_all_score(ctx.maimai_client, ctx.client, uid, token)
        out["api"]["GetUserMusicApi"] = scores
    except Exception as exc:
        out["errors"]["GetUserMusicApi"] = f"{type(exc).__name__}: {exc}"

    # 3) remaining GetUser* endpoints; try {"userId"} first, then with token
    for name in USER_ENDPOINTS:
        api = f"Get{name}Api"
        payload = {"userId": uid}
        if name == "UserLoginBonus":
            payload = {"userId": uid, "nextIndex": 0, "maxCount": 2000}
        elif name in ("UserCard", "UserFriendSeasonRanking"):
            payload = {"userId": uid, "nextIndex": 0, "maxCount": 100}
        data, kind, err = await call(ctx, api, payload)
        if data is None:
            payload2 = dict(payload)
            payload2["token"] = token
            data, kind, err = await call(ctx, api, payload2)
        out["api"][api] = data
        out["payload_used"][api] = kind
        if err:
            out["errors"][api] = err

    # 4) item list: the item kind is encoded in the high digits of nextIndex
    items = {}
    for item_kind in range(0, 16):
        payload = {"userId": uid, "nextIndex": item_kind * 10000000000, "maxCount": 1000}
        data, kind, err = await call(ctx, "GetUserItemApi", payload)
        if data is None:
            payload["token"] = token
            data, kind, err = await call(ctx, "GetUserItemApi", payload)
        if data is not None:
            items[str(item_kind)] = data.get("userItemList") or []
    out["api"]["GetUserItemApi"] = items if items else None
    out["errors"].pop("GetUserItemApi", None)
    if not items:
        out["errors"]["GetUserItemApi"] = "no item kinds returned data"

    # 5) favorite songs (kind=1) and favorite users (kind=2)
    fav = {}
    for fav_kind in (1, 2):
        payload = {"userId": uid, "kind": fav_kind, "nextIndex": 0, "maxCount": 100, "isAllFavoriteItem": False}
        data, kind, err = await call(ctx, "GetUserFavoriteItemApi", payload)
        if data is None:
            payload["token"] = token
            data, kind, err = await call(ctx, "GetUserFavoriteItemApi", payload)
        fav[str(fav_kind)] = data
        if err:
            out["errors"].setdefault("GetUserFavoriteItemApi", []).append(err) if isinstance(out["errors"].get("GetUserFavoriteItemApi"), list) else out["errors"].__setitem__("GetUserFavoriteItemApi", [err])
    out["api"]["GetUserFavoriteItemApi"] = fav

    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qr", required=True, help="SGWCMAID... QR text from the official WeChat account")
    ap.add_argument("--out", default=None, help="output JSON path (default: data/player_raw_<uid>.json)")
    ap.add_argument("--summary", action="store_true", help="print only a compact summary")
    args = ap.parse_args()

    t0 = time.time()
    async with sdgb_client(args.qr) as ctx:
        result = await fetch_all(ctx)

    if args.out:
        out_path = Path(args.out)
    else:
        out_path = Path("data") / "players" / str(result["user_id"]) / "raw.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    # Official player portrait: save next to raw.json for local use only.
    portrait = result["api"].get("GetUserPortraitApi") or {}
    plist = portrait.get("userPortraitList") or []
    saved_portraits = 0
    for i, item in enumerate(plist):
        b64 = item.get("divData")
        if not b64:
            continue
        try:
            data = base64.b64decode(b64)
        except Exception:
            continue
        name = "portrait.jpg" if len(plist) == 1 else f"portrait_{i}.jpg"
        (out_path.parent / name).write_bytes(data)
        saved_portraits += 1

    ok = [k for k, v in result["api"].items() if v is not None]
    bad = result["errors"]
    print(f"user_id: {result['user_id']}")
    if isinstance(result["api"].get("GetUserDataApi"), dict):
        ud = result["api"]["GetUserDataApi"].get("userData", {})
        print(f"name: {ud.get('userName')}  rating: {ud.get('playerRating')}  B35: {ud.get('playerOldRating')}  B15: {ud.get('playerNewRating')}")
    print(f"APIs with data ({len(ok)}): {', '.join(sorted(ok))}")
    if bad:
        print(f"API errors ({len(bad)}):")
        for k, v in bad.items():
            print(f"  {k}: {str(v)[:160]}")
    music = result["api"].get("GetUserMusicApi")
    if isinstance(music, list):
        print(f"music records: {len(music)}  total PC: {sum(int(x.get('playCount') or 0) for x in music)}")
    print(f"saved: {out_path}  ({out_path.stat().st_size / 1024:.1f} KB, {time.time() - t0:.1f}s)")
    if saved_portraits:
        print(f"portrait saved: {out_path.parent}/portrait.jpg")


if __name__ == "__main__":
    asyncio.run(main())
