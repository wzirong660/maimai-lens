# -*- coding: utf-8 -*-
"""Raw (un-normalised) feature extraction for simai charts."""
from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List, Sequence, Tuple

from .taxonomy import FINE_TAGS, FINE_RAW_BY_TAG

RIGHT = {1, 2, 3, 4}
LEFT = {5, 6, 7, 8}

MAX_GAP_BEATS = 0.5          # 8th notes or faster
SHORT_SLIDE_BEATS = 0.5      # <= 8th note
LONG_SLIDE_BEATS = 2.0       # >= 2 beats


def _percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return float(xs[0])
    k = (len(xs) - 1) * q
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(xs[int(k)])
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def _window_stats(times: Sequence[float], width: float) -> Tuple[int, float, float, float]:
    """Return (max, p50, p95, p99) for note counts in sliding windows.

    ``times`` is sorted and may contain simultaneous notes.  Windows start at
    each distinct onset so that simultaneous notes are weighted correctly.
    """
    if not times:
        return 0, 0.0, 0.0, 0.0
    # compress equal timestamps
    starts: List[float] = []
    weights: List[int] = []
    for t in times:
        if starts and abs(t - starts[-1]) < 1e-9:
            weights[-1] += 1
        else:
            starts.append(t)
            weights.append(1)
    n = len(starts)
    prefix = [0]
    for w in weights:
        prefix.append(prefix[-1] + w)
    j = 0
    counts: List[int] = []
    for i in range(n):
        if j < i:
            j = i
        limit = starts[i] + width + 1e-9
        while j < n and starts[j] <= limit:
            j += 1
        counts.append(prefix[j] - prefix[i])
    return (
        int(max(counts)),
        _percentile(counts, 0.50),
        _percentile(counts, 0.95),
        _percentile(counts, 0.99),
    )


def _runs_from_fragments(fragments: Sequence[dict], max_gap: float) -> List[List[dict]]:
    runs: List[List[dict]] = []
    cur: List[dict] = []
    prev_beat = None
    for fr in fragments:
        if fr.get("pure_pos") is None:
            if cur:
                runs.append(cur)
                cur = []
            prev_beat = None
            continue
        if prev_beat is not None and not (0 < fr["beat"] - prev_beat <= max_gap + 1e-9):
            if cur:
                runs.append(cur)
            cur = []
        cur.append(fr)
        prev_beat = fr["beat"]
    if cur:
        runs.append(cur)
    return runs


def _circular_delta(a: int, b: int) -> int:
    d = (b - a) % 8
    if d == 0:
        return 0
    if d <= 4:
        return d
    return d - 8


def _coord(pos: int) -> Tuple[float, float]:
    # button 1 = 1 o'clock, clockwise
    ang = math.radians(22.5 + 45.0 * (pos - 1))
    return math.sin(ang), -math.cos(ang)


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def _interval_runs(beats: Sequence[float], weights: Sequence[int], target: float,
                   tol: float, min_intervals: int = 2) -> Tuple[int, int]:
    """Return (covered_note_count, covered_onset_count) for runs of *target*."""
    n = len(beats)
    if n < 2:
        return 0, 0
    covered = set()
    run_start = None
    run_len = 0
    for i in range(n - 1):
        d = beats[i + 1] - beats[i]
        if abs(d - target) <= tol:
            if run_start is None:
                run_start = i
                run_len = 1
            else:
                run_len += 1
        else:
            if run_len >= min_intervals:
                for k in range(run_start, run_start + run_len + 1):
                    covered.add(k)
            run_start = None
            run_len = 0
    if run_len >= min_intervals:
        for k in range(run_start, run_start + run_len + 1):
            covered.add(k)
    return sum(weights[k] for k in covered), len(covered)


def _swing_share(beats: Sequence[float], weights: Sequence[int]) -> Tuple[float, float]:
    """Detect triplet-based swing pairs (1/3,2/3) or (1/6,1/3)."""
    n = len(beats)
    covered = set()
    trio = 0
    if n < 3:
        return 0.0, 0.0
    for i in range(n - 2):
        d1 = beats[i + 1] - beats[i]
        d2 = beats[i + 2] - beats[i + 1]
        hit = False
        for a, b in ((1.0 / 3.0, 2.0 / 3.0), (1.0 / 6.0, 1.0 / 3.0)):
            if (abs(d1 - a) <= 0.035 and abs(d2 - b) <= 0.035) or (
                abs(d1 - b) <= 0.035 and abs(d2 - a) <= 0.035
            ):
                hit = True
                break
        if hit:
            covered.update((i, i + 1, i + 2))
        if abs(d1 - 1.0 / 3.0) <= 0.035 or abs(d2 - 1.0 / 3.0) <= 0.035:
            trio += 1
    return sum(weights[k] for k in covered), trio


def compute_rest(note_times: Sequence[float], sustain_intervals: Sequence[tuple]) -> Tuple[float, float]:
    """Return (total_rest_sec, max_rest_sec) between first and last note.

    Taps are treated as instantaneous points; holds/slides cover their
    duration.  Only gaps between the first and last note are counted.
    """
    if len(note_times) < 2:
        return 0.0, 0.0
    first, last = note_times[0], note_times[-1]
    intervals: List[Tuple[float, float]] = [(t, t) for t in note_times]
    for s, e, _kind in sustain_intervals:
        if e <= s:
            continue
        s2, e2 = max(s, first), min(e, last)
        if e2 > s2:
            intervals.append((s2, e2))
    intervals.sort()
    merged: List[List[float]] = []
    for s, e in intervals:
        if not merged or s > merged[-1][1] + 1e-9:
            merged.append([s, e])
        else:
            if e > merged[-1][1]:
                merged[-1][1] = e
    total = 0.0
    mx = 0.0
    for i in range(len(merged) - 1):
        gap = merged[i + 1][0] - merged[i][1]
        if gap > 1e-9:
            total += gap
            mx = max(mx, gap)
    return total, mx


def extract_features(parsed: dict, meta: dict, slot: int, path: str) -> dict:
    counts = parsed["counts"]
    total = sum(counts.values())
    duration = parsed["duration"]
    note_times = parsed["note_times"]
    nps = _safe_div(total, duration)

    peak1, p50_1, p95_1, p99_1 = _window_stats(note_times, 1.0)
    peak2, p50_2, p95_2, p99_2 = _window_stats(note_times, 2.0)
    peak4, p50_4, p95_4, p99_4 = _window_stats(note_times, 4.0)
    active = (note_times[-1] - note_times[0]) if len(note_times) >= 2 else 0.0
    nps_active = _safe_div(total, active)

    # ---- chords -----------------------------------------------------
    groups = [g for g in parsed["tap_groups"] if g["positions"]]
    phys_taps = sum(len(g["positions"]) for g in groups)
    chord_groups = [g for g in groups if len(g["positions"]) >= 2]
    chord_taps = sum(len(g["positions"]) for g in chord_groups)
    max_chord = max((len(g["positions"]) for g in groups), default=0)
    triple_groups = sum(1 for g in groups if len(g["positions"]) == 3)
    quad_groups = sum(1 for g in groups if len(g["positions"]) >= 4)
    double_share = _safe_div(chord_taps, total)
    double_ratio = _safe_div(chord_taps, phys_taps)
    chord_group_ratio = _safe_div(len(chord_groups), len(groups))

    # double tap together with a slide token
    chord_slide_taps = 0
    for fr, tg in zip(parsed["fragments"], parsed["tap_groups"]):
        if len(tg["positions"]) >= 2 and fr.get("slide_token_count", 0) > 0:
            chord_slide_taps += len(tg["positions"])

    # ---- pure-tap runs ----------------------------------------------
    runs = _runs_from_fragments(parsed["fragments"], MAX_GAP_BEATS)
    trill_same = trill_cross = trill_cw = trill_ccw = trill_notes = 0
    trill_ranges = []
    trill_runs = 0
    hand_alt_notes = cross_hand_notes = 0
    one_hand_notes = 0
    same_pos_notes = 0
    jump_notes = 0
    stair_up = stair_down = stair_switch = turnback = 0
    sweep_h = sweep_v = 0
    spin_tap_notes = 0

    for run in runs:
        n = len(run)
        pos = [fr["pure_pos"] for fr in run]
        beats = [fr["beat"] for fr in run]

        # trill (alternating two positions) --------------------------
        i = 0
        while i + 3 < n:
            a, b = pos[i], pos[i + 1]
            if a == b:
                i += 1
                continue
            j = i + 2
            while j < n and pos[j] == (a if (j - i) % 2 == 0 else b):
                j += 1
            length = j - i
            if length >= 4:
                trill_runs += 1
                trill_notes += length
                same_side = (a in RIGHT and b in RIGHT) or (a in LEFT and b in LEFT)
                if same_side:
                    trill_same += length
                else:
                    trill_cross += length
                d = _circular_delta(a, b)
                if d == 1:
                    trill_cw += length
                elif d == -1:
                    trill_ccw += length
                trill_ranges.append((beats[i], beats[j - 1], {a, b}))
                i = j
            else:
                i += 1

        # hand alternation -------------------------------------------
        i = 0
        while i + 3 < n:
            left0 = pos[i] in LEFT
            if left0 == (pos[i + 1] in LEFT):
                i += 1
                continue
            j = i + 2
            while j < n and ((pos[j] in LEFT) != (pos[j - 1] in LEFT)):
                j += 1
            length = j - i
            if length >= 4:
                hand_alt_notes += length
                dists = [abs(_circular_delta(pos[k], pos[k + 1])) for k in range(i, j - 1)]
                if dists and sum(dists) / len(dists) >= 2.5:
                    cross_hand_notes += length
                i = j
            else:
                i += 1

        # one hand ---------------------------------------------------
        i = 0
        while i < n:
            side = pos[i] in RIGHT
            j = i + 1
            while j < n and (pos[j] in RIGHT) == side:
                j += 1
            length = j - i
            if length >= 4:
                one_hand_notes += length
            i = j

        # same position chain ---------------------------------------
        i = 0
        while i < n:
            j = i + 1
            while j < n and pos[j] == pos[i]:
                j += 1
            length = j - i
            if length >= 3:
                same_pos_notes += length
            i = j

        # large jumps -------------------------------------------------
        jump_idx = set()
        for k in range(n - 1):
            if abs(_circular_delta(pos[k], pos[k + 1])) >= 3:
                jump_idx.add(k)
                jump_idx.add(k + 1)
        jump_notes += len(jump_idx)

        # stair direction reversals ---------------------------------
        tb = set()
        for k in range(n - 2):
            d1 = _circular_delta(pos[k], pos[k + 1])
            d2 = _circular_delta(pos[k + 1], pos[k + 2])
            if abs(d1) == 1 and d2 == -d1:
                tb.update((k, k + 1, k + 2))
        turnback += len(tb)

        # monotonic runs (stairs, sweeps) ---------------------------
        i = 0
        while i + 1 < n:
            d = _circular_delta(pos[i], pos[i + 1])
            if abs(d) not in (1, 2):
                i += 1
                continue
            j = i + 1
            while j + 1 < n and _circular_delta(pos[j], pos[j + 1]) == d:
                j += 1
            length = j - i + 1
            if abs(d) == 1:
                if length >= 3:
                    if d == 1:
                        stair_up += length
                    else:
                        stair_down += length
                    sides = [p in RIGHT for p in pos[i:j + 1]]
                    if any(sides[k] != sides[k + 1] for k in range(len(sides) - 1)):
                        stair_switch += length
                if length >= 5:
                    # horizontal / vertical sweep axis
                    dxs = dys = 0.0
                    for k in range(i, j):
                        x1, y1 = _coord(pos[k])
                        x2, y2 = _coord(pos[k + 1])
                        dxs += abs(x2 - x1)
                        dys += abs(y2 - y1)
                    if dxs >= dys:
                        sweep_h += length
                    else:
                        sweep_v += length
                    if len(set(pos[i:j + 1])) >= 8:
                        spin_tap_notes += length
            else:  # abs(d) == 2: wide sweeps
                if length >= 4:
                    dxs = dys = 0.0
                    for k in range(i, j):
                        x1, y1 = _coord(pos[k])
                        x2, y2 = _coord(pos[k + 1])
                        dxs += abs(x2 - x1)
                        dys += abs(y2 - y1)
                    if dxs >= dys:
                        sweep_h += length
                    else:
                        sweep_v += length
            i = j

    # trill + chord (share a button and are adjacent in time)
    trill_chord_taps = 0
    for tg in chord_groups:
        b = tg["beat"]
        for s, e, pair in trill_ranges:
            if s - 0.55 <= b <= e + 0.55 and any(p in pair for p in tg["positions"]):
                trill_chord_taps += len(tg["positions"])
                break

    # ---- slides -----------------------------------------------------
    slide_groups = parsed["slide_groups"]
    slide_total_all = len(slide_groups)
    short_slides = long_slides = polyline_slides = circle_slides = 0
    snake_slides = multi_branch_slides = 0
    for g in slide_groups:
        d = g.get("duration_beats", 0.0)
        if d > 0:
            if d <= SHORT_SLIDE_BEATS:
                short_slides += 1
            elif d >= LONG_SLIDE_BEATS:
                long_slides += 1
        pats = g["patterns"]
        circle = any(p in ("p", "pp", "q", "qq") for p in pats)
        snake = any(p in ("s", "z", "w") for p in pats)
        poly = any((p.startswith("V") or p in ("^", "<", ">", "v")) for p in pats) or len(pats) >= 2
        if circle:
            circle_slides += 1
        elif snake:
            snake_slides += 1
        elif poly:
            polyline_slides += 1
        if g.get("branch_count", 1) >= 2:
            multi_branch_slides += 1

    # ---- touch ------------------------------------------------------
    touch_single = touch_double = touch_slide = 0
    for fr in parsed["fragments"]:
        tc = fr.get("touch_count", 0)
        if tc <= 0:
            continue
        if tc == 1:
            touch_single += tc
        if tc >= 2:
            touch_double += tc
        if fr.get("slide_group_count", 0) > 0:
            touch_slide += tc

    # ---- rhythm -----------------------------------------------------
    beat_counts = Counter(round(b, 6) for b in parsed["note_beats"])
    beats = sorted(beat_counts)
    weights = [beat_counts[b] for b in beats]
    n_intervals = max(0, len(beats) - 1)
    rhythm24_n, rhythm24_o = _interval_runs(beats, weights, 1.0 / 6.0, 0.018, 2)
    rhythm32_n, rhythm32_o = _interval_runs(beats, weights, 1.0 / 8.0, 0.014, 2)
    rhythm16_n, rhythm16_o = _interval_runs(beats, weights, 0.25, 0.018, 2)
    swing_n, swing_trio = _swing_share(beats, weights)
    # interval fractions for reference
    def frac(target, tol):
        if n_intervals <= 0:
            return 0.0
        c = sum(1 for i in range(n_intervals) if abs((beats[i + 1] - beats[i]) - target) <= tol)
        return c / n_intervals
    frac24 = frac(1.0 / 6.0, 0.018)
    frac32 = frac(1.0 / 8.0, 0.014)
    frac16 = frac(0.25, 0.018)
    frac12 = frac(1.0 / 3.0, 0.02)
    frac8 = frac(0.5, 0.02)

    # ---- sustain / rest ---------------------------------------------
    sustain_time_share = _safe_div(
        parsed.get("hold_duration_seconds", 0.0) + parsed.get("slide_duration_seconds", 0.0),
        duration,
    )
    rest_total, rest_max = compute_rest(note_times, parsed.get("sustain_intervals", []))

    # ---- BPM changes --------------------------------------------------
    bpm_vals = [v for _, v in parsed.get("bpm_events", [])]
    bpm_changes = 0
    bpm_jump = 0.0
    prev = None
    for v in bpm_vals:
        if prev is not None and v != prev:
            bpm_changes += 1
            if v > 0 and prev > 0:
                bpm_jump = max(bpm_jump, max(v, prev) / min(v, prev) - 1.0)
        prev = v

    # ---- metadata ----------------------------------------------------
    level_raw = meta.get(f"lv_{slot}", "").strip()
    try:
        level_num = float(level_raw.rstrip("?%"))
    except Exception:
        level_num = None
    genre = meta.get("genre", "").strip()
    if genre == "宴会場":
        difficulty = 6
        difficulty_name = "宴"
    else:
        difficulty = slot - 1
        if difficulty < 1 or difficulty > 5:
            difficulty = 6 if slot == 7 else difficulty
        difficulty_name = {1: "Basic", 2: "Advanced", 3: "Expert",
                           4: "Master", 5: "Re:MASTER", 6: "宴"}.get(difficulty, "?")
    bpm_whole = None
    try:
        bpm_whole = float(meta.get("wholebpm", ""))
    except Exception:
        pass

    raw = {
        # metadata
        "song_id": meta.get("shortid") or "",
        "chart_id": "%s-%s" % (meta.get("shortid") or "", slot),
        "title": meta.get("title", ""),
        "category": genre,
        "slot": slot,
        "difficulty": difficulty,
        "difficulty_name": difficulty_name,
        "level": level_raw,
        "level_num": level_num,
        "charter": meta.get(f"des_{slot}", "").strip(),
        "version": meta.get("version", ""),
        "path": path,
        "bpm": bpm_whole if bpm_whole is not None else parsed["bpm_initial"],
        "bpm_initial": parsed["bpm_initial"],
        "bpm_min": parsed["bpm_min"],
        "bpm_max": parsed["bpm_max"],
        "bpm_changes": bpm_changes,
        "bpm_jump": bpm_jump,
        # duration / density
        "duration": duration,
        "measures": parsed["measures"],
        "total_notes": total,
        "tap": counts["tap"],
        "hold": counts["hold"],
        "slide": counts["slide"],
        "touch": counts["touch"],
        "break": counts["break"],
        "touch_hold": parsed.get("touch_hold_count", 0),
        "notes_per_sec": nps,
        "notes_per_sec_active": nps_active,
        "peak_density_1s": peak1,
        "peak_density_2s": peak2,
        "peak_density_4s": peak4,
        "density_p50_2s": p50_2,
        "density_p95_2s": p95_2,
        "density_p99_2s": p99_2,
        "peak_nps_2s": peak2 / 2.0,
        "note_time_first": note_times[0] if note_times else 0.0,
        "note_time_last": note_times[-1] if note_times else 0.0,
        # composition
        "tap_ratio": _safe_div(counts["tap"], total),
        "hold_ratio": _safe_div(counts["hold"], total),
        "slide_ratio": _safe_div(counts["slide"], total),
        "touch_ratio": _safe_div(counts["touch"], total),
        "break_ratio": _safe_div(counts["break"], total),
        "touch_related_ratio": _safe_div(counts["touch"] + parsed.get("touch_hold_count", 0), total),
        "slide_related_ratio": _safe_div(slide_total_all, total),
        "slide_group_count": slide_total_all,
        "circle_slide_ratio": _safe_div(circle_slides, slide_total_all),
        "slide_short_count": short_slides,
        "slide_long_count": long_slides,
        "long_hold_count": parsed.get("long_hold_count", 0),
        "hold_duration_seconds": parsed.get("hold_duration_seconds", 0.0),
        "slide_duration_seconds": parsed.get("slide_duration_seconds", 0.0),
        # chords
        "physical_taps": phys_taps,
        "double_ratio": double_ratio,
        "double_share": double_share,
        "chord_group_ratio": chord_group_ratio,
        "max_chord": max_chord,
        "triple_groups": triple_groups,
        "quad_groups": quad_groups,
        # pattern counts
        "trill_notes": trill_notes,
        "hand_alt_notes": hand_alt_notes,
        "one_hand_notes": one_hand_notes,
        "same_pos_notes": same_pos_notes,
        "jump_notes": jump_notes,
        "spin_tap_notes": spin_tap_notes,
        "spin_tap_share": _safe_div(spin_tap_notes, total),
        # rhythm fractions
        "rhythm_24_onsets": rhythm24_o,
        "rhythm_32_onsets": rhythm32_o,
        "rhythm_16_onsets": rhythm16_o,
        "swing_note_trio": swing_trio,
        "frac_24th": frac24,
        "frac_32nd": frac32,
        "frac_16th": frac16,
        "frac_12th": frac12,
        "frac_8th": frac8,
        # sustain / rest
        "sustain_time_share": sustain_time_share,
        "rest_total": rest_total,
        "rest_max": rest_max,
    }

    # ---- fine-tag raw values (every one is a non-negative number) ----
    raw_fine = {
        "trill_same_hand": _safe_div(trill_same, total),
        "trill_cross_hand": _safe_div(trill_cross, total),
        "trill_chord": _safe_div(trill_chord_taps, total),
        "trill_cw": _safe_div(trill_cw, total),
        "trill_ccw": _safe_div(trill_ccw, total),
        "stair_up": _safe_div(stair_up, total),
        "stair_down": _safe_div(stair_down, total),
        "stair_turnback": _safe_div(turnback, total),
        "stair_hand_switch": _safe_div(stair_switch, total),
        "double": double_share,
        "double_slide": _safe_div(chord_slide_taps, total),
        "same_pos": _safe_div(same_pos_notes, total),
        "slide_short": _safe_div(short_slides, total),
        "slide_long": _safe_div(long_slides, total),
        "slide_polyline": _safe_div(polyline_slides, total),
        "slide_circle": _safe_div(circle_slides, total),
        "slide_multi_branch": _safe_div(multi_branch_slides, total),
        "slide_snake": _safe_div(snake_slides, total),
        "sweep_h": _safe_div(sweep_h, total),
        "sweep_v": _safe_div(sweep_v, total),
        "touch_single": _safe_div(touch_single, total),
        "touch_double": _safe_div(touch_double, total),
        "touch_slide": _safe_div(touch_slide, total),
        "rhythm_24": _safe_div(rhythm24_n, total),
        "rhythm_32": _safe_div(rhythm32_n, total),
        "rhythm_16": _safe_div(rhythm16_n, total),
        "swing": _safe_div(swing_n, total),
        "tempo_change": float(bpm_changes),
        "bpm_jump": float(bpm_jump),
        "peak_density": float(peak2),
        "duration": float(duration),
        "sustain": float(sustain_time_share),
        "rest": float(rest_max),
        "one_hand": _safe_div(one_hand_notes, total),
        "cross_hand": _safe_div(cross_hand_notes, total),
        "backhand": _safe_div(sum(1 for _ in ()), total),  # filled below
        "hand_alt": _safe_div(hand_alt_notes, total),
        "jump": _safe_div(jump_notes, total),
    }

    # proxy for backhand: wide same-hand trills (distance >= 3 around the ring)
    backhand_notes = 0
    # Re-scan runs cheaply for this one metric.
    for run in runs:
        n = len(run)
        pos = [fr["pure_pos"] for fr in run]
        i = 0
        while i + 3 < n:
            a, b = pos[i], pos[i + 1]
            if a == b:
                i += 1
                continue
            j = i + 2
            while j < n and pos[j] == (a if (j - i) % 2 == 0 else b):
                j += 1
            length = j - i
            if length >= 4 and ((a in RIGHT and b in RIGHT) or (a in LEFT and b in LEFT)) \
                    and abs(_circular_delta(a, b)) >= 3:
                backhand_notes += length
                i = j
            else:
                i += 1
    raw_fine["backhand"] = _safe_div(backhand_notes, total)

    raw.update(raw_fine)

    # Fine tag raw view with display names (used by extractor)
    raw["_fine_raw_named"] = {name: raw_fine[key] for name, key, _group in FINE_TAGS}
    return raw
