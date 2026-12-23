# -*- coding: utf-8 -*-
"""Segment-based, multi-chain practice paths.

The original PWA path generator compared each candidate's *whole-chart*
feature vector with the target chart.  A target's hard section can nevertheless
live in a chart whose overall profile is very different.  This module works the
other way around:

1. Split the target into eight sections and group sections with the same local
   configuration profile into a handful of "configs".
2. For each config, find simpler charts that contain a similarly configured
   section (segment-level weighted cosine over fine tags).
3. Build an easy-to-hard chain for every config, all ending at the target.

The segment index (``segments.jsonl.gz``) is generated from the local simai
chart files by ``scripts/build_segments.py``.  It contains no player data.
"""
from __future__ import annotations

import gzip
import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import chain as chain_mod
from . import segment as segment_mod
from .taxonomy import FINE_TAGS, VECTOR_WEIGHTS

try:  # numpy is part of the web extra; keep the module importable without it
    import numpy as np
except Exception:  # pragma: no cover - exercised only in minimal installs
    np = None


NSEG = 8
SEGMENT_INDEX_NAME = "segments.jsonl.gz"
SEGMENT_INDEX_VERSION = 1
SUPPRESS_TAGS = {"持续时间"}
LABEL_SUPPRESS_TAGS = {"持续时间", "峰值密度", "休息段"}
TAG_NAMES = [name for name, _key, _group in FINE_TAGS]
TAG_WEIGHTS = [
    0.0 if name in SUPPRESS_TAGS else float(VECTOR_WEIGHTS.get(name, 0.0))
    for name in TAG_NAMES
]
CLUSTER_THRESHOLD = 0.80
LOW_SIM_THRESHOLDS = (0.50, 0.40, 0.30)
PER_BIN = 12
MAX_LEVEL_SPAN = 9.0
MAX_CHAIN_STEP_ORDER_DELTA = 3
MIN_STEPS = 2
MAX_STEPS = 14


class SegmentsUnavailable(RuntimeError):
    """Raised when the segment index or a target's segment data is missing."""


def _is_utage(row: dict) -> bool:
    text = str(row.get("difficulty_name") or "")
    title = str(row.get("title") or "")
    return "宴" in text or "[宴]" in title


def _fine_vector(fine: dict) -> List[float]:
    return [float(fine.get(name, 0.0)) for name in TAG_NAMES]


def _top_tags(fine: dict, limit: int = 4) -> List[dict]:
    entries = [
        (name, float(fine.get(name, 0.0)))
        for name in TAG_NAMES
        if name not in LABEL_SUPPRESS_TAGS
    ]
    entries = [item for item in entries if item[1] > 0.05]
    entries.sort(key=lambda item: (-item[1], TAG_NAMES.index(item[0])))
    return [{"name": name, "value": round(value, 3)} for name, value in entries[:limit]]


def _threshold_open(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open(encoding="utf-8")


def _threshold_write(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "wt", encoding="utf-8", compresslevel=6)
    return path.open("w", encoding="utf-8")


def build_segment_index(rows: Sequence[dict], out_path: Path, nseg: int = NSEG) -> dict:
    """Generate the segment vector index from locally available simai files.

    Returns a small stats dict.  Rows whose chart files cannot be parsed are
    skipped rather than aborting the whole build.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.stem + ".tmp" + out_path.suffix)
    seen = set()
    written = 0
    skipped = 0
    errors: List[dict] = []
    with _threshold_write(tmp_path) as fh:
        for row in rows:
            chart_id = str(row.get("chart_id") or "")
            if not chart_id or chart_id in seen:
                continue
            try:
                segments = segment_mod.segment_target(row, nseg)
            except Exception as exc:  # no chart file, parser issue, ...
                skipped += 1
                if len(errors) < 20:
                    errors.append({"chart_id": chart_id, "error": "%s: %s" % (type(exc).__name__, exc)})
                continue
            payload_segments = []
            for _t0, _t1, feat in segments:
                payload_segments.append({
                    "v": [round(float(v), 4) for v in _fine_vector(feat.get("fine_tags") or {})],
                    "nps": round(float(feat.get("notes_per_sec") or 0.0), 3),
                    "peak": float(feat.get("peak_density_2s") or 0.0),
                })
            payload = {
                "v": SEGMENT_INDEX_VERSION,
                "chart_id": chart_id,
                "nseg": nseg,
                "segments": payload_segments,
            }
            fh.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
            seen.add(chart_id)
            written += 1
    os.replace(tmp_path, out_path)
    return {"charts": written, "skipped": skipped, "errors": errors, "nseg": nseg}


class SegmentIndex:
    """In-memory segment vectors plus fast weighted-cosine lookup."""

    def __init__(self, chart_ids: Sequence[str], vectors, nps, peak, nseg: int):
        if np is None:
            raise SegmentsUnavailable("分段多链需要 numpy；请安装 web 依赖")
        self.chart_ids = list(chart_ids)
        self.chart_pos = {chart_id: i for i, chart_id in enumerate(self.chart_ids)}
        self.vectors = np.asarray(vectors, dtype=np.float32)
        self.nps = np.asarray(nps, dtype=np.float32)
        self.peak = np.asarray(peak, dtype=np.float32)
        self.nseg = int(nseg)
        self.tag_names = list(TAG_NAMES)
        self.weights = np.asarray(TAG_WEIGHTS, dtype=np.float32)
        self._weighted = self.vectors * self.weights[None, None, :]
        self._norms = np.sqrt(np.sum(self._weighted * self._weighted, axis=2))

    def chart_index(self, chart_id: str) -> Optional[int]:
        return self.chart_pos.get(str(chart_id))

    def best_matches(self, vector) -> Tuple["np.ndarray", "np.ndarray"]:
        """Return (best_similarity, best_segment_index) for every indexed chart."""
        q = np.asarray(vector, dtype=np.float32) * self.weights
        qn = float(math.sqrt(float(np.sum(q * q))))
        if qn <= 1e-9:
            return np.zeros(len(self.chart_ids), dtype=np.float32), np.zeros(len(self.chart_ids), dtype=np.int16)
        dots = self._weighted.reshape(-1, len(TAG_NAMES)) @ q
        sims = dots.reshape(len(self.chart_ids), self.nseg) / (
            self._norms * qn + 1e-12
        )
        sims = np.where(self._norms > 1e-9, sims, 0.0)
        sims = np.clip(sims, -1.0, 1.0)
        best_idx = np.argmax(sims, axis=1)
        rows = np.arange(len(self.chart_ids))
        best = sims[rows, best_idx]
        return best.astype(np.float32), best_idx.astype(np.int16)

    def cosine_matrix(self, vectors) -> "np.ndarray":
        v = np.asarray(vectors, dtype=np.float32) * self.weights[None, :]
        norms = np.sqrt(np.sum(v * v, axis=1))
        out = (v @ v.T) / (norms[:, None] * norms[None, :] + 1e-12)
        out = np.where((norms[:, None] > 1e-9) & (norms[None, :] > 1e-9), out, 0.0)
        return np.clip(out, -1.0, 1.0)


def load_segment_index(path: Path) -> SegmentIndex:
    if np is None:
        raise SegmentsUnavailable("分段多链需要 numpy；请安装 web 依赖")
    path = Path(path)
    if not path.exists():
        raise SegmentsUnavailable("分段索引不存在：请先运行 scripts/build_segments.py")
    chart_ids: List[str] = []
    vectors: List[List[List[float]]] = []
    nps: List[List[float]] = []
    peak: List[List[float]] = []
    nseg: Optional[int] = None
    seen = set()
    with _threshold_open(path) as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            chart_id = str(obj.get("chart_id") or "")
            segments = obj.get("segments")
            if not chart_id or chart_id in seen or not isinstance(segments, list) or not segments:
                continue
            this_nseg = len(segments)
            if nseg is None:
                nseg = this_nseg
            if this_nseg != nseg or nseg != NSEG:
                continue
            try:
                chart_ids.append(chart_id)
                vectors.append([list(item["v"]) for item in segments])
                nps.append([float(item.get("nps", 0.0)) for item in segments])
                peak.append([float(item.get("peak", 0.0)) for item in segments])
            except (KeyError, TypeError, ValueError):
                continue
            seen.add(chart_id)
    if nseg is None or not chart_ids:
        raise SegmentsUnavailable("分段索引为空或格式不正确")
    return SegmentIndex(chart_ids, vectors, nps, peak, nseg)


def _diversify_segment(pool: List[dict], target: dict, per_bin: int = PER_BIN) -> List[dict]:
    """Keep the strongest local-similarity candidates in each level band."""
    bins: Dict[int, List[dict]] = defaultdict(list)
    for row in pool:
        level = row.get("level_num")
        if level is None:
            continue
        bins[int(round(float(level) * 4))].append(row)
    out: List[dict] = []
    for _bin, items in bins.items():
        items.sort(key=lambda row: (-float(row.get("_sim") or 0.0), str(row.get("chart_id") or "")))
        out.extend(items[:per_bin])
    # Always retain the target's own easier charts, just like the legacy path.
    for row in pool:
        if str(row.get("song_id")) == str(target.get("song_id")) and row not in out:
            out.append(row)
    out.sort(key=lambda row: (float(row.get("level_num") or 0.0), str(row.get("chart_id") or "")))
    return out


def _gap_penalty(gap: float) -> float:
    if gap < 0.5:
        return 0.5 * (0.5 - gap)
    if gap > 1.0:
        return 0.5 * (gap - 1.0)
    return 0.0


def _best_segment_path(target: dict, pool: Sequence[dict], steps: int,
                       min_gap: float, max_gap: float) -> Optional[List[dict]]:
    """Standard level-ladder DP, but scored only by local config similarity.

    The legacy DP rejected a step when the candidate's *whole-chart* BPM / NPS /
    peak density decreased.  That rule makes sense for an overall ladder, but
    hides charts like Death Scythe whose one stair section matches the target
    even though their whole-chart intensity is lower.  Config chains therefore
    use only level-gap and local-similarity constraints here.
    """
    k = int(steps) - 1
    if k <= 0:
        return [target]
    if min_gap <= 0.0:
        # Same-level relaxation: within one level prefer the best configuration
        # match, as requested by the high-floor chain fix.
        nodes = sorted(pool, key=lambda row: (
            float(row.get("level_num") or 0.0),
            -float(row.get("_sim") or 0.0),
            str(row.get("chart_id") or ""),
        ))
    else:
        nodes = sorted(pool, key=lambda row: (float(row.get("level_num") or 0.0), str(row.get("chart_id") or "")))
    m = len(nodes)
    if m < k:
        return None
    NEG = -1e18
    dp = [[NEG] * m for _ in range(k + 1)]
    prev = [[-1] * m for _ in range(k + 1)]
    for i, row in enumerate(nodes):
        dp[1][i] = float(row.get("_sim") or 0.0)
    for level in range(2, k + 1):
        for i, current in enumerate(nodes):
            li = float(current.get("level_num") or 0.0)
            best = NEG
            bi = -1
            for j in range(i):
                gap = li - float(nodes[j].get("level_num") or 0.0)
                if gap < min_gap or gap > max_gap:
                    continue
                if dp[level - 1][j] == NEG:
                    continue
                score = (dp[level - 1][j] + float(current.get("_sim") or 0.0)
                         - _gap_penalty(gap))
                if score > best:
                    best = score
                    bi = j
            dp[level][i] = best
            prev[level][i] = bi
    target_level = float(target.get("level_num") or 0.0)
    best = NEG
    bi = -1
    for i, row in enumerate(nodes):
        gap = target_level - float(row.get("level_num") or 0.0)
        if gap < min_gap or gap > max_gap:
            continue
        if dp[k][i] == NEG:
            continue
        score = dp[k][i] - _gap_penalty(gap)
        if score > best:
            best = score
            bi = i
    if bi < 0:
        return None
    seq: List[dict] = []
    level = k
    i = bi
    while level >= 1:
        seq.append(nodes[i])
        i = prev[level][i]
        level -= 1
    seq.reverse()
    seq.append(target)
    return seq


def _step_orders(steps: int) -> List[int]:
    orders = [steps] + [
        x for delta in range(1, MAX_CHAIN_STEP_ORDER_DELTA + 1)
        for x in (steps - delta, steps + delta)
    ]
    seen = set()
    return [x for x in orders if MIN_STEPS <= x <= MAX_STEPS and not (x in seen or seen.add(x))]


def _cluster_segments(sim: "np.ndarray", threshold: float = CLUSTER_THRESHOLD) -> List[List[int]]:
    n = int(sim.shape[0])
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            if float(sim[i, j]) >= threshold:
                union(i, j)
    groups: Dict[int, List[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    return list(groups.values())


def _segment_range(seg_idx: int, duration: float, nseg: int) -> Tuple[float, float]:
    return duration * seg_idx / nseg, duration * (seg_idx + 1) / nseg


def _segment_brief(seg_idx: int, duration: float, nseg: int, nps, peak, vec=None) -> dict:
    t0, t1 = _segment_range(seg_idx, duration, nseg)
    out = {
        "index": seg_idx + 1,
        "t0": round(t0, 1),
        "t1": round(t1, 1),
        "nps": round(float(nps), 2),
        "peak": float(peak),
    }
    if vec is not None:
        out["tags"] = _top_tags({TAG_NAMES[i]: float(vec[i]) for i in range(len(TAG_NAMES))}, 4)
    return out


def build_multichain(rows: Sequence[dict], target: dict, index: SegmentIndex,
                     steps: int = 10, min_level: float = 0.0,
                     min_gap: float = 0.45, max_gap: float = 1.10,
                     allow_target_level: Optional[bool] = None) -> dict:
    """Build clusters + one practice chain per target configuration.

    Every returned chain ends at the target.  Chains are ordered by the
    representative target segment's NPS (hardest configurations first).
    """
    target_chart_id = str(target.get("chart_id") or "")
    target_index = index.chart_index(target_chart_id)
    if target_index is None:
        raise SegmentsUnavailable("目标谱不在分段索引中")
    target_level = float(target.get("level_num") or 0.0)
    duration = float(target.get("duration") or 0.0)
    tvecs = index.vectors[target_index]
    tnps = index.nps[target_index]
    tpeak = index.peak[target_index]
    sim = index.cosine_matrix(tvecs)
    clusters = _cluster_segments(sim, CLUSTER_THRESHOLD)
    if not clusters:
        raise SegmentsUnavailable("目标无法拆分配置")

    # Pick the segment with the highest local note density as representative.
    def rep_of(group: Sequence[int]) -> int:
        return max(group, key=lambda i: (float(tnps[i]), float(tpeak[i]), -i))

    cluster_rows = []
    for group in clusters:
        group = sorted(group)
        rep = rep_of(group)
        cluster_rows.append({"group": group, "rep": rep})
    cluster_rows.sort(key=lambda item: (-float(tnps[item["rep"]]), -float(tpeak[item["rep"]]), item["rep"]))

    target_pos = None
    for i, row in enumerate(rows):
        if str(row.get("chart_id") or "") == target_chart_id:
            target_pos = i
            break
    if target_pos is None:
        raise SegmentsUnavailable("找不到目标谱面")

    floor = max(1.0, target_level - MAX_LEVEL_SPAN, float(min_level or 0.0))
    if allow_target_level is None:
        # If the strictly-lower high pool cannot supply the requested number of
        # candidates, allow other charts at the target's own level too.  This
        # is the same-tier relaxation and never lowers the requested floor.
        below = 0
        for row_i, row in enumerate(rows):
            if row_i == target_pos:
                continue
            level = row.get("level_num")
            if level is None or _is_utage(row):
                continue
            level = float(level)
            if level < floor - 1e-9 or level >= target_level - 1e-9:
                continue
            if index.chart_pos.get(str(row.get("chart_id") or "")) is None:
                continue
            below += 1
        allow_target_level = bool(float(min_level or 0.0) > 0.0 and below < max(0, int(steps) - 1))
    chains: List[dict] = []
    skipped: List[dict] = []

    for group_info in cluster_rows:
        group = group_info["group"]
        rep = group_info["rep"]
        rep_vec = tvecs[rep]
        best_sims, best_seg = index.best_matches(rep_vec)
        found = None
        for threshold in sorted(set(LOW_SIM_THRESHOLDS), reverse=True):
            pool: List[dict] = []
            seen_candidates = set()
            for row_i, row in enumerate(rows):
                if row_i == target_pos:
                    continue
                chart_id = str(row.get("chart_id") or "")
                if chart_id in seen_candidates:
                    continue
                pos = index.chart_pos.get(chart_id)
                if pos is None:
                    continue
                level = row.get("level_num")
                if level is None:
                    continue
                level = float(level)
                if level > target_level + 1e-9 or level < floor - 1e-9:
                    continue
                if not allow_target_level and level >= target_level - 1e-9:
                    continue
                if _is_utage(row):
                    continue
                score = float(best_sims[pos])
                if score < threshold:
                    continue
                candidate = dict(row)
                candidate["_sim"] = score
                candidate["_seg"] = int(best_seg[pos])
                candidate["_row_index"] = row_i
                candidate["_index_pos"] = pos
                pool.append(candidate)
                seen_candidates.add(chart_id)
            if not pool:
                continue
            cand = _diversify_segment(pool, target, PER_BIN)
            for step_order in _step_orders(int(steps)):
                for ming, maxg in (
                    (float(min_gap), float(max_gap)),
                    (0.35, 1.30),
                    (0.30, 1.60),
                    (0.0, max(1.60, float(max_gap))),
                ):
                    path = _best_segment_path(target, cand, step_order, ming, maxg)
                    if path:
                        found = (path, step_order, ming, maxg)
                        break
                if found:
                    break
            if found:
                break
        if not found:
            skipped.append({
                "segments": group,
                "tags": _top_tags({TAG_NAMES[i]: float(rep_vec[i]) for i in range(len(TAG_NAMES))}, 4),
            })
            continue

        path, actual_steps, actual_min_gap, actual_max_gap = found
        steps_out = []
        sims_out = []
        for step_i, row in enumerate(path):
            is_target = row is target
            if is_target:
                steps_out.append({
                    "index": target_pos,
                    "chart_id": target_chart_id,
                    "song_id": target.get("song_id"),
                    "title": target.get("title"),
                    "difficulty_name": target.get("difficulty_name"),
                    "level": target.get("level"),
                    "level_num": target_level,
                    "is_target": True,
                    "similarity": 1.0,
                })
                continue
            seg_i = int(row.get("_seg") or 0)
            seg_duration = float(row.get("duration") or 0.0)
            t0, t1 = _segment_range(seg_i, seg_duration, index.nseg)
            idx_pos = int(row.get("_index_pos") or 0)
            similarity = float(row.get("_sim") or 0.0)
            sims_out.append(similarity)
            steps_out.append({
                "index": int(row.get("_row_index") or 0),
                "chart_id": row.get("chart_id"),
                "song_id": row.get("song_id"),
                "title": row.get("title"),
                "difficulty_name": row.get("difficulty_name"),
                "level": row.get("level"),
                "level_num": float(row.get("level_num") or 0.0),
                "coarse_class": row.get("coarse_class"),
                "is_target": False,
                "similarity": round(similarity, 4),
                "match_segment": {
                    "index": seg_i + 1,
                    "t0": round(t0, 1),
                    "t1": round(t1, 1),
                    "nps": round(float(index.nps[idx_pos][seg_i]), 2),
                    "peak": float(index.peak[idx_pos][seg_i]),
                },
            })
        tags = _top_tags({TAG_NAMES[i]: float(rep_vec[i]) for i in range(len(TAG_NAMES))}, 4)
        chains.append({
            "label": " · ".join(tag["name"] for tag in tags) or "综合配置",
            "tags": tags,
            "segments": [
                _segment_brief(int(seg_i), duration, index.nseg, tnps[seg_i], tpeak[seg_i],
                               vec=tvecs[seg_i])
                for seg_i in group
            ],
            "representative": _segment_brief(rep, duration, index.nseg, tnps[rep], tpeak[rep],
                                             vec=tvecs[rep]),
            "steps": actual_steps,
            "requested_steps": int(steps),
            "min_gap": round(float(actual_min_gap), 2),
            "max_gap": round(float(actual_max_gap), 2),
            "average_similarity": round(sum(sims_out) / len(sims_out), 4) if sims_out else 0.0,
            "path": steps_out,
        })

    if not chains:
        raise ValueError("no feasible multi-chain path found")
    return {
        "ok": True,
        "target": {
            "chart_id": target_chart_id,
            "title": target.get("title"),
            "difficulty_name": target.get("difficulty_name"),
            "level": target.get("level"),
            "level_num": target_level,
            "duration": duration,
            "index": target_pos,
        },
        "segment_count": index.nseg,
        "chain_count": len(chains),
        "chains": chains,
        "skipped": skipped,
        "settings": {
            "steps": int(steps),
            "min_level": float(min_level or 0.0),
            "min_gap": float(min_gap),
            "max_gap": float(max_gap),
        },
    }
