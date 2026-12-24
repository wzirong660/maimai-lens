# -*- coding: utf-8 -*-
"""Full player portrait for QQ commands.

The image is produced by the *website's* ``MaimaiB50Poster.renderFull`` from
``web/b50poster.js``.  The QQ renderer only supplies the current player's B50,
ability and analysis payload (the same payload builders used by the website
APIs) and then captures the canvas PNG in headless Chromium.  Nothing is
hard-coded from the old poster script: player name, rating, score counts, B50,
ability and the poster footer all come from current data.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from . import player

PORTRAIT_VERSION = "portrait-v1"
PORTRAIT_WIDTH = 1200
# The current website full portrait is about 1200x3458.  Guard against a
# broken/blank capture without pinning the height forever.
PORTRAIT_MIN_HEIGHT = 3000
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def _api():
    from web import api_server
    return api_server


def _avatar_url(uid, data_dir):
    player_dir = Path(data_dir) / "players" / str(uid)
    candidates = [player_dir / "portrait.jpg"]
    candidates.extend(sorted(player_dir.glob("portrait_*.jpg")))
    for path in candidates:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if data:
            return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
    # Deliberately invalid data URL: loadImage() resolves null and the poster
    # draws its normal initial-letter avatar fallback.
    return "data:image/png;base64,AAAA"


def build_payload(uid, data_dir):
    """Build the same data shape the B50 page posts into renderFull()."""
    api = _api()
    raw = player.load_raw(uid, data_dir)
    if not raw:
        raise ValueError("player data missing")
    rows = api._rows()
    data = player.build_b50(raw, rows)
    profile = player.build_profile(raw, rows)
    data["user"] = profile.get("user") or {}
    data["score_count"] = profile.get("score_count")
    data["total_pc"] = profile.get("total_pc")
    data["national_top_percent"] = api._national_top_percent(uid)
    data["meta"] = api._data_meta(uid, raw)
    ability = api._api_ability({}, uid)
    analysis = api._api_analysis({}, uid)
    if not ability.get("ok") or not analysis.get("ok"):
        raise ValueError("ability/analysis missing")
    return {
        "data": data,
        "ability": ability,
        "analysis": analysis,
        "avatar": _avatar_url(uid, data_dir),
    }


def _html(payload, web_uri, charts):
    json_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    charts_text = json.dumps(charts, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return """<!doctype html>
<html><head><meta charset="utf-8"><base href="%s"><style>body{margin:0;background:#fff}</style></head>
<body>
<script>window.__QQPortrait = %s;</script>
<script>window.__QQCharts = %s;</script>
<script src="b50.js"></script>
<script src="b50poster.js"></script>
<script>
(async function () {
  try {
    var charts = window.__QQCharts;
    var dataUrl = await MaimaiB50Poster.renderFull(
      window.__QQPortrait.data, charts, window.__QQPortrait.ability,
      window.__QQPortrait.analysis, { avatarUrl: window.__QQPortrait.avatar, dataUrl: true });
    var b64 = String(dataUrl).split(',')[1];
    var pre = document.createElement('pre');
    pre.id = 'portrait-b64';
    pre.textContent = b64;
    document.body.appendChild(pre);
    document.documentElement.dataset.portraitDone = '1';
  } catch (err) {
    document.documentElement.dataset.portraitError = String((err && err.stack) || err);
  }
})();
</script>
</body></html>""" % (web_uri, json_text, charts_text)


def _png_size(data):
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("poster is not a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _cache_key(card, bridge):
    uid = str(card.get("uid") or "")
    data_dir = Path(bridge.data_dir)
    parts = [PORTRAIT_VERSION, uid]
    for path in (
        data_dir / "players" / uid / "raw.json",
        data_dir / "players" / uid / "history.jsonl",
        data_dir / "features.jsonl",
        data_dir / "chart_stats.json",
        WEB / "data" / "charts.json",
        WEB / "b50poster.js",
        WEB / "b50.js",
        data_dir / "national_ranks.json",
    ):
        parts.append("%s:%s" % (path.name, path.stat().st_mtime_ns if path.is_file() else 0))
    player_dir = data_dir / "players" / uid
    for avatar in [player_dir / "portrait.jpg"] + sorted(player_dir.glob("portrait_*.jpg")):
        parts.append("avatar:%s" % (avatar.stat().st_mtime_ns if avatar.is_file() else 0))
    return hmac.new(bridge.secret().encode("utf-8"), "\n".join(parts).encode("utf-8"),
                    hashlib.sha256).hexdigest()[:20]


def _cleanup(outbox, now):
    for old in outbox.glob("qq-portrait-*.png"):
        try:
            if now - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass


def render(card, bridge):
    """Render the current player's full portrait; return [absolute png path]."""
    uid = card.get("uid")
    if not uid:
        raise ValueError("portrait needs a uid")
    from . import qq_images
    qq_images.OUTBOX.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(qq_images.OUTBOX, 0o755)
    except OSError:
        pass
    key = _cache_key(card, bridge)
    target = qq_images.OUTBOX / ("qq-portrait-%s.png" % key)
    if target.is_file() and target.stat().st_size > 1024:
        return [str(target)]
    browser = qq_images._browser()
    charts_path = WEB / "data" / "charts.json"
    if not charts_path.is_file():
        raise RuntimeError("charts.json missing")
    payload = build_payload(uid, bridge.data_dir)
    charts = json.loads(charts_path.read_text(encoding="utf-8"))
    html = _html(payload, WEB.resolve().as_uri() + "/", charts)
    with tempfile.TemporaryDirectory(prefix="maimai-qq-portrait-") as temp:
        html_path = Path(temp) / "portrait.html"
        html_path.write_text(html, encoding="utf-8")
        dom = ""
        match = None
        for attempt in range(3):
            prof = Path(temp) / ("chrome-profile-%d" % attempt)
            headless_flag = os.environ.get("MAIMAI_LENS_HEADLESS", "--headless=new")
            proc = subprocess.run([
                browser, headless_flag, "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                "--allow-file-access-from-files", "--virtual-time-budget=30000",
                "--user-data-dir=" + str(prof), "--dump-dom", html_path.resolve().as_uri(),
            ], capture_output=True, timeout=150)
            if proc.returncode == 0:
                dom = proc.stdout.decode("utf-8", "replace")
                match = re.search(r'<pre id="portrait-b64">([^<]*)</pre>', dom)
                if match:
                    break
        if not match:
            raise RuntimeError("portrait image missing")
        png = base64.b64decode(match.group(1))
        width, height = _png_size(png)
        if width != PORTRAIT_WIDTH or height < PORTRAIT_MIN_HEIGHT:
            raise RuntimeError("portrait dimensions invalid")
        tmp_out = target.with_name(target.name + ".tmp")
        tmp_out.write_bytes(png)
        os.chmod(tmp_out, 0o644)
        os.replace(tmp_out, target)
    _cleanup(qq_images.OUTBOX, time.time())
    return [str(target)]
