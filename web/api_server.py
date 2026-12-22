# -*- coding: utf-8 -*-
"""Static PWA server + B50 QR API (maimai-py ArcadeProvider)."""
import asyncio, json, os, sys, threading, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
CRED_PATH = os.path.join(os.environ.get("MAIMAI_LENS_DATA", os.path.join(HERE, "..", "data")), "b50_credentials.json")

_lock = threading.Lock()


def _load_cred():
    try:
        with open(CRED_PATH, "r", encoding="utf-8") as f:
            return (json.load(f) or {}).get("credentials")
    except Exception:
        return None


def _save_cred(cred):
    os.makedirs(os.path.dirname(CRED_PATH), exist_ok=True)
    with open(CRED_PATH, "w", encoding="utf-8") as f:
        json.dump({"credentials": cred}, f)
    try:
        os.chmod(CRED_PATH, 0o600)
    except Exception:
        pass


def _ser_score(s):
    def en(v):
        return getattr(v, "name", None) or getattr(v, "value", None) or (str(v) if v is not None else None)
    return {
        "id": s.id, "title": s.title, "type": en(s.type),
        "level": s.level, "level_index": en(s.level_index),
        "level_value": s.level_value,
        "achievements": s.achievements, "dx_score": s.dx_score,
        "dx_rating": s.dx_rating, "rate": en(s.rate),
        "fc": en(s.fc), "fs": en(s.fs), "dx_star": getattr(s, "dx_star", None),
    }


async def _fetch_with_cred(cred):
    from maimai_py import MaimaiClient, ArcadeProvider, PlayerIdentifier
    c = MaimaiClient()
    ident = PlayerIdentifier(credentials=cred)
    b = await c.bests(ident, provider=ArcadeProvider())
    return {
        "ok": True,
        "rating": b.rating,
        "rating_b35": getattr(b, "rating_b35", None),
        "rating_b15": getattr(b, "rating_b15", None),
        "b35": [_ser_score(s) for s in b.scores_b35],
        "b15": [_ser_score(s) for s in b.scores_b15],
    }


async def _login(qr):
    from maimai_py import MaimaiClient, ArcadeProvider, PlayerIdentifier
    c = MaimaiClient()
    ident = await c.qrcode(qr)
    cred = ident.credentials
    out = await _fetch_with_cred(cred)
    out["credentials_saved"] = True
    return cred, out


_CACHE = {}


def _rows():
    if "rows" not in _CACHE:
        from maimai_lens import b50
        _CACHE["rows"] = b50.load_features()
    return _CACHE["rows"]


def _pc_map():
    if "pcmap" not in _CACHE:
        from maimai_lens import b50
        m = {}
        try:
            recs = b50.normalize_scores(json.load(open(os.path.join(os.environ.get("MAIMAI_LENS_DATA", os.path.join(REPO_ROOT, "data")), "pc_records.json"), encoding="utf-8")))
            for r in recs:
                m[(str(r["song_id"]), r["difficulty"])] = r
            _CACHE["pcrecs"] = recs
        except Exception:
            _CACHE["pcrecs"] = []
        _CACHE["pcmap"] = m
    return _CACHE["pcmap"]


def _chart_stats():
    if "stats" not in _CACHE:
        path = os.path.join(os.environ.get("MAIMAI_LENS_DATA", os.path.join(REPO_ROOT, "data")), "chart_stats.json")
        try:
            _CACHE["stats"] = json.load(open(path, encoding="utf-8"))["charts"]
        except Exception:
            _CACHE["stats"] = None
    return _CACHE["stats"]


def _chart_brief(c):
    return {"title": c.get("title"), "difficulty_name": c.get("difficulty_name"),
            "level": c.get("level"), "level_num": c.get("level_num"),
            "chart_id": c.get("chart_id"), "song_id": c.get("song_id")}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def log_message(self, fmt, *args):
        if "/api/" in (self.path or ""):
            sys.stderr.write("[api] " + (fmt % args) + "\n")

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        raw = self.path.split("?")[0]
        # serve precompressed charts.json for mobile networks
        if raw.endswith(".json") and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            gz = os.path.join(HERE, raw.lstrip("/") + ".gz")
            if os.path.exists(gz):
                import gzip as _gz
                data = open(gz, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
                return
        if raw in ("/api/breakdown", "/api/focus", "/api/analysis"):
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if raw == "/api/analysis":
                    out = _api_analysis(qs); return self._json(200, out)
                if raw == "/api/breakdown":
                    out = _api_breakdown(qs); return self._json(200, out)
                out = _api_focus(qs); return self._json(200, out)
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
        if raw == "/api/b50":
            if not _load_cred():
                return self._json(404, {"ok": False, "error": "未绑定：请先提交一次玩家二维码"})
            try:
                with _lock:
                    out = asyncio.run(_fetch_with_cred(_load_cred()))
                return self._json(200, out)
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] == "/api/b50":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n) or b"{}")
                qr = (data.get("qr") or "").strip()
                if not qr.startswith("SGWCMAID"):
                    return self._json(400, {"ok": False, "error": "二维码应以 SGWCMAID 开头"})
                with _lock:
                    cred, out = asyncio.run(_login(qr))
                    _save_cred(cred)
                return self._json(200, out)
            except Exception as e:
                return self._json(400, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
        return self._json(404, {"ok": False, "error": "not found"})

    def end_headers(self):
        # allow service worker + manifest on HTTPS
        super().end_headers()


def _qs(qs, name, default=None):
    v = qs.get(name)
    return v[0] if v else default


def _api_breakdown(qs):
    from maimai_lens import chain, segment
    rows = _rows()
    target, _ = chain.search_target(rows, _qs(qs, "query"), _qs(qs, "difficulty", "Master"), _qs(qs, "chart_id"))
    n = int(_qs(qs, "segments", 8))
    segs = segment.segment_target(target, n)
    out = []
    for i, (t0, t1, f) in enumerate(segs, 1):
        tags = sorted(f["fine_tags"].items(), key=lambda kv: -kv[1])[:6]
        out.append({"index": i, "t0": round(t0, 1), "t1": round(t1, 1),
                    "nps": round(f["notes_per_sec"], 2), "peak": f.get("peak_density_2s"),
                    "tags": [{"tag": k, "strength": round(v, 3)} for k, v in tags]})
    return {"ok": True, "target": _chart_brief(target), "segments": out}


def _api_focus(qs):
    from maimai_lens import chain, greedy
    rows = _rows()
    target, _ = chain.search_target(rows, _qs(qs, "query"), _qs(qs, "difficulty", "Master"), _qs(qs, "chart_id"))
    focus = [t.strip() for t in (_qs(qs, "focus_tags") or "").split(",") if t.strip()]
    step_rows = greedy.greedy_chain(
        target, rows,
        floor=float(_qs(qs, "floor", 13.0)),
        max_drop=float(_qs(qs, "max_drop", 0.8)),
        max_steps=int(_qs(qs, "max_steps", 12)),
        focus=focus or None,
        min_focus=float(_qs(qs, "min_focus", 0.3)),
        focus_beta=float(_qs(qs, "beta", 0.3)),
    )
    pm = _pc_map()
    steps = []
    for r in step_rows:
        p = pm.get((str(r["song_id"]), r["difficulty"]))
        steps.append(dict(_chart_brief(r), sim=round(r.get("_sim", 0), 3),
                          weak=round(r.get("_weak", 0), 3),
                          ach=round(p["achievement"], 4) if p else None,
                          pc=p["play_count"] if p else None))
    return {"ok": True, "target": _chart_brief(target), "steps": steps}


def _api_analysis(qs):
    from maimai_lens import b50
    rows = _rows()
    pc = os.path.join(os.environ.get("MAIMAI_LENS_DATA", os.path.join(REPO_ROOT, "data")), "pc_records.json")
    recs = b50.match(b50.normalize_scores(json.load(open(pc, encoding="utf-8"))), rows)
    stats = _chart_stats()
    level_min = float(_qs(qs, "level_min", 14.0))
    weak = b50.weak_tag_table(recs)
    q = b50.quadrants(recs, rows, stats, level_min=level_min)
    buckets = {"真卡点": [], "没练": [], "强项": [], "已掌握": []}
    for r in q:
        low = r["rel_ach"] < 0
        hi = r["rel_pc"] > 0
        key = "真卡点" if low and hi else "没练" if low else "已掌握" if hi else "强项"
        buckets[key].append(r)
    buckets["真卡点"].sort(key=lambda r: r["rel_ach"])
    return {
        "ok": True,
        "count": len(recs),
        "weak": [{"tag": t, "avg": round(a, 2), "weight": round(w, 1)} for t, a, w in weak[:15]],
        "strong": [{"tag": t, "avg": round(a, 2), "weight": round(w, 1)} for t, a, w in weak[-10:]],
        "quadrants": {k: len(v) for k, v in buckets.items()},
        "stuck": [{"title": r["title"], "difficulty": r["difficulty"], "level": r["level"],
                   "ach": round(r["ach"], 4), "rel_ach": round(r["rel_ach"], 2),
                   "pc": r["pc"], "nbr_pc": round(r["nbr_pc"], 1),
                   "chart_id": r.get("chart_id"), "song_id": r.get("song_id")}
                  for r in buckets["真卡点"][:25]],
        "level_min": level_min,
    }



if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print("serving %s on http://127.0.0.1:%d" % (HERE, port), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
