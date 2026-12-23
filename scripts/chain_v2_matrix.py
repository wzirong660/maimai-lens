# -*- coding: utf-8 -*-
"""Generic V2 matrix report (targets x abilities x modes x stamina)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web import api_server  # noqa: E402
from maimai_lens import chain_v2, player  # noqa: E402

TARGETS = {
    8.0: "11323-4",
    11.0: "311-5",
    13.0: "11557-5",
    14.9: "11662-5",
}
ABILITIES = (7.0, 9.0, 12.0, 14.0)
MODES = ("auto", "suggest", "lock")
STAMINAS = ("light", "standard", "heavy")


def chain_summary(chain):
    return {
        "steps": chain["steps"],
        "comfort_count": chain["comfort_count"],
        "challenge_count": chain["challenge_count"],
        "floor_used": chain["floor_used"],
        "levels": [step["level_num"] for step in chain["path"]],
        "stamina_load": chain["stamina_load"],
        "load_capacity": chain["load_capacity"],
        "session_count": chain["session_count"],
        "average_hit": chain["average_hit"],
        "average_similarity": chain["average_similarity"],
        "suggestion_fallback": chain.get("suggestion_fallback"),
    }


def main():
    rows = api_server._rows()
    stats = api_server._chart_stats()
    index = api_server._segment_index()
    base = chain_v2.build_player_profile(
        "13991443", player.load_raw("13991443"), rows, stats, "standard")
    scopes = {
        level: api_server._api_scope({"chart_id": [cid], "region": ["cn"]})
        for level, cid in TARGETS.items()
    }
    cases = []
    for ability in ABILITIES:
        profile = dict(base)
        profile.update({
            "b50_min": ability, "b50_max": ability,
            "stable_level": ability, "stable_level_any": ability,
            "stable_count": 10, "stable_basis": ">=3",
        })
        for target_level, (target, scoped, _) in scopes.items():
            band = chain_v2.ability_band(profile, target_level)
            suggestion = round(float(band["comfort_high"]), 1)
            for mode in MODES:
                for stamina in STAMINAS:
                    result = chain_v2.build_multichain_v2(
                        scoped, target, index, profile, steps=10,
                        min_level=0.0 if mode == "auto" else suggestion,
                        min_level_explicit=mode != "auto",
                        lock_min_level=mode == "lock",
                        today=stamina, stats=stats,
                    )
                    top = result["chains"][0]
                    cases.append({
                        "target_level": target_level,
                        "target_chart_id": target.get("chart_id"),
                        "ability_level": ability,
                        "band": band,
                        "suggestion": suggestion,
                        "mode": mode,
                        "min_level_mode": result["min_level_mode"],
                        "stamina": stamina,
                        "chain_count": result["chain_count"],
                        "top_chain": chain_summary(top),
                        "chains": [chain_summary(c) for c in result["chains"]],
                    })
    print(json.dumps({"count": len(cases), "cases": cases}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
