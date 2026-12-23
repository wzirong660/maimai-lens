# -*- coding: utf-8 -*-
"""HTTP tests for the explicit second-QR auto-refresh enable flow."""
import http.client
import importlib.util
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcade_sync, concurrency, player


def _raw(uid, achievement=990000):
    return {
        "user_id": uid,
        "fetched_at": "2026-12-23T00:00:00+00:00",
        "api": {
            "GetUserMusicApi": [
                {"musicId": 1, "level": 3, "achievement": achievement, "playCount": 4},
            ]
        },
        "data_meta": {
            "full_scan_at": "2026-12-23T00:00:00+00:00",
            "last_updated_at": "2026-12-23T00:00:00+00:00",
            "source": "full_scan",
            "pc_stale": False,
        },
    }


class AutoEnableHttpTest(unittest.TestCase):
    UID = "777"
    SID = "test-enable-sid"

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_enable_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "players" / self.UID).mkdir(parents=True)
        (self.root / "sessions.json").write_text(
            json.dumps({self.SID: {"uid": self.UID}}), encoding="utf-8")
        self.raw_path = self.root / "players" / self.UID / "raw.json"
        self.raw_path.write_text(json.dumps(_raw(int(self.UID))), encoding="utf-8")
        self.raw_before = self.raw_path.read_bytes()
        self.capture_mock = mock.AsyncMock(return_value="encrypted-id")
        self.scores_mock = mock.AsyncMock(return_value=[
            {"musicId": 1, "level": 3, "achievement": 1005000},
        ])
        self.before_credential = arcade_sync.credential_path(self.UID, self.root)
        self.patches = [
            mock.patch.object(self.api_server, "DATA_DIR", self.root),
            mock.patch.object(self.api_server, "PLAYERS_DIR", self.root / "players"),
            mock.patch.object(self.api_server, "SESSIONS_PATH", self.root / "sessions.json"),
            mock.patch.object(self.api_server, "INVITE_CODE", ""),
            mock.patch.object(self.api_server, "_rows", lambda: []),
            mock.patch.object(arcade_sync, "available", return_value=True),
            mock.patch.object(arcade_sync, "capture_credential", self.capture_mock),
            mock.patch.object(arcade_sync, "_fetch_scores", self.scores_mock),
            mock.patch.object(self.api_server, "RATE_LIMIT_ENABLED", True),
        ]
        for patch in self.patches:
            patch.start()
        self.api_server.reset_rate_limits()
        self.server = self.api_server.LensHTTPServer(("127.0.0.1", 0), self.api_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        for patch in reversed(self.patches):
            patch.stop()
        self.api_server.reset_rate_limits()
        self.tmp.cleanup()

    def _request(self, payload, cookie=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = "ml_sid=" + self.SID
        try:
            conn.request("POST", "/api/auto-refresh/enable",
                         body=json.dumps(payload).encode(), headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw or b"{}")
        finally:
            conn.close()

    def test_success_saves_credential_and_enables_without_title_login(self):
        started = time.monotonic()
        status, body = self._request({"qr": "SGWCMAID" + "E" * 64})
        elapsed = time.monotonic() - started
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("credential_saved"))
        self.assertTrue(body.get("auto_refresh_enabled"))
        self.assertTrue(body["validation"]["ok"])
        self.assertTrue(body["meta"]["auto_refresh_enabled"])
        self.assertNotIn("auto_refresh_capture", body["meta"])
        self.assertLess(elapsed, 2.0)
        self.assertTrue(self.before_credential.exists())
        self.assertEqual(self.before_credential.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.raw_path.read_bytes(), self.raw_before)
        self.assertEqual(self.capture_mock.await_count, 1)
        self.assertEqual(self.scores_mock.await_count, 1)
        self.assertEqual(self.scores_mock.await_args.args[0], "encrypted-id")
        self.assertFalse((self.root / "players" / self.UID / "pending_logout.json").exists())

    def test_mismatch_rejects_without_credential_or_data_change(self):
        self.scores_mock.return_value = [
            {"musicId": 2, "level": 3, "achievement": 950000},
        ]
        status, body = self._request({"qr": "SGWCMAID" + "F" * 64})
        self.assertEqual(status, 400, body)
        self.assertFalse(body.get("ok"))
        self.assertIn("不一致", body.get("error", ""))
        self.assertFalse(self.before_credential.exists())
        self.assertEqual(self.raw_path.read_bytes(), self.raw_before)
        self.assertEqual(self.capture_mock.await_count, 1)
        self.assertEqual(self.scores_mock.await_count, 1)

    def test_capture_failure_rejects_without_saving(self):
        self.capture_mock.side_effect = arcade_sync.ArcadeSyncError(
            "凭据捕获失败：AimeServerError")
        status, body = self._request({"qr": "SGWCMAID" + "G" * 64})
        self.assertEqual(status, 400, body)
        self.assertIn("AimeServerError", body.get("error", ""))
        self.assertFalse(self.before_credential.exists())
        self.assertEqual(self.raw_path.read_bytes(), self.raw_before)
        self.assertEqual(self.scores_mock.await_count, 0)

    def test_requires_session_and_uid_lock_is_respected(self):
        status, body = self._request({"qr": "SGWCMAID" + "H" * 64}, cookie=False)
        self.assertEqual(status, 404, body)
        self.capture_mock.assert_not_awaited()
        with concurrency.player_lock(self.UID):
            status2, body2 = self._request({"qr": "SGWCMAID" + "I" * 64})
        self.assertEqual(status2, 409, body2)
        self.assertIn("正在绑定或同步", body2.get("error", ""))
        self.capture_mock.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
