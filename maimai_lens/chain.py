# -*- coding: utf-8 -*-
"""Build a from-easy-to-hard practice path towards a target chart.

Example:
    python analysis/path.py --query raputa --difficulty Master --out analysis/path_raputa.md

The matching is intentionally fine-grained: a chart is represented by the
45-dimensional normalised vector in features.jsonl (38 fine tags + BPM/NPS and
the five note-type ratios).  Similarity is a weighted cosine plus a small
Jaccard term over active tags.  A candidate must share the target's coarse
"folder" class or at least three of the target's top-10 fine tags.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .taxonomy import VECTOR_WEIGHTS, VECTOR_NAMES, FINE_GROUP_BY_TAG

DEFAULT_STEPS = 10
SIM_COS_WEIGHT = 0.85
SIM_JACCARD_WEIGHT = 0.15
TOP_TAGS = 10
COMMON_TAG_THRESHOLD = 0.30
REPORT_COMMON_TAG_THRESHOLD = 0.25
MISSING_TAG_THRESHOLD = 0.15
MIN_LEVEL_GAP = 0.45
MAX_LEVEL_GAP = 1.10
SUPPRESS_TAGS = {"持续时间"}  # saturated across the corpus, not discriminative


def load_rows() -> List[dict]:
    rows = []
    from .paths import FEATURES_PATH
    with FEATURES_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    from . import regions
    regions.annotate_rows(rows)
    return rows


def weighted_cosine(a: Sequence[float], b: Sequence[float], weights: Sequence[float]) -> float:
    num = 0.0
    da = 0.0
    db = 0.0
    for x, y, w in zip(a, b, weights):
        num += w * x * y
        da += w * x * x
        db += w * y * y
    if da <= 0 or db <= 0:
        return 0.0
    return num / math.sqrt(da * db)


def jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / len(sa | sb)


def search_target(rows: List[dict], query: str, difficulty: Optional[str],
                  chart_id: Optional[str]) -> Tuple[dict, List[dict]]:
    q = (query or "").strip().lower()
    if chart_id:
        pool = [r for r in rows if r["chart_id"] == chart_id]
        if not pool:
            raise SystemExit("chart_id not found: %s" % chart_id)
    else:
        # exact song_id first
        pool = [r for r in rows if str(r["song_id"]).lower() == q]
        if not pool:
            pool = [r for r in rows if r["chart_id"].lower() == q]
        if not pool:
            pool = [r for r in rows if q in r["title"].lower()]
        if not pool:
            raise SystemExit("target not found: %s" % query)
    if difficulty:
        d = difficulty.strip()
        name_map = {
            "basic": "Basic", "advanced": "Advanced", "expert": "Expert",
            "master": "Master", "re:master": "Re:MASTER", "remaster": "Re:MASTER",
            "宴": "宴", "utage": "宴",
        }
        if d.lower() in name_map:
            wanted_name = name_map[d.lower()]
            pool = [r for r in pool if r["difficulty_name"].lower() == wanted_name.lower()]
        else:
            try:
                x = float(d)
            except ValueError:
                raise SystemExit("cannot interpret --difficulty %r" % difficulty)
            if x <= 6:
                pool = [r for r in pool if r["difficulty"] == int(x)]
            else:
                pool = [r for r in pool if r["level_num"] is not None and abs(r["level_num"] - x) < 1e-6]
    if not pool:
        raise SystemExit("no matching chart for query=%r difficulty=%r" % (query, difficulty))
    # deterministic: highest level, then chart_id
    pool.sort(key=lambda r: (-(r["level_num"] or -1), r["chart_id"]))
    return pool[0], pool


def resolve_target(rows: List[dict], query: Optional[str], difficulty: Optional[str],
                   chart_id: Optional[str], default_difficulty: str = "Master") -> Tuple[dict, List[dict]]:
    """Single player-facing target resolver used by API and CLI entry points.

    chart_id is authoritative.  A default difficulty only applies to a
    title search with no chart_id; it must never filter an explicit chart_id.
    """
    if difficulty is not None and not str(difficulty).strip():
        difficulty = None
    if chart_id:
        # The chart id identifies one exact chart; a stale/default difficulty
        # from the caller must not filter it away.
        return search_target(rows, query, None, chart_id)
    if not difficulty:
        difficulty = default_difficulty
    return search_target(rows, query, difficulty, None)


def make_candidate_pool(target: dict, rows: List[dict], tier: int, min_level: float = 0.0,
                        allow_target_level: bool = False) -> List[dict]:
    """tier 0: same coarse class OR >=3 common top tags
       tier 1: >=2 common top tags
       tier 2: >=1 common top tag
       tier 3: all lower charts
    """
    top = target["top_fine_tags"][:TOP_TAGS]
    tlevel = target["level_num"]
    min_level = max(1.0, tlevel - 9.0, min_level or 0.0)
    eligible = []
    for r in rows:
        if r["chart_id"] == target["chart_id"]:
            continue
        if r.get("level_num") is None:
            continue
        if r["level_num"] > tlevel + 1e-9 or r["level_num"] < min_level:
            continue
        if not allow_target_level and r["level_num"] >= tlevel - 0.25:
            continue
        common = sum(1 for t in top if r["fine_tags"].get(t, 0.0) >= COMMON_TAG_THRESHOLD)
        same_class = target["coarse_class"] != "综合型" and r["coarse_class"] == target["coarse_class"]
        if tier == 0:
            ok = same_class or common >= 3
        elif tier == 1:
            ok = common >= 2
        elif tier == 2:
            ok = common >= 1
        else:
            ok = True
        if ok:
            eligible.append(r)
    return eligible


def diversify(pool: List[dict], target: dict, per_bin: int = 12) -> List[dict]:
    """Keep the best candidates per 0.25-level bin so the DP stays small."""
    bins: Dict[int, List[dict]] = defaultdict(list)
    for r in pool:
        bins[int(round(r["level_num"] * 4))].append(r)
    out = []
    for b, items in bins.items():
        items.sort(key=lambda r: (-r["_sim"], r["chart_id"]))
        out.extend(items[:per_bin])
    # Always keep the target's own easier charts if they were eligible.
    for r in pool:
        if str(r["song_id"]) == str(target["song_id"]) and r not in out:
            out.append(r)
    out.sort(key=lambda r: (r["level_num"], r["chart_id"]))
    return out


def _intensity_penalty(prev: dict, cur: dict, target: dict) -> float:
    """Penalise drops in speed/density/BPM so the ladder climbs in intensity."""
    pen = 0.0
    a_nps = max(0.1, prev.get("notes_per_sec") or 0.0)
    b_nps = cur.get("notes_per_sec") or 0.0
    if b_nps < a_nps * 0.92:
        pen += 0.32 * min(1.0, (a_nps * 0.92 - b_nps) / a_nps)
    a_pk = max(1, prev.get("peak_density_2s") or 0)
    b_pk = cur.get("peak_density_2s") or 0
    if b_pk < a_pk:
        pen += 0.30 * (a_pk - b_pk) / a_pk
    a_bpm = max(10.0, prev.get("bpm_max") or 10.0)
    b_bpm = cur.get("bpm_max") or 0.0
    if b_bpm < a_bpm * 0.90:
        pen += 0.45 * min(1.0, (a_bpm * 0.90 - b_bpm) / a_bpm)
    # jump too fast in density (>35%) is also penalised
    if b_nps > a_nps * 1.35:
        pen += 0.15
    # reward a bpm-change chart when the target itself changes bpm
    if (target.get("bpm_changes") or 0) >= 2 and (cur.get("bpm_changes") or 0) > 0:
        pen -= 0.12
    return pen


def best_path(target: dict, pool: List[dict], steps: int,
              min_gap: float, max_gap: float,
              enforce_intensity: bool = True) -> Tuple[Optional[List[dict]], float]:
    """DP for exactly `steps` nodes (steps-1 candidates + target)."""
    k = steps - 1
    if k <= 0:
        return [target], 1.0
    if min_gap <= 0.0:
        nodes = sorted(pool, key=lambda r: (r["level_num"], -float(r.get("_sim") or 0.0), r["chart_id"]))
    else:
        nodes = sorted(pool, key=lambda r: (r["level_num"], r["chart_id"]))
    m = len(nodes)
    if m < k:
        return None, 0.0
    # dp[l][i] is a tuple (score, prev_index); l = number of candidates used
    NEG = -1e18
    dp = [[NEG] * m for _ in range(k + 1)]
    prev = [[-1] * m for _ in range(k + 1)]
    for i, r in enumerate(nodes):
        dp[1][i] = r["_sim"]
    for l in range(2, k + 1):
        for i in range(m):
            li = nodes[i]["level_num"]
            best = NEG
            bi = -1
            for j in range(i):
                gap = li - nodes[j]["level_num"]
                if gap < min_gap or gap > max_gap:
                    continue
                if dp[l - 1][j] == NEG:
                    continue
                # hard intensity guards (avoid a ladder that gets slower or sparser)
                if enforce_intensity:
                    if (nodes[i].get("bpm_max") or 0) < (nodes[j].get("bpm_max") or 0) * 0.98:
                        continue
                    if (nodes[i].get("notes_per_sec") or 0) < (nodes[j].get("notes_per_sec") or 0) * 0.98:
                        continue
                    if (nodes[i].get("peak_density_2s") or 0) < (nodes[j].get("peak_density_2s") or 0) * 0.98:
                        continue
                # penalise gaps outside the preferred 0.5..1.0 band
                pen = 0.0
                if gap < 0.5:
                    pen = 0.5 * (0.5 - gap)
                elif gap > 1.0:
                    pen = 0.5 * (gap - 1.0)
                score = dp[l - 1][j] + nodes[i]["_sim"] - pen - _intensity_penalty(nodes[j], nodes[i], target)
                if score > best:
                    best = score
                    bi = j
            dp[l][i] = best
            prev[l][i] = bi
    tl = target["level_num"]
    best = -1e18
    bi = -1
    for i in range(m):
        gap = tl - nodes[i]["level_num"]
        if gap < min_gap or gap > max_gap:
            continue
        if dp[k][i] == NEG:
            continue
        pen = 0.0
        if gap < 0.5:
            pen = 0.5 * (0.5 - gap)
        elif gap > 1.0:
            pen = 0.5 * (gap - 1.0)
        score = dp[k][i] - pen - _intensity_penalty(nodes[i], target, target)
        if score > best:
            best = score
            bi = i
    if bi < 0:
        return None, 0.0
    # reconstruct
    seq = []
    l = k
    i = bi
    while l >= 1:
        seq.append(nodes[i])
        i = prev[l][i]
        l -= 1
    seq.reverse()
    seq.append(target)
    return seq, best


def find_path(target: dict, rows: List[dict], steps: int, min_level: float = 0.0,
              min_gap: float = MIN_LEVEL_GAP, max_gap: float = MAX_LEVEL_GAP,
              allow_target_level: Optional[bool] = None) -> Tuple[List[dict], str, float]:
    # score all eligible candidates once per tier to keep the script simple
    weights = [0.0 if name in SUPPRESS_TAGS else VECTOR_WEIGHTS[name] for name in VECTOR_NAMES]
    tv = target["vector"]
    if allow_target_level is None:
        tlevel = float(target["level_num"])
        below = sum(
            1 for r in rows
            if r["chart_id"] != target["chart_id"]
            and r.get("level_num") is not None
            and (min_level or 0.0) - 1e-9 <= float(r["level_num"]) < tlevel - 1e-9
        )
        allow_target_level = bool(float(min_level or 0.0) > 0.0 and below < max(0, int(steps) - 1))
    tier_used = "same_class_or_top3"
    for tier in range(4):
        pool = make_candidate_pool(target, rows, tier, min_level, allow_target_level)
        if not pool:
            continue
        for r in pool:
            r["_sim"] = (SIM_COS_WEIGHT * weighted_cosine(tv, r["vector"], weights)
                         + SIM_JACCARD_WEIGHT * jaccard(target["active_tags"], r["active_tags"]))
        # Try exact step counts in a helpful order.
        orders = [steps] + [x for x in (steps - 1, steps + 1, steps - 2, steps + 2,
                                        steps - 3, steps + 3) if 2 <= x <= 14]
        # move to a standard fallback order if not enough
        seen = set()
        orders = [x for x in orders if not (x in seen or seen.add(x))]
        for n in orders:
            if n < 2 or n > 14:
                continue
            for ming, maxg in ((min_gap, max_gap), (0.35, 1.30), (0.30, 1.60),
                               (0.0, max(1.60, max_gap))):
                cand = diversify(pool, target)
                path, _ = best_path(target, cand, n, ming, maxg,
                                    enforce_intensity=ming > 0.0)
                if path:
                    label = {
                        0: "同粗类或共享≥3个目标Top10细标签",
                        1: "共享≥2个目标Top10细标签",
                        2: "共享≥1个目标Top10细标签",
                        3: "仅按相似度（放宽主配置约束）",
                    }[tier]
                    return path, label, _sim_average(path)
        # tier 0 failed -> next tier
        tier_used = "降级"
    raise SystemExit("no feasible training path found")


def _sim_average(path: Sequence[dict]) -> float:
    vals = [r.get("_sim", 1.0) for r in path[:-1]]
    return sum(vals) / len(vals) if vals else 0.0


def fmt_tags(tags: Sequence[str]) -> str:
    return "、".join(tags) if tags else "—"


def describe_target(target: dict) -> List[str]:
    out = []
    out.append("## 1. 目标诊断\n")
    out.append("| 项目 | 值 |")
    out.append("|---|---|")
    out.append("| 曲名 | %s |" % target["title"])
    out.append("| song_id / chart_id | %s / %s |" % (target["song_id"], target["chart_id"]))
    out.append("| 难度 | %s（难度 %s，定数 %s） |" % (
        target["difficulty_name"], target["difficulty"], target["level"]))
    out.append("| BPM | %s |" % target["bpm"])
    out.append("| 物量 | %d |" % target["total_notes"])
    out.append("| 时长 / notes/sec | %.1f 秒 / %.2f |" % (target["duration"], target["notes_per_sec"]))
    out.append("| 峰值密度（2秒窗） | %d |" % target["peak_density_2s"])
    out.append("| 粗类（文件夹） | %s（置信度 %.2f） |" % (
        target["coarse_class"], target["coarse_class_confidence"]))
    out.append("| tap/hold/slide/touch/break | %d / %d / %d / %d / %d |" % (
        target["tap"], target["hold"], target["slide"], target["touch"], target["break"]))
    out.append("")
    out.append("### 细标签强度（Top 15）\n")
    out.append("| 细标签 | 强度 | 原始值 |")
    out.append("|---|---:|---:|")
    top_names = sorted(target["fine_tags"], key=lambda n: target["fine_tags"][n], reverse=True)[:15]
    raw_keys = {}
    # raw field names are the keys in taxonomy; build from fine tags order
    from .taxonomy import FINE_TAGS
    raw_keys = {name: key for name, key, _g in FINE_TAGS}
    for name in top_names:
        out.append("| %s | %.3f | %.5g |" % (
            name, target["fine_tags"][name], target.get(raw_keys[name], 0.0)))
    out.append("")
    out.append("> 结论：目标的主要细标签是 **%s**；粗类为 **%s**。" % (
        fmt_tags([n for n in top_names[:5]]), target["coarse_class"]))
    out.append("")
    return out


def make_path_doc(target: dict, path: List[dict], tier_note: str, same_song: List[dict]) -> str:
    lines = []
    lines.append("# 训练路径：%s\n" % target["title"].replace("[DX]", "").strip())
    lines.append("> 目标：`%s`，%s %s，chart_id `%s`。 本文件由 `analysis/path.py` 生成；"
                 "路径为**从简单到难**，最后一步是目标曲。\n" % (
                     target["title"], target["difficulty_name"], target["level"], target["chart_id"]))
    lines.extend(describe_target(target))
    if same_song:
        lines.append("同曲其它难度：" + "、".join(
            "%s %s" % (r["difficulty_name"], r["level"]) for r in same_song) + "。\n")
    lines.append("## 2. 从简到难训练序列（%d 步）\n" % len(path))
    lines.append("| # | 曲名 | 难度 / 定数 | 与上一步 Δ定数 | 与目标 Δ定数 | 相似度 | 关联方式 |")
    lines.append("|---:|---|---|---:|---:|---:|---|")
    prev = None
    for i, r in enumerate(path, 1):
        step_delta = "—" if prev is None else "%+.2f" % (r["level_num"] - prev["level_num"])
        target_delta = "%+.2f" % (target["level_num"] - r["level_num"])
        sim = 1.0 if i == len(path) else r.get("_sim", 0.0)
        rel = "目标" if i == len(path) else ("同粗类" if r["coarse_class"] == target["coarse_class"] else "共享细标签")
        lines.append("| %d | %s | %s / %s | %s | %s | %.3f | %s |" % (
            i, r["title"].replace("|", "\\|"), r["difficulty_name"], r["level"],
            step_delta, target_delta, sim, rel))
        prev = r
    lines.append("")
    lines.append("> 候选约束：%s。相似度 = %.2f × 加权余弦 + %.2f × active_tags Jaccard；"
                 "权重见 `taxonomy.py`/`normalization.json`。难度步长目标 %+.1f–%+.1f，"
                 "不足时自动放宽到 0.35–1.30 或 0.30–1.60。" % (
                     tier_note, SIM_COS_WEIGHT, SIM_JACCARD_WEIGHT, MIN_LEVEL_GAP, MAX_LEVEL_GAP))
    lines.append("")
    lines.append("## 3. 每一步练什么\n")
    target_top = target["top_fine_tags"][:TOP_TAGS]
    prev = None
    for i, r in enumerate(path, 1):
        if i == len(path):
            lines.append("### 第 %d 步（目标）：%s\n" % (i, r["title"]))
            lines.append("- 难度：%s %s；与上一步 Δ定数 %+.2f。" % (
                r["difficulty_name"], r["level"], r["level_num"] - (prev["level_num"] if prev else r["level_num"])))
            lines.append("- 这是目标谱。前面各步的主配置均围绕它建立；到这一首完成整套验收。")
            lines.append("")
            prev = r
            continue
        common = [t for t in target_top if t not in SUPPRESS_TAGS and r["fine_tags"].get(t, 0.0) >= REPORT_COMMON_TAG_THRESHOLD]
        missing = [t for t in target_top if t not in SUPPRESS_TAGS and r["fine_tags"].get(t, 0.0) < REPORT_COMMON_TAG_THRESHOLD]
        # focus on config-bearing sub-tags, not only generic stamina/duration tags
        focus = [t for t in common if FINE_GROUP_BY_TAG[t] not in ("体能",)][:3]
        if not focus:
            focus = common[:3]
        practice = "巩固 " + "、".join(focus) if focus else "先补齐目标主配置"
        if missing:
            practice += "；尚未覆盖 " + "、".join(missing[:2])
        lines.append("### 第 %d 步：%s（%s %s）\n" % (
            i, r["title"], r["difficulty_name"], r["level"]))
        lines.append("- 与上一步 Δ定数：%s；与目标 Δ定数：%+.2f；相似度：%.3f。" % (
            "—" if prev is None else "%+.2f" % (r["level_num"] - prev["level_num"]),
            target["level_num"] - r["level_num"], r.get("_sim", 0.0)))
        lines.append("- common tags：%s" % fmt_tags(common[:6]))
        lines.append("- 缺失/较弱 tags：%s" % fmt_tags(missing[:6]))
        lines.append("- 练它补什么：%s。" % practice)
        lines.append("- 粗类：%s；与目标同粗类：%s。" % (
            r["coarse_class"], "是" if r["coarse_class"] == target["coarse_class"] else "否（靠细标签关联）"))
        lines.append("")
        prev = r
    lines.append("## 4. 算法与复现\n")
    lines.append("### 4.1 相似度\n")
    lines.append("对两张谱的 45 维 `vector` 做加权余弦：\n")
    lines.append("```")
    lines.append("weighted_cosine = Σ(w_i·x_i·y_i) / sqrt(Σ(w_i·x_i²)·Σ(w_i·y_i²))")
    lines.append("similarity = 0.85 × weighted_cosine + 0.15 × Jaccard(active_tags)")
    lines.append("```\n")
    lines.append("- `vector` = 38 个 fine tag 强度 + bpm_norm + nps_norm + tap/hold/slide/touch/break 比例。")
    lines.append("- fine tag 权重按分组：交互/双押/触摸=1.0，楼梯/滑键/手=0.9，节奏=0.8，体能=0.6；extras 权重见 `normalization.json`。")
    lines.append("- `active_tags` 为 fine tag 强度 ≥ 0.20 的集合。\n")
    lines.append("### 4.2 候选与难度阶梯\n")
    lines.append("- 候选必须低于目标定数至少 0.25；先按“同粗类或共享≥3个目标 Top10 细标签”过滤，失败才逐级放宽到共享≥2、≥1、纯相似度。")
    lines.append("- 每 0.25 定数分箱保留相似度最高的 12 张，再在候选上做动态规划：严格递增，相邻定数差先限制在 %.2f–%.2f，失败放宽；默认取 %d 步，找不到再尝试邻近步数。" % (MIN_LEVEL_GAP, MAX_LEVEL_GAP, DEFAULT_STEPS))
    lines.append("- 目标曲固定为最后一步；每步显示 common/缺失细标签，练习点取目标 Top10 中候选已覆盖的前 3 项。")
    lines.append("- **强度轴**：相邻两步之间若 nps 下降 >8%、2 秒峰值下降、或 BPM 峰值下降 >10%，动态规划会扣分；"
                 "密度跳升 >35% 也扣分；目标自身有变速时，含变速的候选有小额加分。")
    lines.append("- 饱和标签 `持续时间` 的向量权重已设为 0（库里 99.7% 的谱都 ≥0.5，无区分度），且不再进入 common tags 展示。\n")
    lines.append("### 4.3 复现\n")
    lines.append("```bash")
    lines.append(".venv39/bin/python analysis/path.py --query raputa --difficulty Master --out analysis/path_raputa.md")
    lines.append("```\n")
    lines.append("其他用法：`--query 11662`、`--query 11662-5`、`--difficulty Expert`、`--steps 6`。")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--query", required=True, help="曲名子串 / song_id / chart_id")
    ap.add_argument("--difficulty", default=None, help="Master / Expert / 1-6 / 定数如 14.9；按曲名搜索未指定时默认 Master")
    ap.add_argument("--chart-id", default=None, help="精确指定 chart_id，如 11662-5")
    ap.add_argument("--steps", type=int, default=DEFAULT_STEPS, help="路径总步数（含目标），5–14")
    ap.add_argument("--out", default=None, help="写入的 markdown 路径")
    ap.add_argument("--min-gap", type=float, default=MIN_LEVEL_GAP, help="相邻最小定数差")
    ap.add_argument("--max-gap", type=float, default=MAX_LEVEL_GAP, help="相邻最大定数差")
    ap.add_argument("--min-level", type=float, default=0.0, help="候选最低定数（如 13.7）")
    ap.add_argument("--region", default="cn", help="cn 国服（默认）/ jp 日服 / intl / us / all 全部")
    args = ap.parse_args()
    if not (2 <= args.steps <= 14):
        raise SystemExit("--steps 必须在 2–14 之间")
    from . import regions
    rows = load_rows()
    target, candidates = regions.resolve_target_or_exit(
        rows, args.query, args.difficulty, args.chart_id, args.region)
    scoped = regions.filter_rows(rows, args.region)
    path, tier_note, avg_sim = find_path(target, scoped, args.steps, args.min_level, args.min_gap, args.max_gap)
    same_song = sorted(
        [r for r in scoped if str(r["song_id"]) == str(target["song_id"]) and r["chart_id"] != target["chart_id"]],
        key=lambda r: (r["level_num"], r["chart_id"]))
    doc = make_path_doc(target, path, tier_note, same_song)
    if args.out:
        out = Path(args.out)
        out.write_text(doc, encoding="utf-8")
        print("wrote", out)
    else:
        print(doc)
    print("target:", target["title"], target["difficulty_name"], target["level"])
    print("path steps:", len(path), "avg sim (candidates):", round(avg_sim, 3), "tier:", tier_note)
    print("levels:", [r["level"] for r in path])
    print("titles:", [r["title"] for r in path])


if __name__ == "__main__":
    main()
