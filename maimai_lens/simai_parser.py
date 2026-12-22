# -*- coding: utf-8 -*-
"""A tolerant parser for the simai charts in maicharts_full.

Only the parts of the format that are needed for statistical analysis are
implemented.  The parser was written after reading maiconverter 0.14.5's
Lark grammar and then checking every token shape that occurs in the 7095
charts of this repository.

Supported syntax
----------------
* timing:  ``(bpm)`` and ``{divisor}`` controls; a chart fragment is
  ``1/divisor`` of a measure, default divisor 4
* taps / holds:  ``1``, ``1h[4:1]``, ``1b``, ``1xh``, ``1bh[2:1]`` ...
* slides:  ``1-2[4:1]``, ``1>2``, ``1<2``, ``1p2``, ``1pp2``, ``1q2``,
  ``1qq2``, ``1s2``, ``1v2``, ``1w2``, ``1z2``, ``1V53``, star-chains
  (``1-2[4:1]*3-4[4:1]``), dash chains (``1-2-3``), break slides
  (``1b-2``, ``1-2b``) and tapless slides (``1?-2``)
* touch notes:  ``A1``-``A8``, ``B1``-``B8``, ``C``/``C0``/``C1``/``C2``,
  ``D1``-``D8``, ``E1``-``E8`` with ``h`` (hold) and ``f`` (firework)
* the chart terminator ``E``

Count conventions were calibrated against waterfish's ``music_data``
(``/tmp/df_music.json``):  the ``tap`` count includes the implicit star tap
of a slide, touch-holds are counted as holds and break notes are counted
only in the break bucket.  A star-chain slide contributes one slide per
``*``-separated branch; a dash-chain slide is one slide note.
"""
from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Regular expressions
# ---------------------------------------------------------------------------
CTRL_RE = re.compile(r"\([^)]*\)|\{[^}]*\}")
BPM_RE = re.compile(r"\(([^)]*)\)")
DIV_RE = re.compile(r"\{([^}]*)\}")
TOUCH_RE = re.compile(r"^(C[012]?|[ABDE][0-8])([hfe]*)(\[[^\]]*\])?$")
TAP_RE = re.compile(r"^([0-8])([hbex$]*)(\[[^\]]*\])?$")
DUR_RE = re.compile(r"\[([^\]]*)\]")
DUR_STD_RE = re.compile(r"^\[([0-9.]+):([0-9.]+)\]$")
DUR_CUSTOM_BPM_RE = re.compile(r"^\[([0-9.]+)#([0-9.]+):([0-9.]+)\]$")
DUR_HASH2_RE = re.compile(r"^\[([0-9.]*)##([0-9.]+)\]$")
DUR_HASH1_RE = re.compile(r"^\[#([0-9.]+)\]$")

CIRCLE_PATTERNS = {"p", "pp", "q", "qq"}


class SimaiParseError(Exception):
    pass


def parse_slide_token(token: str) -> Optional[dict]:
    """Parse a slide token.  Return None if *token* is not a slide."""
    i = 1
    lead_mods = ""
    while i < len(token) and token[i] in "b@x?$!":
        lead_mods += token[i]
        i += 1
    if i >= len(token):
        return None
    edges = []
    while i < len(token):
        star = False
        if token[i] == "*":
            star = True
            i += 1
        if i >= len(token):
            return None
        c = token[i]
        if c == "V":
            if i + 1 >= len(token) or not token[i + 1].isdigit():
                return None
            pat = "V" + token[i + 1]
            i += 2
        elif c in "pq":
            pat = c
            i += 1
            if i < len(token) and token[i] == c:
                pat += c
                i += 1
        elif c in "-^<>szvw":
            pat = c
            i += 1
        else:
            return None
        if i >= len(token) or not token[i].isdigit():
            return None
        end = token[i]
        i += 1
        # modifiers may be written before or after the duration
        tmods = ""
        while i < len(token) and token[i] in "b@x?$!":
            tmods += token[i]
            i += 1
        dur = ""
        if i < len(token) and token[i] == "[":
            j = token.find("]", i)
            if j < 0:
                return None
            dur = token[i:j + 1]
            i = j + 1
        while i < len(token) and token[i] in "b@x?$!":
            tmods += token[i]
            i += 1
        edges.append({"pat": pat, "end": end, "mods": tmods, "dur": dur, "star": star})
        if i >= len(token):
            break
        # the next edge starts with a pattern character or a '*'
        if token[i] not in "-^<>szvwpqV*":
            return None
    if not edges:
        return None
    return {"mods": lead_mods, "edges": edges}


def slide_break_groups(parsed: dict) -> List[List[dict]]:
    """Split a slide's edges into the branches separated by ``*``."""
    groups: List[List[dict]] = []
    cur = [parsed["edges"][0]]
    for edge in parsed["edges"][1:]:
        if edge["star"]:
            groups.append(cur)
            cur = [edge]
        else:
            cur.append(edge)
    groups.append(cur)
    return groups


def parse_duration(duration: str) -> float:
    """Return a hold/slide duration in measures when written as ``[x:y]``.

    Other duration formats (absolute seconds, custom BPM) are converted by
    :func:`parse_duration_seconds` because they depend on the local BPM.
    """
    if not duration:
        return 0.0
    m = DUR_STD_RE.match(duration)
    if m:
        try:
            return float(m.group(2)) / float(m.group(1))
        except ZeroDivisionError:
            return 0.0
    return 0.0


def parse_duration_seconds(duration: str, bpm: float) -> float:
    """Convert a bracket duration to seconds.

    Formats found in this corpus / documented by simai:

    * ``[4:1]``       standard fraction of a measure (4:1 = 1/4 measure)
    * ``[120#4:1]``   fraction of a measure at a custom BPM (not in this corpus)
    * ``[#2.5]``      absolute seconds
    * ``[0.4##0.6]``  ``[wait_seconds##slide_seconds]`` (old converter output)
    """
    if not duration or bpm <= 0:
        return 0.0
    m = DUR_HASH2_RE.match(duration)
    if m:
        try:
            return float(m.group(2))
        except ValueError:
            return 0.0
    m = DUR_HASH1_RE.match(duration)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return 0.0
    m = DUR_CUSTOM_BPM_RE.match(duration)
    if m:
        try:
            bpm_custom = float(m.group(1))
            measures = float(m.group(3)) / float(m.group(2))
            if bpm_custom > 0:
                return measures * 4.0 * 60.0 / bpm_custom
        except (ValueError, ZeroDivisionError):
            return 0.0
    m = DUR_STD_RE.match(duration)
    if m:
        try:
            measures = float(m.group(2)) / float(m.group(1))
            return measures * 4.0 * 60.0 / bpm
        except (ValueError, ZeroDivisionError):
            return 0.0
    return 0.0


def split_chart_sections(text: str) -> Dict[int, str]:
    """Return ``{inote_index: chart_text}`` for one maidata file."""
    result: Dict[int, str] = {}
    matches = list(re.finditer(r"&inote_(\d+)=", text))
    for idx, match in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[match.end():end]
        # the next metadata line (usually a blank line and then &...) ends it
        cut = re.search(r"\n&", body)
        if cut:
            body = body[:cut.start()]
        result[int(match.group(1))] = body
    return result


def parse_metadata(text: str) -> dict:
    meta: Dict[str, object] = {}
    for line in text.splitlines():
        if not line.startswith("&"):
            continue
        key, sep, value = line[1:].partition("=")
        if not sep:
            continue
        if key.startswith("inote_"):
            continue
        meta[key] = value.strip()
    return meta


def _touch_parse(tok: str) -> Optional[Tuple[str, str]]:
    m = TOUCH_RE.match(tok)
    if m:
        return m.group(2), m.group(3) or ""
    return None


def parse_chart(chart_text: str, wholebpm: Optional[float] = None) -> dict:
    """Parse one chart body.

    The returned dictionary contains counts, timing information and
    fragment-level data used for feature extraction.  Note: this function
    raises :class:`SimaiParseError` on an unknown note token.  ``parse_chart``
    is strict by design; :func:`parse_chart_tolerant` wraps it and falls back
    to a regex parser.
    """
    chart = re.sub(r"\s+", "", chart_text)
    bpm = wholebpm if wholebpm else 120.0
    if bpm <= 0:
        bpm = 120.0
    div = 4.0
    time = 0.0
    measure = 0.0

    counts = {"tap": 0, "hold": 0, "slide": 0, "touch": 0, "break": 0}
    note_times: List[float] = []
    note_beats: List[float] = []
    tap_groups: List[dict] = []
    slide_groups: List[dict] = []
    fragment_events: List[dict] = []  # fragments that contain at least one note
    bpm_events: List[Tuple[float, float]] = []
    warnings: List[str] = []
    first_bpm: Optional[float] = None
    unknown_tokens: List[str] = []
    touch_hold_count = 0
    hold_duration_measures = 0.0
    long_hold_count = 0
    slide_duration_measures = 0.0
    hold_duration_seconds = 0.0
    hold_duration_beats = 0.0
    slide_duration_seconds = 0.0
    slide_duration_beats = 0.0
    sustain_intervals = []

    if not chart:
        raise SimaiParseError("empty chart")

    fragments = chart.split(",")
    for frag in fragments:
        # controls ------------------------------------------------------
        for b in BPM_RE.findall(frag):
            try:
                value = float(b)
            except ValueError:
                raise SimaiParseError("bad bpm: %r" % (b,))
            if value <= 0:
                raise SimaiParseError("non-positive bpm: %r" % (b,))
            bpm = value
            if first_bpm is None:
                first_bpm = bpm
            bpm_events.append((measure, bpm))
        for dv in DIV_RE.findall(frag):
            try:
                value = float(dv)
            except ValueError:
                raise SimaiParseError("bad divisor: %r" % (dv,))
            if value <= 0:
                raise SimaiParseError("non-positive divisor: %r" % (dv,))
            div = value

        clean = CTRL_RE.sub("", frag)
        tokens = [t for t in clean.split("/") if t]
        if tokens and tokens[-1] == "E":
            tokens = tokens[:-1]
            # E is a terminator on its own line; it never has a comma after it
        # Sometimes E is glued to the beginning of a token with no comma?  It is
        # not in this corpus.  A whitespace-stripped lone E is handled above.

        beat = measure * 4.0
        frag_tap_positions: List[int] = []
        frag_has_any_note = False
        frag_token_kinds: List[str] = []
        frag_pure_position: Optional[int] = None
        frag_pure_candidate = False
        frag_touch_count = 0
        frag_slide_group_count = 0
        frag_slide_token_count = 0

        for raw_tok in tokens:
            tok = raw_tok.lstrip("`")
            if not tok:
                continue
            if tok == "E":
                continue
            # touch -----------------------------------------------------
            tcheck = _touch_parse(tok)
            if tcheck:
                mods, dur = tcheck
                frag_has_any_note = True
                frag_token_kinds.append("touch")
                frag_touch_count += 1
                if "h" in mods:
                    counts["hold"] += 1
                    touch_hold_count += 1
                    dval = parse_duration(dur)
                    dsec = parse_duration_seconds(dur, bpm)
                    hold_duration_measures += dval
                    hold_duration_seconds += dsec
                    dbeats = dsec * bpm / 60.0
                    hold_duration_beats += dbeats
                    if dsec > 0:
                        sustain_intervals.append((time, time + dsec, "touch_hold"))
                    if dbeats >= 4.0:
                        long_hold_count += 1
                else:
                    counts["touch"] += 1
                note_times.append(time)
                note_beats.append(beat)
                frag_pure_candidate = False
                continue
            # tap / hold ------------------------------------------------
            tm = TAP_RE.match(tok)
            if tm:
                pos = int(tm.group(1))
                mods = tm.group(2)
                frag_has_any_note = True
                frag_token_kinds.append("tap")
                frag_tap_positions.append(pos)
                if "h" in mods:
                    if "b" in mods:
                        counts["break"] += 1
                    else:
                        counts["hold"] += 1
                    rawdur = tm.group(3) or ""
                    dval = parse_duration(rawdur)
                    dsec = parse_duration_seconds(rawdur, bpm)
                    hold_duration_measures += dval
                    hold_duration_seconds += dsec
                    dbeats = dsec * bpm / 60.0
                    hold_duration_beats += dbeats
                    if dsec > 0:
                        sustain_intervals.append((time, time + dsec, "hold"))
                    if dbeats >= 4.0:
                        long_hold_count += 1
                else:
                    if "b" in mods:
                        counts["break"] += 1
                    else:
                        counts["tap"] += 1
                note_times.append(time)
                note_beats.append(beat)
                frag_pure_candidate = True
                frag_pure_position = pos
                continue
            # slide -----------------------------------------------------
            sp = parse_slide_token(tok)
            if sp:
                groups = slide_break_groups(sp)
                tapless = any(ch in sp["mods"] for ch in "?!$")
                frag_has_any_note = True
                frag_token_kinds.append("slide")
                frag_slide_token_count += 1
                frag_slide_group_count += len(groups)
                # the implicit star tap
                if not tapless:
                    if "b" in sp["mods"]:
                        counts["break"] += 1
                    else:
                        counts["tap"] += 1
                    frag_tap_positions.append(int(tok[0]))
                    note_times.append(time)
                    note_beats.append(beat)
                # each '*' branch is one slide note
                for group in groups:
                    is_break = any("b" in edge["mods"] for edge in group)
                    if is_break:
                        counts["break"] += 1
                    else:
                        counts["slide"] += 1
                    note_times.append(time)
                    note_beats.append(beat)
                    gdurs = [parse_duration(edge["dur"]) for edge in group]
                    gdur = next((v for v in reversed(gdurs) if v > 0), 0.0)
                    gsecs = [parse_duration_seconds(edge["dur"], bpm) for edge in group]
                    gsec = next((v for v in reversed(gsecs) if v > 0), 0.0)
                    slide_duration_measures += gdur
                    slide_duration_seconds += gsec
                    gbeats = gsec * bpm / 60.0
                    slide_duration_beats += gbeats
                    if gsec > 0:
                        sustain_intervals.append((time, time + gsec, "slide"))
                    slide_groups.append({
                        "time": time,
                        "beat": beat,
                        "mods": sp["mods"],
                        "break": is_break,
                        "circle": any(edge["pat"] in CIRCLE_PATTERNS for edge in group),
                        "patterns": [edge["pat"] for edge in group],
                        "durations": [edge["dur"] for edge in group],
                        "duration": gdur,
                        "duration_seconds": gsec,
                        "duration_beats": gbeats,
                        "branch_count": len(groups),
                        "start": int(tok[0]),
                    })
                frag_pure_candidate = False
                continue
            # unknown ---------------------------------------------------
            unknown_tokens.append(tok)
            raise SimaiParseError("unknown token: %r" % (tok,))

        # only a fragment containing exactly one plain tap is a "pure" tap
        # for trill / stair sequence detection
        if frag_has_any_note:
            if (
                len(tokens) == 1
                and frag_token_kinds == ["tap"]
                and "h" not in tokens[0].lstrip("`")
                and not _touch_parse(tokens[0].lstrip("`"))
            ):
                # it is a tap token, and there are no other notes in this fragment
                frag_pure_position = frag_pure_position
            else:
                frag_pure_position = None
            fragment_events.append({
                "time": time,
                "beat": beat,
                "pure_pos": frag_pure_position,
                "has_note": True,
                "divisor": div,
                "touch_count": frag_touch_count,
                "slide_group_count": frag_slide_group_count,
                "slide_token_count": frag_slide_token_count,
                "tap_count": len(frag_tap_positions),
                "is_chord": len(frag_tap_positions) >= 2,
            })
            tap_groups.append({"time": time, "beat": beat, "positions": frag_tap_positions})

        # advance ------------------------------------------------------
        time += (4.0 * 60.0 / bpm) / div
        measure += 1.0 / div

    # Initial BPM: the first explicit (bpm) if present, otherwise wholebpm.
    if first_bpm is None:
        first_bpm = wholebpm if wholebpm else 120.0

    return {
        "counts": counts,
        "note_times": note_times,
        "note_beats": note_beats,
        "tap_groups": tap_groups,
        "slide_groups": slide_groups,
        "fragments": fragment_events,
        "bpm_events": bpm_events,
        "bpm_initial": first_bpm,
        "bpm_min": min([b for _, b in bpm_events], default=first_bpm) if bpm_events else first_bpm,
        "bpm_max": max([b for _, b in bpm_events], default=first_bpm) if bpm_events else first_bpm,
        "duration": time,
        "measures": measure,
        "warnings": warnings,
        "unknown_tokens": unknown_tokens,
        "tap_positions_total": sum(len(g["positions"]) for g in tap_groups),
        "touch_hold_count": touch_hold_count,
        "hold_duration_measures": hold_duration_measures,
        "long_hold_count": long_hold_count,
        "slide_duration_measures": slide_duration_measures,
        "hold_duration_seconds": hold_duration_seconds,
        "hold_duration_beats": hold_duration_beats,
        "slide_duration_seconds": slide_duration_seconds,
        "slide_duration_beats": slide_duration_beats,
        "sustain_intervals": sustain_intervals,
    }


# ---------------------------------------------------------------------------
# Degraded fallback parser
# ---------------------------------------------------------------------------
def parse_chart_fallback(chart_text: str, wholebpm: Optional[float] = None) -> dict:
    """Regex-only fallback used when :func:`parse_chart` fails.

    The fallback cannot recover full timing for every token shape, but it
    returns BPM, a best-effort note count and the chart duration, which is
    what the task requires from the degraded path.
    """
    chart = re.sub(r"\s+", "", chart_text)
    bpms = []
    for b in BPM_RE.findall(chart):
        try:
            v = float(b)
            if v > 0:
                bpms.append(v)
        except ValueError:
            pass
    bpm = bpms[0] if bpms else (wholebpm or 120.0)
    # best-effort duration: walk fragments with the current bpm/divisor
    div = 4.0
    cur_bpm = bpm
    time = 0.0
    for frag in chart.split(","):
        for b in BPM_RE.findall(frag):
            try:
                v = float(b)
                if v > 0:
                    cur_bpm = v
            except ValueError:
                pass
        for dv in DIV_RE.findall(frag):
            try:
                v = float(dv)
                if v > 0:
                    div = v
            except ValueError:
                pass
        time += (4.0 * 60.0 / cur_bpm) / div
    # count note tokens without knowing their semantic class
    clean = CTRL_RE.sub("", chart)
    pieces = [p.strip() for p in clean.split(",") if p.strip()]
    total = 0
    for piece in pieces:
        for tok in piece.split("/"):
            tok = tok.lstrip("`").strip()
            if not tok or tok == "E":
                continue
            total += 1
    return {
        "counts": {"tap": total, "hold": 0, "slide": 0, "touch": 0, "break": 0},
        "note_times": [],
        "note_beats": [],
        "tap_groups": [],
        "slide_groups": [],
        "fragments": [],
        "bpm_events": [],
        "bpm_initial": bpm,
        "bpm_min": bpm,
        "bpm_max": bpm,
        "duration": time,
        "measures": 0.0,
        "warnings": ["fallback parser"],
        "unknown_tokens": [],
        "tap_positions_total": 0,
        "touch_hold_count": 0,
        "hold_duration_measures": 0.0,
        "long_hold_count": 0,
        "slide_duration_measures": 0.0,
        "hold_duration_seconds": 0.0,
        "hold_duration_beats": 0.0,
        "slide_duration_seconds": 0.0,
        "slide_duration_beats": 0.0,
        "sustain_intervals": [],
        "fallback": True,
    }


def parse_chart_tolerant(chart_text: str, wholebpm: Optional[float] = None) -> dict:
    try:
        return parse_chart(chart_text, wholebpm=wholebpm)
    except Exception as exc:  # deliberately broad: the fallback must always work
        result = parse_chart_fallback(chart_text, wholebpm=wholebpm)
        result["error"] = str(exc)
        return result
