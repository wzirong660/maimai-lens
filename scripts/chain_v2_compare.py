# -*- coding: utf-8 -*-
"""Offline chain comparison for V2 band/suggestion/lock experiments."""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web import api_server  # noqa: E402
from maimai_lens import chain_v2, multichain, player  # noqa: E402

TARGET = "11662-5"
TARGET11 = "311-5"
SETTINGS = dict(steps=10, min_level=0.0, min_gap=0.45, max_gap=1.1)
VARIANTS = {
    "sim-first": {"sim": 0.55, "weak": 0.15, "train": 0.15, "buffer": 0.15},
    "balanced": {"sim": 0.45, "weak": 0.15, "train": 0.20, "buffer": 0.20},
    "stamina-first": {"sim": 0.35, "weak": 0.15, "train": 0.20, "buffer": 0.30},
}


def _metric_for_chart(row, profile, stats, sim):
    current = chain_v2._score_for(profile, row)
    predicted = chain_v2._predicted_achievement(profile, row, stats, current)
    return {
        "similarity": round(float(sim or 0.0), 4),
        "weakness": round(chain_v2._weakness(profile, row), 4),
        "trainability": round(chain_v2.trainability(current, predicted), 4),
        "stamina_cost": round(chain_v2.chart_stamina_cost(row), 4),
        "current_achievement": round(current, 3) if current is not None else None,
        "predicted_achievement": round(predicted, 3) if predicted is not None else None,
    }


def summarize(path_rows, sims, profile, stats, weights):
    costs = []
    durations = []
    notes = []
    nps = []
    peaks = []
    weaks = []
    trains = []
    hits = []
    levels = []
    for row in path_rows:
        sim = sims.get(str(row.get("chart_id")), 0.0)
        m = _metric_for_chart(row, profile, stats, sim)
        costs.append(m["stamina_cost"])
        durations.append(float(row.get("duration") or 0.0))
        notes.append(int(row.get("total_notes") or 0))
        nps.append(float(row.get("notes_per_sec") or 0.0))
        peaks.append(float(row.get("peak_density_2s") or 0.0))
        weaks.append(m["weakness"])
        trains.append(m["trainability"])
        levels.append(float(row.get("level_num") or 0.0))
        hits.append(
            weights["sim"] * m["similarity"] + weights["weak"] * m["weakness"]
            + weights["train"] * m["trainability"] + weights["buffer"] * chain_v2._buffer(m["stamina_cost"])
        )
    return {
        "steps": len(path_rows),
        "levels": levels,
        "average_similarity": round(statistics.mean(sims.get(str(r.get("chart_id")), 0.0) for r in path_rows[:-1]), 4) if len(path_rows) > 1 else 0.0,
        "average_hit": round(statistics.mean(hits), 4) if hits else 0.0,
        "average_weakness": round(statistics.mean(weaks), 4) if weaks else 0.0,
        "average_trainability": round(statistics.mean(trains), 4) if trains else 0.0,
        "total_duration": round(sum(durations), 1),
        "total_notes": sum(notes),
        "average_nps": round(statistics.mean(nps), 2) if nps else 0.0,
        "peak_density_2s": round(max(peaks), 1) if peaks else 0.0,
        "stamina_load": round(sum(costs), 2),
    }


def v2_chain_summary(chain):
    return {
        "label": chain["label"],
        "steps": chain["steps"],
        "average_similarity": chain["average_similarity"],
        "average_hit": chain["average_hit"],
        "average_weakness": chain["average_weakness"],
        "average_trainability": chain["average_trainability"],
        "total_duration": chain["total_duration"],
        "total_notes": chain["total_notes"],
        "average_nps": chain["average_nps"],
        "peak_density_2s": chain["peak_density_2s"],
        "stamina_load": chain["stamina_load"],
        "load_capacity": chain["load_capacity"],
        "session_count": chain["session_count"],
        "levels": [s["level_num"] for s in chain["path"]],
        "comfort_count": chain.get("comfort_count"),
        "challenge_count": chain.get("challenge_count"),
        "comfort_low": chain.get("comfort_low"),
        "comfort_high": chain.get("comfort_high"),
        "floor_used": chain.get("floor_used"),
        "suggestion_fallback": chain.get("suggestion_fallback"),
    }


def build_v2(scoped, target, index, profile, stats, mode, weights=None):
    if mode == "default":
        return chain_v2.build_multichain_v2(
            scoped, target, index, profile, steps=SETTINGS["steps"],
            min_level=0.0, today="standard", stats=stats, weights=weights,
            min_level_explicit=False, lock_min_level=False,
        )
    if mode == "suggest14":
        return chain_v2.build_multichain_v2(
            scoped, target, index, profile, steps=SETTINGS["steps"],
            min_level=14.0, today="standard", stats=stats, weights=weights,
            min_level_explicit=True, lock_min_level=False,
        )
    if mode == "lock14":
        return chain_v2.build_multichain_v2(
            scoped, target, index, profile, steps=SETTINGS["steps"],
            min_level=14.0, today="standard", stats=stats, weights=weights,
            min_level_explicit=True, lock_min_level=True,
        )
    raise ValueError(mode)


def main():
    rows = api_server._rows()
    stats = api_server._chart_stats()
    index = api_server._segment_index()
    target, scoped, mode = api_server._api_scope({"chart_id": [TARGET], "region": ["cn"]})
    target11, scoped11, _ = api_server._api_scope({"chart_id": [TARGET11], "region": ["cn"]})
    by_chart = {str(r.get("chart_id")): r for r in rows}
    report = {"target": TARGET, "mode": mode, "settings": SETTINGS, "players": {}}

    for uid in ("11753521", "10667199"):
        raw = player.load_raw(uid)
        profile = chain_v2.build_player_profile(uid, raw, rows, stats, today="standard")
        legacy = multichain.build_multichain(
            scoped, target, index, steps=SETTINGS["steps"], min_level=14.0,
            min_gap=SETTINGS["min_gap"], max_gap=SETTINGS["max_gap"],
        )
        legacy_chains = []
        for chain in legacy["chains"]:
            path_rows = []
            sims = {}
            for step in chain["path"]:
                row = by_chart.get(str(step.get("chart_id")))
                if row:
                    path_rows.append(row)
                    sims[str(step.get("chart_id"))] = float(step.get("similarity") or 0.0)
            legacy_chains.append({
                "label": chain["label"],
                "steps": chain["steps"],
                **summarize(path_rows, sims, profile, stats, chain_v2.WEIGHTS["standard"]),
            })
        modes = {}
        for mode_name in ("default", "suggest14", "lock14"):
            result = build_v2(scoped, target, index, profile, stats, mode_name)
            modes[mode_name] = {
                "mode": result["min_level_mode"],
                "suggestion_fallback": result["suggestion_fallback"],
                "ability_band": result["ability_band"],
                "chains": [v2_chain_summary(c) for c in result["chains"]],
            }
        variants = {}
        for name, weights in VARIANTS.items():
            result = build_v2(scoped, target, index, profile, stats, "default", weights=weights)
            variants[name] = {
                "steps": [c["steps"] for c in result["chains"]],
                "average_similarity": [c["average_similarity"] for c in result["chains"]],
                "average_hit": [c["average_hit"] for c in result["chains"]],
                "stamina_load": [c["stamina_load"] for c in result["chains"]],
                "comfort": [c.get("comfort_count") for c in result["chains"]],
                "challenge": [c.get("challenge_count") for c in result["chains"]],
            }
        report["players"][uid] = {
            "profile": {
                "stamina_factor": profile["stamina_factor"],
                "confidence": profile["confidence"],
                "source": profile["source"],
                "pc": profile["pc"],
                "b50_min": profile.get("b50_min"),
                "stable_level": profile.get("stable_level"),
                "stable_basis": profile.get("stable_basis"),
                "last_play_date": profile["last_play_date"],
                "today": profile["today"],
                "today_factor": profile["today_factor"],
                "weak_top": profile.get("weak_top", [])[:5],
                "components": profile.get("components", {}),
            },
            "legacy": legacy_chains,
            "v2": modes,
            "variants": variants,
            "v2_weights": chain_v2.WEIGHTS["standard"],
            "min_hit": chain_v2.MIN_HIT,
            "min_hit_near": chain_v2.MIN_HIT_NEAR,
        }

    # Synthetic target-11 / stable-9 example using real target 311-5.
    p = dict(chain_v2.build_player_profile(
        "13991443", player.load_raw("13991443"), rows, stats, "standard"))
    p.update({"stable_level": 9.0, "stable_level_any": 9.0, "b50_min": 9.0, "b50_max": 9.0})
    target11_result = chain_v2.build_multichain_v2(
        scoped11, target11, index, p, steps=10, min_level=0.0, today="standard",
        stats=stats, min_level_explicit=False, lock_min_level=False,
    )
    report["target11_ability9"] = {
        "target": {"chart_id": target11.get("chart_id"), "title": target11.get("title"), "level": 11.0},
        "ability_band": target11_result["ability_band"],
        "chains": [v2_chain_summary(c) for c in target11_result["chains"]],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
