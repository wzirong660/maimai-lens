# -*- coding: utf-8 -*-
"""LXNS public audio preview mapping.

The site does not fetch, download, cache or ship audio files.  The browser's
audio element streams the third-party public CDN directly:
``https://assets2.lxns.net/maimai/music/{cueId}.mp3`` (LXNS / 落雪咖啡屋).
This module only computes the public cueId; it performs no network I/O.
"""
from __future__ import annotations

LXNS_AUDIO_BASE = "https://assets2.lxns.net/maimai/music/"
LXNS_AUDIO_ATTRIBUTION = "LXNS 落雪咖啡屋公开音源"


def _positive_int(value):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def cue_id_for_row(row):
    """Return the public cueId for a chart/feature row, or None.

    An explicit cueId field (cueId/cue_id/cueid, or song.cueId) wins when it is
    positive.  Otherwise cueId = song.id % 10000, matching LXNS assets.  A
    missing/zero result means the preview must stay unavailable; no guessed
    fallback audio is used.
    """
    if not isinstance(row, dict):
        return None
    if row.get("missing_features") or row.get("features_missing"):
        return None
    for key in ("cueId", "cue_id", "cueid"):
        value = _positive_int(row.get(key))
        if value is not None:
            return value
    song = row.get("song")
    if isinstance(song, dict):
        for key in ("cueId", "cue_id", "cueid", "id"):
            value = _positive_int(song.get(key))
            if value is not None:
                return value
    song_id = _positive_int(row.get("song_id") or row.get("songId") or row.get("id"))
    if song_id is None:
        return None
    cue_id = song_id % 10000
    return cue_id if cue_id > 0 else None


def audio_url(cue_id):
    cue = _positive_int(cue_id)
    if cue is None:
        return None
    return LXNS_AUDIO_BASE + str(cue) + ".mp3"
