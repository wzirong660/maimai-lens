# -*- coding: utf-8 -*-
"""Simple API rate limiting and invite-guess throttling tests."""
import http.client
import json
import threading
import unittest
from unittest import mock

from web import api_server


class RateLimitUnitTest(unittest.TestCase):
    def setUp(self):
        api_server.reset_rate_limits()

    def tearDown(self):
        api_server.reset_rate_limits()

    def test_sliding_window(self):
        allowed, retry = api_server._rate_limit_take(
            "203.0.113.9", "chain", 2, 60, now=100.0)
        self.assertTrue(allowed)
        self.assertTrue(api_server._rate_limit_take(
            "203.0.113.9", "chain", 2, 60, now=100.5)[0])
        allowed, retry = api_server._rate_limit_take(
            "203.0.113.9", "chain", 2, 60, now=101.0)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry, 59)
        # At the end of the window the bucket is empty again.
        self.assertTrue(api_server._rate_limit_take(
            "203.0.113.9", "chain", 2, 60, now=161.0)[0])

    def test_identity_trusts_last_forwarded_hop_only_from_loopback(self):
        self.assertEqual(
            api_server._client_ip_from("127.0.0.1", "198.51.100.4, 203.0.113.7"),
            "203.0.113.7",
        )
        self.assertEqual(
            api_server._client_ip_from("203.0.113.5", "198.51.100.4"),
            "203.0.113.5",
        )
        self.assertEqual(api_server._client_ip_from("127.0.0.1", ""), "127.0.0.1")
        self.assertEqual(api_server._client_ip_from("127.0.0.1", "not-an-ip"), "127.0.0.1")

    def test_route_buckets_and_exemption(self):
        self.assertEqual(api_server._rate_limit_route("GET", "/api/chains"), (60, 60))
        self.assertEqual(api_server._rate_limit_route("POST", "/api/auto-refresh/enable"), (20, 600))
        self.assertIsNone(api_server._rate_limit_route("GET", "/api/health"))
        self.assertEqual(api_server._rate_limit_route("GET", "/css/app.css"), None)
        self.assertEqual(api_server._rate_limit_route("GET", "/api/unknown"), (300, 60))

    def test_clear_one_bucket_keeps_other_bucket(self):
        self.assertTrue(api_server._rate_limit_take("ip", "invite-fail", 1, 60)[0])
        self.assertTrue(api_server._rate_limit_take("ip", "chain", 1, 60)[0])
        api_server.clear_rate_limit_bucket("ip", "invite-fail")
        self.assertTrue(api_server._rate_limit_take("ip", "invite-fail", 1, 60)[0])
        self.assertFalse(api_server._rate_limit_take("ip", "chain", 1, 60)[0])


class RateLimitHttpTest(unittest.TestCase):
    def setUp(self):
        api_server.reset_rate_limits()
        self.server = api_server.LensHTTPServer(("127.0.0.1", 0), api_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        api_server.reset_rate_limits()

    def _request(self, method, path, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), json.loads(raw or b"{}")
        finally:
            conn.close()

    def test_chains_are_429_after_window_limit(self):
        with mock.patch.object(api_server, "RATE_LIMITS", {
                ("GET", "/api/chains"): (2, 60)}), \
             mock.patch.object(api_server, "_api_chains", return_value={"ok": True}):
            status1, _, _ = self._request("GET", "/api/chains?chart_id=11662-5")
            status2, _, _ = self._request("GET", "/api/chains?chart_id=11662-5")
            status3, headers, body = self._request("GET", "/api/chains?chart_id=11662-5")
        self.assertEqual((status1, status2, status3), (200, 200, 429))
        self.assertEqual(body.get("code"), "rate_limited")
        self.assertIn("Retry-After", headers)
        self.assertGreaterEqual(int(headers["Retry-After"]), 1)

    def test_invite_guesses_are_throttled(self):
        qr = "SGWCMAID" + "R" * 64
        with mock.patch.object(api_server, "INVITE_CODE", "correct-invite"), \
             mock.patch.object(api_server, "INVITE_FAILURE_LIMIT", 2), \
             mock.patch.object(api_server, "INVITE_FAILURE_WINDOW", 600):
            results = [
                self._request("POST", "/api/b50", {"qr": qr, "invite": "wrong"})
                for _ in range(3)
            ]
        self.assertEqual([r[0] for r in results], [401, 401, 429])
        self.assertEqual(results[2][2].get("code"), "invite_rate_limited")
        self.assertIn("Retry-After", results[2][1])


if __name__ == "__main__":
    unittest.main()
