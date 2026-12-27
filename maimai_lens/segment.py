# -*- coding: utf-8 -*-
"""Segment a target chart by time and label each segment's difficulty pattern."""
import json, sys, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parent
from .simai_parser import parse_metadata, parse_chart_tolerant, split_chart_sections
from . import features as F
from .taxonomy import FINE_TAGS

TAGS = None
NORM = None


def load_rows():
    from .paths import FEATURES_PATH
    from . import regions
    rows = [json.loads(l) for l in FEATURES_PATH.open(encoding='utf-8')]
    regions.annotate_rows(rows)
    return rows


def seg_parse(full, t0, t1):
    frs = [f for f in full['fragments'] if t0 <= f['time'] < t1]
    tg = [g for g in full['tap_groups'] if t0 <= g['time'] < t1]
    sg = [g for g in full['slide_groups'] if t0 <= g['time'] < t1]
    times, beats = [], []
    counts = {'tap': 0, 'hold': 0, 'slide': 0, 'touch': 0, 'break': 0}
    for f in frs:
        n = f.get('tap_count', 0) + f.get('slide_token_count', 0) + f.get('touch_count', 0)
        times += [f['time']] * n
        beats += [f['beat']] * n
        counts['tap'] += f.get('tap_count', 0)
        counts['slide'] += f.get('slide_token_count', 0)
        counts['touch'] += f.get('touch_count', 0)
    return {
        'counts': counts, 'note_times': times, 'note_beats': beats,
        'tap_groups': tg, 'slide_groups': sg, 'fragments': frs,
        'bpm_events': full.get('bpm_events', []),
        'bpm_initial': full.get('bpm_initial'), 'bpm_min': full.get('bpm_min'), 'bpm_max': full.get('bpm_max'),
        'duration': t1 - t0, 'measures': full.get('measures', 0) * (t1 - t0) / max(full.get('duration', 1), 1),
    }


def seg_fine(feat):
    global NORM
    if NORM is None:
        from .paths import NORMALIZATION_JSON
        NORM = json.load(NORMALIZATION_JSON.open(encoding='utf-8'))
    sc = NORM['fine_tag_scale']
    return {name: min(feat.get(key, 0.0) / sc[name], 1.0) if sc[name] else 0.0 for name, key, _ in FINE_TAGS}


def segment_target(row, nseg=8):
    from .paths import CHART_ROOT
    text = open(CHART_ROOT / row['path'], encoding='utf-8').read()
    meta = parse_metadata(text)
    sec = split_chart_sections(text)
    full = parse_chart_tolerant(sec[row['slot']], meta.get('bpm'))
    dur = full['duration']
    out = []
    for k in range(nseg):
        t0 = dur * k / nseg
        t1 = dur * (k + 1) / nseg
        seg = seg_parse(full, t0, t1)
        feat = F.extract_features(seg, meta, row['slot'], row['path'])
        feat['fine_tags'] = seg_fine(feat)
        out.append((t0, t1, feat))
    return out


def main():
    import argparse
    from . import chain as C
    ap = argparse.ArgumentParser(description="Split a chart into time segments and label each segment's fine-tag profile")
    ap.add_argument("--query", required=True, help="song title substring / song_id / chart_id")
    ap.add_argument("--difficulty", default=None, help="按曲名搜索未指定时默认 Master；chart-id 优先")
    ap.add_argument("--chart-id", default=None)
    ap.add_argument("--segments", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--region", default="cn", help="cn 国服（默认）/ jp 日服 / intl / us / all 全部")
    a = ap.parse_args()
    from . import regions
    rows = load_rows()
    target, _ = regions.resolve_target_or_exit(rows, a.query, a.difficulty, a.chart_id, a.region)
    segs = segment_target(target, a.segments)
    lines = ["# %s 难点拆解\n" % target["title"],
             "> 目标：%s %s，定数 %s；等时长 %d 段。\n" % (target["title"], target["difficulty_name"], target["level"], a.segments),
             "| 段 | 时间 | nps | 2s峰值 | 标签 Top5 |",
             "|---|---|---:|---:|---|"]
    for i, (t0, t1, f) in enumerate(segs, 1):
        tags = sorted(f["fine_tags"].items(), key=lambda kv: -kv[1])[:5]
        print("[%d] %.0f-%.0fs nps=%.1f peak2=%s  %s" % (
            i, t0, t1, f["notes_per_sec"], f.get("peak_density_2s"),
            ", ".join("%s %.2f" % x for x in tags)))
        lines.append("| %d | %d–%ds | %.1f | %s | %s |" % (
            i, t0, t1, f["notes_per_sec"], f.get("peak_density_2s"),
            "、".join("%s %.2f" % x for x in tags)))
    if a.out:
        open(a.out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("wrote", a.out)


if __name__ == '__main__':
    main()
