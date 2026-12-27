# -*- coding: utf-8 -*-
"""Greedy nearest-neighbour practice chain: from target, repeatedly pick the most
similar lower-level chart until no candidate is above the floor."""
import argparse, json, sys
from pathlib import Path
from . import chain as P


def sim(a, b, weights):
    return P.SIM_COS_WEIGHT * P.weighted_cosine(a["vector"], b["vector"], weights) + P.SIM_JACCARD_WEIGHT * P.jaccard(a["active_tags"], b["active_tags"])


def greedy_chain(target, rows, floor=13.0, max_drop=1.0, max_steps=12,
                 focus=None, min_focus=0.35, focus_beta=0.3, weights=None):
    """Greedy nearest-neighbour chain (hard -> easy). Returns list of row dicts."""
    if weights is None:
        weights = [0.0 if n in P.SUPPRESS_TAGS else P.VECTOR_WEIGHTS[n] for n in P.VECTOR_NAMES]
    used = {target["chart_id"]}
    chain = [target]
    cur = target
    while len(chain) < max_steps:
        cands = [r for r in rows
                 if r["chart_id"] not in used
                 and r["level_num"] >= floor
                 and cur["level_num"] - 1e-9 > r["level_num"] >= cur["level_num"] - max_drop]
        if not cands:
            break
        if focus:
            cands = [r for r in cands
                     if sum(r["fine_tags"].get(t, 0.0) for t in focus) / len(focus) >= min_focus]
            if not cands:
                break
            best = max(cands, key=lambda r: sim(cur, r, weights)
                       + focus_beta * (sum(r["fine_tags"].get(t, 0.0) for t in focus) / len(focus)))
        else:
            best = max(cands, key=lambda r: sim(cur, r, weights))
        if sim(cur, best, weights) < 0.55:
            break
        used.add(best["chart_id"])
        chain.append(best)
        cur = best
    chain.reverse()
    for r in chain:
        r["_sim"] = sim(target, r, weights)
        if focus:
            r["_weak"] = sum(r["fine_tags"].get(t, 0.0) for t in focus) / len(focus)
    return chain


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", required=True)
    ap.add_argument("--difficulty", default=None, help="按曲名搜索未指定时默认 Master；chart-id 优先")
    ap.add_argument("--chart-id", default=None)
    ap.add_argument("--floor", type=float, default=13.5, help="最低定数")
    ap.add_argument("--max-steps", type=int, default=12)
    ap.add_argument("--focus-tags", default=None, help="comma separated: only charts strong in these")
    ap.add_argument("--min-focus", type=float, default=0.35)
    ap.add_argument("--focus-beta", type=float, default=0.3)
    ap.add_argument("--max-drop", type=float, default=1.0, help="一步最多降多少定数")
    ap.add_argument("--out", default=None)
    ap.add_argument("--region", default="cn", help="cn 国服（默认）/ jp 日服 / intl / us / all 全部")
    a = ap.parse_args()
    from . import regions
    rows = P.load_rows()
    target, _ = regions.resolve_target_or_exit(rows, a.query, a.difficulty, a.chart_id, a.region)
    scoped = regions.filter_rows(rows, a.region)
    weights = [0.0 if n in P.SUPPRESS_TAGS else P.VECTOR_WEIGHTS[n] for n in P.VECTOR_NAMES]
    focus = [t.strip() for t in a.focus_tags.split(",") if t.strip()] if a.focus_tags else None
    used = {target["chart_id"]}
    chain = [target]
    cur = target
    while len(chain) < a.max_steps:
        cands = [r for r in scoped if r["chart_id"] not in used and r["level_num"] >= a.floor and r["level_num"] < cur["level_num"] - 1e-9 and r["level_num"] >= cur["level_num"] - a.max_drop]
        if not cands:
            break
        if focus:
            cands = [r for r in cands if sum(r["fine_tags"].get(t, 0.0) for t in focus) / len(focus) >= a.min_focus]
            if not cands:
                break
            def fscore(r):
                return sum(r["fine_tags"].get(t, 0.0) for t in focus) / len(focus)
            best = max(cands, key=lambda r: sim(cur, r, weights) + a.focus_beta * fscore(r))
        else:
            best = max(cands, key=lambda r: sim(cur, r, weights))
        best_sim = sim(cur, best, weights)
        used.add(best["chart_id"]); chain.append(best); cur = best
        if best_sim < 0.55:
            break
    chain.reverse()
    for r in chain:
        r["_sim"] = sim(target, r, weights)
    print("target:", target["title"], target["difficulty_name"], target["level"])
    print("chain (hard->easy):")
    for r in chain:
        print("%s %s sim=%.3f weak=%.2f" % (r["title"], r["level"], sim(target, r, weights), sum(r["fine_tags"].get(t, 0) for t in ["16分连打", "折返楼梯", "顺时针交互", "双交互"]) / 4))
    print("steps:", len(chain), "levels:", [r["level"] for r in chain])
    same = sorted([r for r in scoped if str(r["song_id"]) == str(target["song_id"]) and r["chart_id"] != target["chart_id"]], key=lambda r: (r["level_num"], r["chart_id"]))
    doc = P.make_path_doc(target, chain, "贪心最近邻（每条取最相似的低定数谱）", same)
    if a.out:
        Path(a.out).write_text(doc, encoding="utf-8"); print("wrote", a.out)


if __name__ == "__main__":
    main()
