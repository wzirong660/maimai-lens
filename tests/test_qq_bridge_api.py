# -*- coding: utf-8 -*-
import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import qq_bridge, qq_bridge_http, qq_images
from web import api_server


class QQBridgeApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        data_root = Path(__file__).resolve().parent.parent / "data"
        os.symlink((data_root / "players").resolve(), cls.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), cls.root / "features.jsonl")
        cls.bridge = qq_bridge.QQBridge(cls.root)
        cls.outbox = cls.root / "outbox"
        cls.patch_outbox = mock.patch.object(qq_images, "OUTBOX", cls.outbox)
        cls.patch_outbox.start()
        cls.sessions_path = cls.root / "sessions.json"
        cls.patch_sessions = mock.patch.object(api_server, "SESSIONS_PATH", cls.sessions_path)
        cls.patch_bridge = mock.patch.object(api_server, "_QQ_BRIDGE", cls.bridge)
        cls.patch_sessions.start()
        cls.patch_bridge.start()
        cls.sid117 = api_server._new_session("11753521")
        cls.sid106 = api_server._new_session("10667199")
        cls.server = api_server.LensHTTPServer(("127.0.0.1", 0), api_server.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.internal = qq_bridge_http.start_local_bridge(cls.root, port=0)
        cls.internal_port = cls.internal.server_address[1]
        cls.token = cls.bridge.internal_token()

    @classmethod
    def tearDownClass(cls):
        cls.internal.shutdown()
        cls.internal.server_close()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)
        cls.patch_bridge.stop()
        cls.patch_sessions.stop()
        cls.patch_outbox.stop()
        cls.tmp.cleanup()

    def call(self, method, path, *, cookie=None, body=None, port=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=20)
        h = {"Accept": "application/json"} if headers is None else dict(headers)
        if cookie:
            h["Cookie"] = "ml_sid=" + cookie
        if body is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(body)
        conn.request(method, path, body=body, headers=h)
        response = conn.getresponse()
        raw = response.read().decode("utf-8")
        conn.close()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        return response.status, payload, raw

    def test_website_session_code_and_isolation(self):
        key = "fake-api-openid-117"
        status, data, _ = self.call("POST", "/api/qq/bind-code")
        self.assertEqual(status, 404)
        status, data, _ = self.call("GET", "/api/qq/status")
        self.assertEqual(status, 404)
        # The body uid is ignored; the code belongs to the ml_sid session.
        status, data, raw = self.call("POST", "/api/qq/bind-code", cookie=self.sid117,
                                      body={"uid": "10667199"})
        self.assertEqual(status, 200)
        self.assertEqual(data["ok"], True)
        self.assertRegex(data["code"], r"^[0-9]{6}$")
        self.assertNotIn("11753521", raw)
        self.assertNotIn("10667199", raw)
        bound = self.bridge.bind(data["code"], key, nickname="接口测试")
        self.assertTrue(bound["ok"])
        status, data, raw = self.call("GET", "/api/qq/status", cookie=self.sid117)
        self.assertEqual(status, 200)
        self.assertTrue(data["bound"])
        self.assertEqual(data["nickname"], "接口测试")
        self.assertNotIn("11753521", raw)
        self.assertNotIn(key, raw)
        status, data, _ = self.call("GET", "/api/qq/status", cookie=self.sid106)
        self.assertEqual(status, 200)
        self.assertFalse(data["bound"])
        # Unbinding with another session's uid in the body must not touch 117.
        status, data, _ = self.call("POST", "/api/qq/unbind", cookie=self.sid106,
                                    body={"uid": "11753521"})
        self.assertEqual(status, 200)
        self.assertFalse(data["unbound"])
        status, data, _ = self.call("GET", "/api/qq/status", cookie=self.sid117)
        self.assertTrue(data["bound"])
        # The session without a player can still read its own empty status.
        status, data, _ = self.call("GET", "/api/qq/status", cookie=api_server._new_session("99999999"))
        self.assertEqual(status, 200)
        self.assertFalse(data["bound"])

    def test_public_server_has_no_internal_bridge_routes(self):
        for method, path, body in (
            ("POST", "/api/qq/bind", {"code": "123456", "qqOpenid": "fake-public"}),
            ("POST", "/api/qq/command", {"openid": "fake-public", "text": "B50"}),
            ("POST", "/api/qq/unbind-by-openid", {"openid": "fake-public"}),
        ):
            status, data, raw = self.call(method, path, body=body)
            self.assertEqual(status, 404, (method, path, status, raw))
        for path in ("/api/qq/b50?openid=fake-public", "/api/qq/status-by-openid?openid=fake-public"):
            status, data, raw = self.call("GET", path)
            self.assertEqual(status, 404, (path, status, raw))

    def test_loopback_bridge_requires_token_and_returns_b50(self):
        self.assertEqual(self.internal.server_address[0], "127.0.0.1")
        status, _, _ = self.call("GET", "/api/qq/health", port=self.internal_port)
        self.assertEqual(status, 401)
        status, _, _ = self.call("POST", "/api/qq/command", port=self.internal_port,
                                 body={"openid": "fake-public", "text": "B50"})
        self.assertEqual(status, 401)
        status, _, _ = self.call("GET", "/api/qq/health", port=self.internal_port,
                                 headers={"X-QQ-Bridge-Token": "wrong"})
        self.assertEqual(status, 401)
        status, data, _ = self.call("GET", "/api/qq/health", port=self.internal_port,
                                    headers={"X-QQ-Bridge-Token": self.token})
        self.assertEqual(status, 200)
        self.assertTrue(data["local_only"])
        code = self.bridge.generate_code("11753521")
        openid = "fake-loopback-openid-117"
        headers = {"X-QQ-Bridge-Token": self.token}
        status, data, raw = self.call("POST", "/api/qq/bind", port=self.internal_port, headers=headers,
                                      body={"code": code["code"], "qqOpenid": openid,
                                            "qqNickname": "环回测试"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertNotIn(openid, raw)
        self.assertNotIn("11753521", raw)
        status, data, raw = self.call("GET", "/api/qq/b50?openid=" + openid,
                                      port=self.internal_port, headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["summary"]["rating"], 15296)
        self.assertIn("Rating：15296", data["text"])
        self.assertNotIn(openid, raw)
        self.assertNotIn("11753521", raw)
        self.assertNotIn(self.token, raw)
        status, data, raw = self.call("POST", "/api/qq/command", port=self.internal_port,
                                      headers=headers, body={"openid": openid, "text": "B50"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["images"]), 1)
        self.assertTrue(Path(data["images"][0]).is_file())
        self.assertTrue(str(Path(data["images"][0]).resolve()).startswith(str(self.outbox.resolve())))
        self.assertIn("B50", data["caption"])
        self.assertIn("Rating：15296", data["fallback_text"])
        self.assertTrue(data["link"].endswith("#/b50"))
        status2, data2, raw2 = self.call("POST", "/api/qq/command", port=self.internal_port,
                                         headers=headers, body={"openid": openid, "text": "能力"})
        self.assertEqual(status2, 200)
        self.assertNotEqual(data2["images"], data["images"])
        self.assertIn("能力", data2["caption"])
        for value in (openid, "11753521", self.token):
            self.assertNotIn(value, raw)
            self.assertNotIn(value, raw2)
        status, data, _ = self.call("GET", "/api/qq/status-by-openid?openid=" + openid,
                                    port=self.internal_port, headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(data["status"]["bound"])
        status, data, _ = self.call("POST", "/api/qq/unbind-by-openid",
                                    port=self.internal_port, headers=headers, body={"openid": openid})
        self.assertEqual(status, 200)
        self.assertTrue(data["unbound"])

    def test_recommend_api_session_and_20_samples(self):
        status, data, _ = self.call("GET", "/api/recommend")
        self.assertEqual(status, 404)
        status, data, raw = self.call("GET", "/api/recommend", cookie=self.sid117)
        self.assertEqual(status, 200, raw)
        self.assertTrue(data["ok"])
        rec = data["recommendation"]
        self.assertIsNotNone(rec)
        self.assertIn(rec["mode"], ("b50", "played_out", "unplayed"))
        self.assertLess(rec["current_ach"] if rec["current_ach"] is not None else 0, 100.5)
        self.assertTrue(rec["strong_hits"])
        self.assertIsInstance(rec["index"], int)
        self.assertIn("B35", data["definition"])
        self.assertIn("B15", data["definition"])
        self.assertIn("当前全 CN", data["definition"])
        for value in ("11753521", "fake-api-openid-117"):
            self.assertNotIn(value, raw)
        modes = set()
        for _ in range(20):
            status, sample, raw = self.call("GET", "/api/recommend", cookie=self.sid117)
            self.assertEqual(status, 200, raw)
            item = sample["recommendation"]
            self.assertIsNotNone(item)
            modes.add(item["mode"])
            self.assertLess(item["current_ach"] if item["current_ach"] is not None else 0, 100.5)
            self.assertNotIn("11753521", raw)
            if item["mode"] == "unplayed":
                self.assertTrue(item["estimated"])
                self.assertIn("预估", item["reason"])
                self.assertIsNotNone(item["predicted_ach"])
            if item["mode"] != "b50":
                self.assertGreater(item["target_rating"], item["floor"])
        self.assertIn("b50", modes)
        self.assertTrue(any(mode in ("played_out", "unplayed") for mode in modes))

    def test_recommend_api_106_has_own_floors(self):
        status, data, raw = self.call("GET", "/api/recommend", cookie=self.sid106)
        self.assertEqual(status, 200, raw)
        self.assertEqual(data["pool"]["floors"]["b35"], 303)
        self.assertEqual(data["pool"]["floors"]["b15"], 294)
        self.assertEqual(data["player"]["rating"], 15249)
        self.assertNotIn("10667199", raw)
        self.assertNotIn("11753521", raw)

    def test_internal_token_not_in_public_status_and_bad_cookie(self):
        # A corrupt/unknown cookie must behave as not bound, never fall back
        # to another player's session.
        status, data, _ = self.call("GET", "/api/qq/status", cookie="not-a-session")
        self.assertEqual(status, 404)
        self.assertNotIn("11753521", json.dumps(data or {}, ensure_ascii=False))
        status, data, _ = self.call("GET", "/api/qq/status", cookie=self.sid117)
        self.assertNotIn("uid", data)
        self.assertNotIn("openid", data)
        self.assertNotIn("openid_hash", data)


if __name__ == "__main__":
    unittest.main()
