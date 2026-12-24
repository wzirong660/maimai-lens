# -*- coding: utf-8 -*-
import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcade_queue, qq_bridge, qq_bridge_http
from web import api_server


class QueueApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        data_root = Path(__file__).resolve().parent.parent / "data"
        os.symlink((data_root / "players").resolve(), cls.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), cls.root / "features.jsonl")
        cls.patch_data = mock.patch.object(api_server, "DATA_DIR", cls.root)
        cls.patch_sessions = mock.patch.object(api_server, "SESSIONS_PATH", cls.root / "sessions.json")
        cls.patch_players = mock.patch.object(api_server, "PLAYERS_DIR", cls.root / "players")
        cls.patch_data.start(); cls.patch_sessions.start(); cls.patch_players.start()
        cls.sid117 = api_server._new_session("11753521")
        cls.sid106 = api_server._new_session("10667199")
        cls.server = api_server.LensHTTPServer(("127.0.0.1", 0), api_server.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.bridge = qq_bridge.QQBridge(cls.root)
        cls.internal = qq_bridge_http.start_local_bridge(cls.root, port=0)
        cls.internal_port = cls.internal.server_address[1]
        cls.token = cls.bridge.internal_token()
        cls.openid117 = "fakeq117"
        cls.openid106 = "fakeq106"
        for uid, openid, nick in (("11753521", cls.openid117, "甲"), ("10667199", cls.openid106, "乙")):
            code = cls.bridge.generate_code(uid)["code"]
            cls.bridge.bind(code, openid, nickname=nick, group_openid="fakegroup")

    @classmethod
    def tearDownClass(cls):
        cls.internal.shutdown(); cls.internal.server_close()
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(3)
        cls.patch_data.stop(); cls.patch_sessions.stop(); cls.patch_players.stop()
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

    def auth(self):
        return {"X-QQ-Bridge-Token": self.token}

    def test_public_read_and_session_gate(self):
        status, data, raw = self.call("GET", "/api/queue/store?arcade_id=10014418")
        self.assertEqual(status, 200)
        self.assertFalse(data["bound"])
        self.assertEqual(data["store"]["name"], "猫窝（大石店）")
        self.assertEqual(data["machine_count"], 5)
        self.assertEqual(data["store_queue"]["count"], 0)
        self.assertEqual(data["my"], [])
        self.assertNotIn("11753521", raw)
        status, data, _ = self.call("GET", "/api/queue/my")
        self.assertEqual(status, 404)
        status, data, _ = self.call("POST", "/api/queue/join", body={"arcade_id": 10014418})
        self.assertEqual(status, 404)
        status, data, _ = self.call("GET", "/api/queue/store")
        self.assertEqual(status, 400)
        for path in ("/api/queue/notifications",):
            status, data, raw = self.call("GET", path)
            self.assertEqual(status, 404)
        status, data, raw = self.call("POST", "/api/queue/default", body={"arcade_id": 10014418})
        self.assertEqual(status, 404)

    def test_session_join_my_status_leave_and_next(self):
        status, data, raw = self.call("POST", "/api/queue/join", cookie=self.sid117,
                                      body={"arcade_id": 10014418, "scope": "store",
                                            "preference": "1P", "uid": "10667199"})
        self.assertEqual(status, 200, raw)
        self.assertEqual(data["entry"]["display_name"], "１＋１＝３")
        self.assertEqual(data["entry"]["preference"], "1P")
        self.assertEqual(data["entry"]["status"], "called")
        self.assertNotIn("11753521", raw)
        self.assertNotIn("10667199", raw)
        status, data, raw = self.call("POST", "/api/queue/join", cookie=self.sid106,
                                      body={"arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["entry"]["status"], "waiting")
        self.assertEqual(data["entry"]["position"], 2)
        self.assertNotIn("10667199", raw)
        status, data, raw = self.call("GET", "/api/queue/my", cookie=self.sid106)
        self.assertEqual(status, 200)
        self.assertEqual(len(data["entries"]), 1)
        self.assertEqual(data["entries"][0]["position"], 2)
        self.assertNotIn("10667199", raw)
        status, data, raw = self.call("GET", "/api/queue/store?arcade_id=10014418", cookie=self.sid117)
        self.assertEqual(status, 200)
        self.assertTrue(data["bound"])
        self.assertEqual(data["my"][0]["status"], "called")
        self.assertNotIn("11753521", raw)
        status, data, raw = self.call("POST", "/api/queue/status", cookie=self.sid117,
                                      body={"arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["store_queue"]["called"]["display_name"], "１＋１＝３")
        self.assertNotIn("11753521", raw)
        status, data, _ = self.call("POST", "/api/queue/leave", cookie=self.sid117,
                                    body={"arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["entry"]["status"], "cancelled")
        status, data, _ = self.call("GET", "/api/queue/store?arcade_id=10014418", cookie=self.sid106)
        self.assertEqual(data["store_queue"]["called"]["display_name"], "ＳＣｌｕＴｅｒ†")
        status, data, _ = self.call("POST", "/api/queue/complete", cookie=self.sid106,
                                    body={"arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["entry"]["status"], "done")

    def test_join_rules_machine_and_duplicate(self):
        status, data, raw = self.call("POST", "/api/queue/join", cookie=self.sid117,
                                      body={"arcade_id": 4720, "scope": "machine",
                                            "machine_no": "2号机", "preference": "2P"})
        self.assertEqual(status, 200, raw)
        self.assertEqual(data["entry"]["queue_label"], "2号机/2P")
        self.assertEqual(data["machine_count"], 7)
        status, data, _ = self.call("POST", "/api/queue/join", cookie=self.sid117,
                                    body={"arcade_id": 4720, "scope": "store"})
        self.assertEqual(status, 409)
        self.assertEqual(data["code"], "already_queued")
        status, data, _ = self.call("POST", "/api/queue/join", cookie=self.sid106,
                                    body={"arcade_id": 4720, "scope": "machine", "machine_no": 99})
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "bad_machine")
        status, data, _ = self.call("POST", "/api/queue/join", cookie=self.sid106,
                                    body={"arcade_id": 4720, "preference": "3P"})
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "bad_preference")
        status, data, _ = self.call("GET", "/api/queue/store?arcade_id=10014418")
        self.assertEqual(status, 200)

    def test_internal_queue_notifications_and_default(self):
        headers = self.auth()
        status, data, raw = self.call("POST", "/api/queue/join", port=self.internal_port,
                                      headers=headers,
                                      body={"openid": self.openid117, "arcade_id": 10014418,
                                            "groupOpenid": "fakegroup"})
        self.assertEqual(status, 200, raw)
        self.assertEqual(data["entry"]["display_name"], "甲")
        self.assertNotIn(self.openid117, raw)
        status, data, raw = self.call("GET", "/api/queue/status?openid=%s&arcade_id=10014418" % self.openid117,
                                      port=self.internal_port, headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(data["store"]["name"], "猫窝（大石店）")
        self.assertNotIn(self.openid117, raw)
        status, data, raw = self.call("POST", "/api/queue/status", port=self.internal_port,
                                      headers=headers, body={"openid": self.openid117,
                                                             "arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["my"][0]["display_name"], "甲")
        self.assertNotIn(self.openid117, raw)
        status, data, raw = self.call("GET", "/api/queue/notifications", port=self.internal_port,
                                      headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 2)
        self.assertNotIn(self.openid117, raw)
        self.assertNotIn("fakegroup", raw)
        nid = data["notifications"][0]["id"]
        status, data, _ = self.call("POST", "/api/queue/notifications/ack", port=self.internal_port,
                                    headers=headers, body={"id": nid})
        self.assertEqual(status, 200)
        status, data, _ = self.call("GET", "/api/queue/notifications", port=self.internal_port,
                                    headers=headers)
        self.assertEqual(data["count"], 1)
        status, data, _ = self.call("POST", "/api/queue/notifications/fail", port=self.internal_port,
                                    headers=headers, body={"id": data["notifications"][0]["id"],
                                                           "error": "network"})
        self.assertEqual(status, 200)
        status, data, _ = self.call("GET", "/api/queue/notifications", port=self.internal_port,
                                    headers=headers)
        self.assertEqual(data["notifications"][0]["attempts"], 1)
        status, data, _ = self.call("GET", "/api/queue/notifications", port=self.internal_port,
                                    headers={"X-QQ-Bridge-Token": "wrong"})
        self.assertEqual(status, 401)
        status, data, _ = self.call("POST", "/api/queue/default", port=self.internal_port,
                                    headers=headers,
                                    body={"openid": self.openid117, "groupOpenid": "fakegroup",
                                          "arcade_id": 10014418})
        self.assertEqual(status, 200)
        self.assertEqual(data["store"]["id"], 10014418)
        status, data, _ = self.call("POST", "/api/queue/leave", port=self.internal_port,
                                    headers=headers, body={"openid": self.openid117})
        self.assertEqual(status, 200)
        self.assertEqual(data["entry"]["status"], "cancelled")

    def test_internal_unbound_and_public_no_queue_admin(self):
        headers = self.auth()
        status, data, _ = self.call("POST", "/api/queue/join", port=self.internal_port,
                                    headers=headers,
                                    body={"openid": "unboundqq", "arcade_id": 10014418})
        self.assertEqual(status, 404)
        self.assertEqual(data["code"], "not_bound")
        status, data, _ = self.call("GET", "/api/queue/notifications")
        self.assertEqual(status, 404)
        status, data, _ = self.call("POST", "/api/queue/default", body={"arcade_id": 10014418})
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
