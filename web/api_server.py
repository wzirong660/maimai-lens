# -*- coding: utf-8 -*-
"""Static PWA server + B50 QR API (maimai-py ArcadeProvider)."""
import asyncio, json, os, sys, threading, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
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


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print("serving %s on http://127.0.0.1:%d" % (HERE, port), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
