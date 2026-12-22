# -*- coding: utf-8 -*-
"""Parse every maidata.txt, extract raw + normalised features, classify and
write analysis/features.jsonl, analysis/normalization.json and
analysis/parse_report.json.

Run from anywhere:
    python analysis/extract_features.py
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from .simai_parser import parse_metadata, parse_chart_tolerant, split_chart_sections
from .features import extract_features
from .taxonomy import (
    FINE_TAGS, FINE_TAG_NAMES, VECTOR_NAMES, VECTOR_WEIGHTS,
)

SCHEMA_VERSION = "1.0.0"
GENERATOR = "analysis/extract_features.py"
QUANTILE = 0.99
ACTIVE_TAG_THRESHOLD = 0.20
COARSE_CONFIDENCE_THRESHOLD = 0.35

import os
from .paths import DATA_DIR, CHART_ROOT
CHARTS_DIR = Path(os.environ.get("MAIMAI_LENS_MAICHARTS", CHART_ROOT / "maicharts_full"))
OUT_CHARTS = DATA_DIR / "features.jsonl"
OUT_NORM = DATA_DIR / "normalization.json"
OUT_PARSE = DATA_DIR / "parse_report.json"


def _percentile(values: List[float], q: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    k = (len(xs) - 1) * q
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    if f == c:
        return float(xs[f])
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def _error_category(message: str) -> str:
    if "unknown token" in message:
        return "unknown_token"
    if "bad bpm" in message or "non-positive bpm" in message:
        return "invalid_bpm"
    if "bad divisor" in message or "non-positive divisor" in message:
        return "invalid_divisor"
    if "empty chart" in message:
        return "empty_chart"
    return "other"


def _scale_for(values: List[float]) -> float:
    sc = _percentile(values, QUANTILE)
    if sc <= 0:
        sc = max(values) if values else 0.0
    if sc <= 0:
        sc = 1.0
    return sc


def main():
    t0 = time.time()
    files = sorted(CHARTS_DIR.rglob("maidata.txt"))
    rows: List[dict] = []
    parse_full = 0
    parse_fallback = 0
    error_categories = Counter()
    errors: List[dict] = []
    total_notes = 0

    for fn in files:
        text = fn.read_text(encoding="utf-8", errors="replace")
        meta = parse_metadata(text)
        try:
            wholebpm = float(meta.get("wholebpm", ""))
        except Exception:
            wholebpm = None
        sections = split_chart_sections(text)
        for slot in sorted(sections):
            body = sections[slot]
            parsed = parse_chart_tolerant(body, wholebpm)
            flags: List[str] = []
            parse_status = "ok"
            if parsed.get("fallback"):
                parse_status = "fallback"
                parse_fallback += 1
                msg = parsed.get("error", "fallback parser")
                cat = _error_category(msg)
                error_categories[cat] += 1
                errors.append({
                    "file": fn.relative_to(CHART_ROOT).as_posix(),
                    "slot": slot,
                    "reason": cat,
                    "error": msg,
                })
                flags.append("fallback_parser")
                flags.append("parse_error:" + cat)
            else:
                parse_full += 1
            feat = extract_features(parsed, meta, slot, fn.relative_to(CHART_ROOT).as_posix())
            # data quality flags
            if not feat["total_notes"]:
                flags.append("zero_notes")
            if not feat["duration"] or feat["duration"] <= 0:
                flags.append("invalid_duration")
            if feat["bpm"] is None or feat["bpm"] <= 0:
                flags.append("invalid_bpm")
            if feat["level_num"] is None:
                flags.append("missing_level")
            if not feat["title"]:
                flags.append("missing_title")
            if parse_status == "ok" and feat["total_notes"] != len(parsed["note_times"]):
                flags.append("note_count_mismatch")
            feat["parse_status"] = parse_status
            feat["_flags"] = flags
            total_notes += feat["total_notes"]
            rows.append(feat)

    # ----- normalisation scales (p99 over the whole library) -------------
    fine_scales = {}
    fine_stats = {}
    for name, key, group in FINE_TAGS:
        values = [r[key] for r in rows]
        scale = _scale_for(values)
        fine_scales[name] = scale
        fine_stats[name] = {
            "raw_key": key,
            "p50": _percentile(values, 0.50),
            "p90": _percentile(values, 0.90),
            "p95": _percentile(values, 0.95),
            "p99": _percentile(values, 0.99),
            "max": max(values) if values else 0.0,
            "scale": scale,
        }
    extra_keys = ["bpm", "notes_per_sec", "spin_tap_share"]
    extra_scales = {}
    extra_stats = {}
    for key in extra_keys:
        values = [r[key] for r in rows]
        scale = _scale_for(values)
        extra_scales[key] = scale
        extra_stats[key] = {
            "p50": _percentile(values, 0.50),
            "p90": _percentile(values, 0.90),
            "p95": _percentile(values, 0.95),
            "p99": _percentile(values, 0.99),
            "max": max(values) if values else 0.0,
            "scale": scale,
        }

    # ----- build final rows ----------------------------------------------
    final_rows: List[dict] = []
    for r in rows:
        fine_tags = {}
        raw_fine_vector = []
        for name, key, group in FINE_TAGS:
            raw_v = r[key]
            raw_fine_vector.append(round(raw_v, 8))
            fine_tags[name] = round(min(raw_v / fine_scales[name], 1.0), 6)
        bpm_norm = min(r["bpm"] / extra_scales["bpm"], 1.0) if extra_scales["bpm"] else 0.0
        nps_norm = min(r["notes_per_sec"] / extra_scales["notes_per_sec"], 1.0) \
            if extra_scales["notes_per_sec"] else 0.0
        spin_tap_norm = min(r["spin_tap_share"] / extra_scales["spin_tap_share"], 1.0) \
            if extra_scales["spin_tap_share"] else 0.0

        # coarse ("folder") class scores from the fine-tag profile
        scores = {
            "交互型": max(fine_tags["单交互"], fine_tags["双交互"], fine_tags["交互带双押"]),
            "楼梯型": max(fine_tags["上楼梯"], fine_tags["下楼梯"], fine_tags["折返楼梯"], fine_tags["楼梯换手"]),
            "双押型": max(fine_tags["单双押"], fine_tags["双押带滑"], fine_tags["纵连"]) * 0.65,
            "扫键型": max(fine_tags["横扫"], fine_tags["纵扫"]),
            "转圈型": max(fine_tags["画圈滑"], spin_tap_norm),
            "触摸型": max(fine_tags["触摸单点"], fine_tags["触摸双点"], fine_tags["触摸+滑"]),
            "滑键型": max(fine_tags["短滑"], fine_tags["长滑"], fine_tags["折线滑"],
                          fine_tags["画圈滑"], fine_tags["双向滑"], fine_tags["蛇形滑"]) * 0.85,
            "高速型": max(nps_norm, fine_tags["峰值密度"]),
            "耐力型": min(fine_tags["持续时间"], fine_tags["长条耐力"]) *
                    min(1.0, r["notes_per_sec"] / 4.5),
        }
        best_class = max(scores, key=scores.get)
        confidence = scores[best_class]
        primary = best_class if confidence >= COARSE_CONFIDENCE_THRESHOLD else "综合型"
        scores["综合型"] = max(0.0, COARSE_CONFIDENCE_THRESHOLD - confidence)

        vector = [fine_tags[name] for name in FINE_TAG_NAMES] + [
            round(bpm_norm, 6), round(nps_norm, 6),
            round(r["tap_ratio"], 6), round(r["hold_ratio"], 6),
            round(r["slide_ratio"], 6), round(r["touch_ratio"], 6),
            round(r["break_ratio"], 6),
        ]
        active = [name for name in FINE_TAG_NAMES if fine_tags[name] >= ACTIVE_TAG_THRESHOLD]
        top_tags = sorted(FINE_TAG_NAMES, key=lambda n: fine_tags[n], reverse=True)[:10]

        # remove helper fields
        row = dict(r)
        row.pop("_fine_raw_named", None)
        row.pop("_flags", None)
        row.update({
            "schema_version": SCHEMA_VERSION,
            "generator": GENERATOR,
            "parse_status": r["parse_status"],
            "vector": vector,
            "fine_tags": fine_tags,
            "fine_raw_vector": raw_fine_vector,
            "active_tags": active,
            "top_fine_tags": top_tags,
            "coarse_class": primary,
            "coarse_class_confidence": round(confidence, 6),
            "coarse_class_scores": {k: round(v, 6) for k, v in scores.items()},
            "_flags": r["_flags"],
        })
        final_rows.append(row)

    # ----- write features.jsonl ------------------------------------------
    with OUT_CHARTS.open("w", encoding="utf-8") as fh:
        for row in final_rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n")

    # ----- normalisation document ----------------------------------------
    norm = {
        "schema_version": SCHEMA_VERSION,
        "generator": GENERATOR,
        "quantile": QUANTILE,
        "clipping": "min(raw / scale, 1.0)",
        "fallback_scale": "if p99 <= 0 use max; if max <= 0 use 1.0",
        "active_tag_threshold": ACTIVE_TAG_THRESHOLD,
        "coarse_confidence_threshold": COARSE_CONFIDENCE_THRESHOLD,
        "fine_tag_scale": fine_scales,
        "fine_tag_stats": fine_stats,
        "extra_scale": extra_scales,
        "extra_stats": extra_stats,
        "vector_names": VECTOR_NAMES,
        "vector_weights": VECTOR_WEIGHTS,
        "fine_tag_order": FINE_TAG_NAMES,
        "vector_extra_definition": {
            "bpm_norm": "min(bpm / p99(bpm), 1)",
            "nps_norm": "min(notes_per_sec / p99(notes_per_sec), 1)",
            "tap_ratio": "tap / total_notes",
            "hold_ratio": "hold / total_notes",
            "slide_ratio": "slide / total_notes",
            "touch_ratio": "touch / total_notes",
            "break_ratio": "break / total_notes",
        },
    }
    OUT_NORM.write_text(json.dumps(norm, ensure_ascii=False, indent=2), encoding="utf-8")

    # ----- parse report ---------------------------------------------------
    parse_report = {
        "schema_version": SCHEMA_VERSION,
        "generator": GENERATOR,
        "files": len(files),
        "charts": len(final_rows),
        "full_parse": parse_full,
        "fallback_parse": parse_fallback,
        "success_rate": round(parse_full / len(final_rows), 6) if final_rows else 0.0,
        "failure_reason_categories": {
            "unknown_token": error_categories.get("unknown_token", 0),
            "invalid_bpm": error_categories.get("invalid_bpm", 0),
            "invalid_divisor": error_categories.get("invalid_divisor", 0),
            "empty_chart": error_categories.get("empty_chart", 0),
            "other": error_categories.get("other", 0),
        },
        "failure_examples": errors[:50],
        "total_notes": total_notes,
        "charts_with_flags": sum(1 for r in final_rows if r["_flags"]),
        "flag_counts": dict(Counter(flag for r in final_rows for flag in r["_flags"])),
        "class_counts": dict(Counter(r["coarse_class"] for r in final_rows)),
    }
    OUT_PARSE.write_text(json.dumps(parse_report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("parsed charts:", len(final_rows), "full:", parse_full, "fallback:", parse_fallback)
    print("success rate:", round(parse_full / len(final_rows) * 100, 4), "%")
    print("flags:", parse_report["flag_counts"])
    print("class counts:", parse_report["class_counts"])
    print("wrote", OUT_CHARTS, OUT_NORM, OUT_PARSE)
    print("elapsed:", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
