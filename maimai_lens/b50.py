# -*- coding: utf-8 -*-
"""B50 / play-count analysis.

Inputs are deliberately generic:

* ``--scores`` : list of score dicts.  Two formats are accepted:
    - Arcade export (maimai-py / rikka-extra): ``musicId, level, achievement, playCount``
    - maimai.py Score objects dumped as dicts: ``id, level_index, achievements, play_count``
* ``--features`` : features.jsonl produced by the feature builder.
* ``--chart-stats`` (optional): 水鱼 chart_stats JSON, used for the population
  average achievement / fitted difficulty.  Without it the player's own
  neighbours are used as the comparison group.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from typing import Dict, List, Optional, Sequence
import argparse

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

from .taxonomy import VECTOR_NAMES, VECTOR_WEIGHTS
from .paths import FEATURES_PATH, PC_RECORDS

LEVEL_INDEX = {"BASIC": 0, "ADVANCED": 1, "EXPERT": 2, "MASTER": 3, "REMASTER": 4,
               "LevelIndex.BASIC": 0, "LevelIndex.ADVANCED": 1, "LevelIndex.EXPERT": 2,
               "LevelIndex.MASTER": 3, "LevelIndex.REMASTER": 4}
DIFF_NAMES = ["Basic", "Advanced", "Expert", "Master", "Re:Master"]


def load_features(path=FEATURES_PATH) -> List[dict]:
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def normalize_scores(raw: List[dict]) -> List[dict]:
    out = []
    for x in raw:
        if "musicId" in x:  # arcade raw
            sid = int(x["musicId"])
            diff = int(x["level"])
            ach = x["achievement"]
            ach = ach / 10000.0 if ach > 200 else ach
            pc = int(x.get("playCount") or 0)
        elif "achievements" in x:  # maimai.py Score
            sid = int(x["id"])
            li = x.get("level_index")
            diff = LEVEL_INDEX.get(str(li), li if isinstance(li, int) else 0)
            ach = float(x["achievements"])
            pc = int(x.get("play_count") or 0)
        elif "level_index" in x:
            sid = int(x["song_id"])
            diff = int(x["level_index"])
            ach = float(x["achievements"])
            pc = int(x.get("play_count") or 0)
        else:
            continue
        out.append({"song_id": sid, "difficulty": diff + 1, "achievement": ach, "play_count": pc})
    return out


def match(records: Sequence[dict], features: Sequence[dict]) -> List[dict]:
    idx = {}
    for f in features:
        idx.setdefault((str(f["song_id"]), f["difficulty"]), f)
    matched = []
    for r in records:
        f = idx.get((str(r["song_id"]), r["difficulty"]))
        if f is None:
            f = idx.get((str(r["song_id"] % 10000), r["difficulty"]))
        if f is None:
            continue
        rec = dict(r)
        rec["chart"] = f
        matched.append(rec)
    return matched


def weak_tag_table(records: Sequence[dict], min_weight: float = 5.0) -> List[tuple]:
    acc = defaultdict(lambda: [0.0, 0.0])
    for r in records:
        ach = r["achievement"]
        for tag, v in r["chart"]["fine_tags"].items():
            if v <= 0.05:
                continue
            acc[tag][0] += v * ach
            acc[tag][1] += v
    rows = [(t, a / w, w) for t, (a, w) in acc.items() if w > min_weight]
    rows.sort(key=lambda x: x[1])
    return rows


def _wcos(a, b, w):
    num = da = db = 0.0
    for x, y, ww in zip(a, b, w):
        num += ww * x * y
        da += ww * x * x
        db += ww * y * y
    return num / math.sqrt(da * db) if da > 0 and db > 0 else 0.0


def quadrants(records: Sequence[dict], features: Sequence[dict],
              chart_stats: Optional[dict] = None, k: int = 20,
              level_min: float = 0.0) -> List[dict]:
    """Classify each played chart into the four effort/achievement quadrants.

    ``rel_ach`` = your achievement - (population average of similar charts, or
    the average of your own similar charts when 水鱼 stats are absent).
    ``rel_pc``  = your PC - average PC of your similar charts.
    """
    if np is None:
        raise SystemExit("numpy is required for the KNN analysis")
    w = np.array([0.0 if n == "持续时间" else VECTOR_WEIGHTS[n] for n in VECTOR_NAMES])
    X = np.array([f["vector"] for f in features], dtype=float)
    Xw = X * np.sqrt(w)
    nrm = np.linalg.norm(Xw, axis=1)
    nrm[nrm == 0] = 1
    Xu = Xw / nrm[:, None]
    index = {}
    for i, f in enumerate(features):
        index.setdefault((str(f["song_id"]), f["difficulty"]), i)
    id_map = {}
    for r in records:
        i = index.get((str(r["song_id"]), r["difficulty"]))
        if i is None:
            i = index.get((str(r["song_id"] % 10000), r["difficulty"]))
        if i is not None:
            id_map[(str(r["song_id"]), r["difficulty"])] = i

    def stats_entry(f):
        if not chart_stats:
            return None
        st = chart_stats.get(str(f["song_id"]))
        d = f["difficulty"]
        if st and 1 <= d <= len(st) and st[d - 1]:
            return st[d - 1]
        return None

    pop_arr = np.full(len(features), np.nan)
    for i, f in enumerate(features):
        st = stats_entry(f)
        if st and st.get("avg"):
            pop_arr[i] = st["avg"]
    my_arr = np.full(len(features), np.nan)
    pc_arr = np.full(len(features), np.nan)
    for r in records:
        i = id_map.get((str(r["song_id"]), r["difficulty"]))
        if i is None:
            continue
        my_arr[i] = r["achievement"]
        pc_arr[i] = r["play_count"]
    rows = []
    for r in records:
        i = id_map.get((str(r["song_id"]), r["difficulty"]))
        if i is None:
            continue
        chart = features[i]
        if chart["level_num"] < level_min:
            continue
        sims = Xu @ Xu[i]
        sims[i] = -2
        nn = np.argpartition(-sims, k)[:k]
        s = np.maximum(sims[nn], 0)
        pm = ~np.isnan(pop_arr[nn])
        nbr_pop = (pop_arr[nn][pm] * s[pm]).sum() / s[pm].sum() if pm.any() and s[pm].sum() > 0 else np.nan
        if np.isnan(nbr_pop):
            mm = ~np.isnan(my_arr[nn])
            nbr_pop = (my_arr[nn][mm] * s[mm]).sum() / s[mm].sum() if mm.any() and s[mm].sum() > 0 else np.nan
            if np.isnan(nbr_pop):
                nbr_pop = r["achievement"]
        mm = ~np.isnan(my_arr[nn])
        nbr_pc = (pc_arr[nn][mm] * s[mm]).sum() / s[mm].sum() if mm.any() and s[mm].sum() > 0 else np.nan
        if np.isnan(nbr_pc):
            nbr_pc = 0.0
        rows.append({
            "title": chart["title"], "difficulty": DIFF_NAMES[r["difficulty"] - 1],
            "song_id": chart["song_id"], "chart_id": chart.get("chart_id"),
            "level": chart["level_num"], "ach": r["achievement"], "pc": r["play_count"],
            "nbr_pop": float(nbr_pop), "nbr_pc": float(nbr_pc),
            "rel_ach": float(r["achievement"] - nbr_pop),
            "rel_pc": float(r["play_count"] - nbr_pc),
        })
    return rows


def ridge(records: Sequence[dict], features: Sequence[dict], chart_stats: Optional[dict] = None,
          level_min: float = 13.0, use_pc: bool = True, alpha: float = 100.0) -> dict:
    """Ridge regression of achievement deficit on fine tags (+ fit_diff + log PC)."""
    if np is None:
        raise SystemExit("numpy is required for the regression")
    tags = [n for n in VECTOR_NAMES if n in features[0]["fine_tags"]]
    X, y = [], []
    for r in records:
        f = r["chart"]
        if f["level_num"] < level_min:
            continue
        st = None
        if chart_stats:
            arr = chart_stats.get(str(f["song_id"]))
            if arr and f["difficulty"] <= len(arr) and arr[f["difficulty"] - 1]:
                st = arr[f["difficulty"] - 1]
        fit = (st or {}).get("fit_diff") or f["level_num"]
        row = [fit]
        if use_pc:
            row.append(math.log1p(r["play_count"]))
        row += [f["fine_tags"].get(t, 0.0) for t in tags]
        X.append(row)
        y.append(101.0 - r["achievement"])
    X = np.array(X); y = np.array(y)
    if len(y) < 50:
        raise SystemExit("not enough samples")
    mu = X.mean(0); sd = X.std(0); sd[sd == 0] = 1
    Xs = (X - mu) / sd
    yc = y - y.mean()

    def rf(Xm, ym, a):
        return np.linalg.solve(Xm.T @ Xm + a * np.eye(Xm.shape[1]), Xm.T @ ym)

    errs = []
    for fold in range(5):
        te = np.arange(fold, len(y), 5); tr = np.setdiff1d(np.arange(len(y)), te)
        pred = Xs[te] @ rf(Xs[tr], yc[tr], alpha) + y.mean()
        errs.append(((pred - y[te]) ** 2).mean())
    mse = float(np.mean(errs))
    w = rf(Xs, yc, alpha)
    names = ["fit"] + (["logpc"] if use_pc else []) + tags
    coef = {n: float(w[i]) for i, n in enumerate(names)}
    return {"n": len(y), "r2": 1 - mse / float(y.var()), "rmse": math.sqrt(mse),
            "coef": coef, "tags": tags, "use_pc": use_pc}


def _print_report(records, features, chart_stats, level_min, min_tag_weight=5.0):
    print("matched", len(records), "of", len(records))
    print("\n弱项（加权平均达成率）:")
    for t, a, w in weak_tag_table(records, min_tag_weight)[:15]:
        print("  %-10s %.2f  (权重 %.0f)" % (t, a, w))
    print("\n强项:")
    for t, a, w in weak_tag_table(records, min_tag_weight)[-10:]:
        print("  %-10s %.2f  (权重 %.0f)" % (t, a, w))
    rows = quadrants(records, features, chart_stats, level_min=level_min)
    if rows:
        q = {"真卡点": [], "没练": [], "强项": [], "已掌握": []}
        for r in rows:
            low = r["rel_ach"] < 0; highpc = r["rel_pc"] > 0
            key = "真卡点" if low and highpc else "没练" if low else "已掌握" if highpc else "强项"
            q[key].append(r)
        print("\n四象限 (level >= %.1f):" % level_min, {k: len(v) for k, v in q.items()})
        q["真卡点"].sort(key=lambda r: r["rel_ach"])
        print("\n真卡点 top:")
        for r in q["真卡点"][:15]:
            print("  %-28s %-8s %4.1f  ach %.2f  rel %+.2f  PC%3d  nbrPC %.1f" % (
                r["title"], r["difficulty"], r["level"], r["ach"], r["rel_ach"], r["pc"], r["nbr_pc"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scores", default=str(PC_RECORDS))
    ap.add_argument("--features", default=str(FEATURES_PATH))
    ap.add_argument("--chart-stats", default=None, help="水鱼 chart_stats JSON (optional)")
    ap.add_argument("--level-min", type=float, default=13.0)
    ap.add_argument("--ridge", action="store_true")
    ap.add_argument("--min-tag-weight", type=float, default=5.0)
    a = ap.parse_args()
    features = load_features(a.features)
    raw = json.load(open(a.scores, encoding="utf-8"))
    records = match(normalize_scores(raw), features)
    stats = json.load(open(a.chart_stats, encoding="utf-8"))["charts"] if a.chart_stats else None
    _print_report(records, features, stats, a.level_min, a.min_tag_weight)
    if a.ridge:
        res = ridge(records, features, stats, level_min=a.level_min)
        print("\nridge: n=%d R2=%.3f" % (res["n"], res["r2"]))
        coef = sorted(res["coef"].items(), key=lambda kv: -kv[1])
        print("  weak:", ", ".join("%s%+.2f" % (k, v) for k, v in coef[:8]))
        print("  strong:", ", ".join("%s%+.2f" % (k, v) for k, v in coef[-8:]))


if __name__ == "__main__":
    main()
