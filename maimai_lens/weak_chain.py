# -*- coding: utf-8 -*-
"""Weakness-aware path: like path.py but boosts candidates that contain your weak patterns.

Example:
  python path_weak.py --query Regulus --difficulty Master --steps 8 --min-level 13.0 \
      --weak-tags 16分连打,折返楼梯,顺时针交互,双交互,反手倾向,双押带滑 --beta 0.35 --beta 0.35 --out path_regulus_weak.md
"""
from __future__ import annotations
import argparse, pathlib, sys
from typing import List, Sequence
from . import chain as P


def weak_strength(r: dict, weak_tags: Sequence[str]) -> float:
    vals = [r["fine_tags"].get(t, 0.0) for t in weak_tags]
    return sum(vals) / len(vals) if vals else 0.0


def find_path_weak(target, rows, steps, min_level, min_gap, max_gap, weak_tags, beta=0.3,
                   min_weak=0.0, ach_map=None, min_ach=0.0):
    weights = [0.0 if name in P.SUPPRESS_TAGS else P.VECTOR_WEIGHTS[name] for name in P.VECTOR_NAMES]
    tv = target["vector"]
    for tier in range(4):
        pool = P.make_candidate_pool(target, rows, tier, min_level)
        pool = [r for r in pool if "宴" not in (r.get("difficulty_name") or "") and int(r.get("song_id", 0)) < 100000]
        if not pool:
            continue
        for r in pool:
            sim = (P.SIM_COS_WEIGHT * P.weighted_cosine(tv, r["vector"], weights)
                   + P.SIM_JACCARD_WEIGHT * P.jaccard(target["active_tags"], r["active_tags"]))
            r["_sim"] = sim
            r["_weak"] = weak_strength(r, weak_tags)
            r["_rank"] = sim + beta * r["_weak"]
        if min_weak > 0:
            pool = [r for r in pool if r["_weak"] >= min_weak]
        if min_ach > 0 and ach_map:
            keep = []
            for r in pool:
                k = (str(r["song_id"]), r["difficulty"])
                if k in ach_map and ach_map[k] < min_ach:
                    continue
                keep.append(r)
            pool = keep
        if not pool:
            continue
        # customize diversify to rank by _rank
        from collections import defaultdict
        bins = defaultdict(list)
        for r in pool:
            bins[int(round(r["level_num"] * 4))].append(r)
        cand = []
        for b, items in bins.items():
            items.sort(key=lambda r: (-r["_rank"], r["chart_id"]))
            cand.extend(items[:12])
        for r in pool:
            if str(r["song_id"]) == str(target["song_id"]) and r not in cand:
                cand.append(r)
        cand.sort(key=lambda r: (r["level_num"], r["chart_id"]))
        orders = [steps] + [x for x in (steps - 1, steps + 1, steps - 2, steps + 2, steps - 3, steps + 3) if 2 <= x <= 14]
        seen = set(); orders = [x for x in orders if not (x in seen or seen.add(x))]
        for n in orders:
            if n < 2 or n > 14:
                continue
            for ming, maxg in ((min_gap, max_gap), (0.35, 1.30), (0.30, 1.60)):
                p, _ = P.best_path(target, cand, n, ming, maxg)
                if p:
                    label = {0: "同粗类或共享≥3个目标Top10细标签", 1: "共享≥2个目标Top10细标签",
                             2: "共享≥1个目标Top10细标签", 3: "仅按相似度（放宽主配置约束）"}[tier]
                    return p, label, P._sim_average(p)
    raise SystemExit("no feasible training path found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", required=True)
    ap.add_argument("--difficulty", default=None, help="按曲名搜索未指定时默认 Master；chart-id 优先")
    ap.add_argument("--chart-id", default=None)
    ap.add_argument("--steps", type=int, default=10)
    ap.add_argument("--min-level", type=float, default=0.0)
    ap.add_argument("--min-gap", type=float, default=0.35)
    ap.add_argument("--max-gap", type=float, default=1.0)
    ap.add_argument("--weak-tags", required=True, help="comma separated")
    ap.add_argument("--beta", type=float, default=0.3)
    ap.add_argument("--min-ach", type=float, default=0.0, help="已打过的谱若无达到此达成率则剔除（0=不过滤，如 99）")
    ap.add_argument("--min-weak", type=float, default=0.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--region", default="cn", help="cn 国服（默认）/ jp 日服 / intl / us / all 全部")
    a = ap.parse_args()
    from . import regions
    tags = [t.strip() for t in a.weak_tags.split(",") if t.strip()]
    rows = P.load_rows()
    ach_map = {}
    if a.min_ach > 0:
        import json as _json
        from .paths import PC_RECORDS
        for x in _json.load(PC_RECORDS.open(encoding='utf-8')):
            ach_map[(str(x['musicId']), x['level'] + 1)] = x['achievement'] / 10000
    target, _ = regions.resolve_target_or_exit(rows, a.query, a.difficulty, a.chart_id, a.region)
    scoped = regions.filter_rows(rows, a.region)
    path, label, avg = find_path_weak(target, scoped, a.steps, a.min_level, a.min_gap, a.max_gap,
                                      tags, a.beta, a.min_weak, ach_map, a.min_ach)
    same = sorted([r for r in scoped if str(r["song_id"]) == str(target["song_id"]) and r["chart_id"] != target["chart_id"]],
                  key=lambda r: (r["level_num"], r["chart_id"]))
    doc = P.make_path_doc(target, path, label, same)
    # add weak tag column note
    doc = doc.replace("# ", "# ", 1)
    if a.out:
        pathlib.Path(a.out).write_text(doc, encoding="utf-8")
        print("wrote", a.out)
    else:
        print(doc)
    print("target:", target["title"], target["difficulty_name"], target["level"])
    print("steps:", len(path), "avg sim:", round(avg, 3), "tier:", label)
    print("levels:", [r["level"] for r in path])
    print("titles:", [r["title"] for r in path])
    print("weak:", [(r["title"], round(r["_weak"], 2)) for r in path[:-1]])


if __name__ == "__main__":
    main()
