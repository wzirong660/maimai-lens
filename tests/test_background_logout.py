import asyncio
import contextlib
import importlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from maimai_lens import arcade_sync, concurrency, pending_logout, qr_extract


class BindWorkerLifecycleTest(unittest.TestCase):
    UID = 424242

    def setUp(self):
        try:
            self.client_mod = importlib.import_module("nonebot_plugin_rikka_extra._client")
            self.chime_mod = importlib.import_module("nonebot_plugin_rikka_extra.sdgb.chime")
        except Exception:
            self.skipTest("nonebot-plugin-rikka-extra not installed")
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.qr = "SGWCMAID" + "B" * 64
        self.response = {"errorID": 0, "userID": self.UID, "token": "token"}
        self.cleanup_started = threading.Event()
        self.allow_cleanup = threading.Event()
        self.client_qr_calls = 0
        self.order = []
        self.capture_calls = []

        self._old_patched = qr_extract._QR_API_PATCHED
        self._old_client_qr = self.client_mod.qr_api
        self._old_chime_qr = self.chime_mod.qr_api
        self._old_client_sdgb = self.client_mod.sdgb_client
        qr_extract._QR_API_PATCHED = False

        async def raw_qr_api(_qr):
            return self.response

        async def forbidden_client_qr(_qr):
            raise AssertionError("the original QR parse must not be called again")

        self.chime_mod.qr_api = raw_qr_api
        self.client_mod.qr_api = forbidden_client_qr
        self.client_mod.sdgb_client = self._fake_sdgb

        async def fake_fetch_all(_ctx):
            self.order.append("fetch")
            return {
                "user_id": self.UID,
                "fetched_at": "2026-12-23T00:00:00+00:00",
                "api": {"GetUserPortraitApi": {"userPortraitList": []}},
            }
        self._fetch_patch = mock.patch.object(qr_extract, "_fetch_all", fake_fetch_all)
        self._fetch_patch.start()

        async def fake_capture(qr):
            self.capture_calls.append(qr)
            self.order.append("capture")
            return "encrypted-test-id"
        self.capture_mock = mock.AsyncMock(side_effect=fake_capture)
        self.capture_patch = mock.patch.object(arcade_sync, "capture_credential", self.capture_mock)
        self.available_patch = mock.patch.object(arcade_sync, "available", return_value=True)
        self.capture_patch.start()
        self.available_patch.start()

    def tearDown(self):
        self.allow_cleanup.set()
        self._fetch_patch.stop()
        self.capture_patch.stop()
        self.available_patch.stop()
        self.client_mod.qr_api = self._old_client_qr
        self.chime_mod.qr_api = self._old_chime_qr
        self.client_mod.sdgb_client = self._old_client_sdgb
        qr_extract._QR_API_PATCHED = self._old_patched
        concurrency.release_binding_lock()
        self.tmp.cleanup()

    @contextlib.asynccontextmanager
    async def _fake_sdgb(self, _qr, **kwargs):
        # This call exercises the single-parse cache, just as sdgb_client does.
        cached = await self.client_mod.qr_api(_qr)
        if cached != self.response:
            raise AssertionError("cached QR response was not reused")
        self.order.append("login")
        yield SimpleNamespace(user_id=self.UID, token="token", maimai_client=None, client=None)
        self.cleanup_started.set()
        await asyncio.to_thread(self.allow_cleanup.wait, 5)

    def _start(self, on_ready):
        outcome = {}

        def target():
            try:
                asyncio.run(qr_extract.bind_worker(
                    self.qr, self.data_dir, on_ready,
                    bind_id="test-b", request_started=time.monotonic(),
                ))
            except BaseException as exc:  # pragma: no cover - diagnostic
                outcome["error"] = exc

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return thread, outcome

    def test_data_ready_before_logout_and_lock_held_until_cleanup(self):
        payloads = []
        ready = threading.Event()

        def on_ready(payload):
            payloads.append(payload)
            ready.set()

        thread, outcome = self._start(on_ready)
        self.assertTrue(ready.wait(3), "data-ready callback was not called promptly")
        self.assertEqual(len(payloads), 1)
        self.assertTrue(payloads[0].get("ok"), payloads[0])
        # The callback arrived while official cleanup is still blocked.
        self.assertFalse(self.allow_cleanup.is_set())

        player_dir = Path(self.data_dir) / "players" / str(self.UID)
        raw = json.loads((player_dir / "raw.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["user_id"], self.UID)
        marker = pending_logout.marker_path(self.UID, self.data_dir)
        self.assertTrue(marker.exists())
        self.assertEqual(json.loads(marker.read_text(encoding="utf-8"))["state"], "pending")

        # The HTTP layer could already return, but this uid is still locked.
        self.assertFalse(concurrency.try_acquire_binding_lock(self.UID))
        self.assertTrue(self.cleanup_started.wait(2), "official cleanup never began")

        self.allow_cleanup.set()
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", outcome)
        self.assertTrue(concurrency.try_acquire_binding_lock(self.UID))
        concurrency.release_binding_lock()
        self.assertFalse(marker.exists())

    def test_capture_runs_after_login_and_fetch_before_logout(self):
        payloads = []
        ready = threading.Event()

        def on_ready(payload):
            payloads.append(payload)
            ready.set()

        thread, outcome = self._start(on_ready)
        self.assertTrue(ready.wait(3), "data-ready callback was not called promptly")
        self.assertTrue(payloads[0].get("ok"), payloads[0])
        self.assertEqual(self.order, ["login", "fetch", "capture"])
        self.assertEqual(self.capture_calls, [self.qr])
        self.assertFalse(self.allow_cleanup.is_set(),
                         "capture must run before the safe-logout cleanup starts")

        player_dir = Path(self.data_dir) / "players" / str(self.UID)
        credential = arcade_sync.credential_path(self.UID, self.data_dir)
        self.assertTrue(credential.exists())
        self.assertEqual(credential.stat().st_mode & 0o777, 0o600)
        self.assertEqual(arcade_sync.load_credential(self.UID, self.data_dir),
                         "encrypted-test-id")
        raw = json.loads((player_dir / "raw.json").read_text(encoding="utf-8"))
        capture = raw["data_meta"]["auto_refresh_capture"]
        self.assertEqual(capture["state"], "ok")
        self.assertNotIn(self.qr, json.dumps(raw, ensure_ascii=False))
        self.assertNotIn(self.qr, credential.read_text(encoding="utf-8"))
        for path in player_dir.glob("*"):
            if path.is_file() and path.name != "portrait.jpg":
                self.assertNotIn(self.qr, path.read_text(encoding="utf-8", errors="ignore"))

        marker = pending_logout.marker_path(self.UID, self.data_dir)
        self.assertTrue(marker.exists())
        self.allow_cleanup.set()
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", outcome)

    def test_capture_failure_does_not_fail_bind_and_is_recorded(self):
        payloads = []
        ready = threading.Event()

        def on_ready(payload):
            payloads.append(payload)
            ready.set()

        self.capture_mock.side_effect = arcade_sync.ArcadeSyncError(
            "凭据捕获失败：AimeServerError")
        with mock.patch.object(qr_extract, "_bind_log") as log:
            thread, outcome = self._start(on_ready)
            self.assertTrue(ready.wait(3))
            self.assertTrue(payloads[0].get("ok"), payloads[0])
            self.assertIn("凭据捕获失败", payloads[0]["raw"]["data_meta"]
                          ["auto_refresh_capture"]["message"])
            self.assertFalse(arcade_sync.credential_path(self.UID, self.data_dir).exists())
            raw = json.loads((Path(self.data_dir) / "players" / str(self.UID) /
                              "raw.json").read_text(encoding="utf-8"))
            self.assertEqual(raw["data_meta"]["auto_refresh_capture"]["state"], "failed")
            self.assertNotIn(self.qr, json.dumps(payloads[0], ensure_ascii=False))
            messages = [str(call.args[0]) % call.args[1:] for call in log.call_args_list
                        if call.args]
            self.assertTrue(any("auto-refresh-capture" in m for m in messages), messages)
            self.assertTrue(all(self.qr not in m for m in messages), messages)
            self.allow_cleanup.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", outcome)

    def test_cleanup_failure_keeps_error_marker_and_releases_lock(self):
        payloads = []
        ready = threading.Event()

        def on_ready(payload):
            payloads.append(payload)
            ready.set()

        # Reuse the same single-parse environment, but fail during logout.
        self.client_mod.sdgb_client = self._failing_sdgb

        with mock.patch.object(qr_extract, "_bind_log") as log:
            thread, outcome = self._start(on_ready)
            self.assertTrue(ready.wait(3))
            self.assertTrue(payloads[0].get("ok"), payloads[0])
            thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertNotIn("error", outcome)
            messages = [str(call.args[0]) % call.args[1:] for call in log.call_args_list if call.args]
            self.assertTrue(any("background safe logout failed" in m for m in messages), messages)

        marker = pending_logout.marker_path(self.UID, self.data_dir)
        self.assertTrue(marker.exists())
        data = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(data["state"], "error")
        self.assertIn("logout not confirmed", data.get("error", ""))
        self.assertFalse(thread.is_alive())
        self.assertTrue(concurrency.try_acquire_binding_lock(self.UID))
        concurrency.release_binding_lock()

    @contextlib.asynccontextmanager
    async def _failing_sdgb(self, _qr, **kwargs):
        cached = await self.client_mod.qr_api(_qr)
        if cached != self.response:
            raise AssertionError("cached QR response was not reused")
        yield SimpleNamespace(user_id=self.UID, token="token", maimai_client=None, client=None)
        raise RuntimeError("logout not confirmed")


class RefreshBusyTest(unittest.TestCase):
    def test_refresh_wait_false_returns_busy_during_bind_or_logout(self):
        from maimai_lens import arcade_sync

        uid = "refresh-busy-uid"
        with concurrency.player_lock(uid):
            with self.assertRaises(concurrency.PlayerBusyError):
                arcade_sync.refresh_player_sync(uid, tempfile.mkdtemp(), wait=False)


class PendingMarkerStartupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_startup_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def test_data_meta_exposes_capture_and_refresh_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = {
                "user_id": "u-meta",
                "fetched_at": "2026-12-23T00:00:00+00:00",
                "api": {},
                "data_meta": {
                    "full_scan_at": "2026-12-23T00:00:00+00:00",
                    "last_updated_at": "2026-12-23T00:00:00+00:00",
                    "auto_refresh_capture": {
                        "state": "failed",
                        "message": "凭据捕获失败：AimeServerError，自动更新未启用",
                        "at": "2026-12-23T00:00:00+00:00",
                    },
                },
            }
            arcade_sync.save_credential("u-meta", "encrypted", root)
            arcade_sync.record_refresh_failure(
                "u-meta", "自动更新失效，请重新扫码启用：读取机台成绩失败（RuntimeError）", root)
            with mock.patch.object(self.api_server, "DATA_DIR", root), \
                 mock.patch.object(arcade_sync, "available", return_value=True):
                meta = self.api_server._data_meta("u-meta", raw)
            self.assertEqual(meta["auto_refresh_capture"]["state"], "failed")
            self.assertTrue(meta["auto_refresh_enabled"])
            self.assertIn("自动更新失效", meta["auto_refresh_last_error"])
            self.assertNotIn("SGWCMAID", str(meta))

    def test_startup_log_names_pending_uid(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = pending_logout.mark_pending("812345", tmp, "b77")
            self.assertTrue(marker.exists())
            with mock.patch.object(self.api_server, "DATA_DIR", Path(tmp)), \
                    mock.patch.object(self.api_server, "_log_bind") as log:
                self.api_server._log_startup_pending_logouts()
            self.assertTrue(log.called)
            line = log.call_args.args[0] % log.call_args.args[1:]
            self.assertIn("812345", line)
            self.assertIn("pending-safe-logout", line)

if __name__ == "__main__":
    unittest.main()


class BindGateOwnershipTest(unittest.TestCase):
    """The HTTP layer's concurrency slot must survive until logout cleanup ends."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_for_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def setUp(self):
        self.old_gate = self.api_server._bind_gate
        self.api_server._bind_gate = threading.BoundedSemaphore(1)
        self.release = {"b-test-1": threading.Event(), "b-test-2": threading.Event()}

        async def fake_bind_worker(qr, data_dir, on_ready, **kwargs):
            bind_id = kwargs["bind_id"]
            on_ready({
                "ok": True,
                "raw": {"user_id": bind_id},
                "uid": bind_id,
                "queue_seconds": kwargs.get("queue_seconds", 0.0),
            })
            await asyncio.to_thread(self.release[bind_id].wait, 5)

        self.worker_patch = mock.patch.object(qr_extract, "bind_worker", fake_bind_worker)
        self.worker_patch.start()

    def tearDown(self):
        for event in self.release.values():
            event.set()
        self.worker_patch.stop()
        self.api_server._bind_gate = self.old_gate

    def test_slot_is_not_released_until_background_worker_finishes(self):
        import concurrent.futures

        first = concurrent.futures.Future()
        second = concurrent.futures.Future()
        start = time.monotonic()
        self.api_server._start_bind_worker("b-test-1", "SGWCMAIDx", start, time.time(), first)
        self.assertTrue(first.result(2).get("ok"))
        # The HTTP waiter has data, but the slot is still owned by cleanup.
        self.assertFalse(self.api_server._bind_gate.acquire(blocking=False))

        self.api_server._start_bind_worker("b-test-2", "SGWCMAIDy", start, time.time(), second)
        with self.assertRaises(concurrent.futures.TimeoutError):
            second.result(0.2)
        # Releasing the first background logout allows the queued worker in.
        self.release["b-test-1"].set()
        self.assertTrue(second.result(2).get("ok"))
        self.release["b-test-2"].set()
        deadline = time.monotonic() + 2
        acquired = False
        while time.monotonic() < deadline:
            acquired = self.api_server._bind_gate.acquire(blocking=False)
            if acquired:
                self.api_server._bind_gate.release()
                break
            time.sleep(0.02)
        self.assertTrue(acquired, "slot was not released after background cleanup")


class BindHttpIntegrationTest(unittest.TestCase):
    """End-to-end HTTP path with the real bind_worker and a fake official client."""

    UID = "900001"

    @classmethod
    def setUpClass(cls):
        import importlib.util
        try:
            cls.client_mod = importlib.import_module("nonebot_plugin_rikka_extra._client")
            cls.chime_mod = importlib.import_module("nonebot_plugin_rikka_extra.sdgb.chime")
        except Exception:
            raise unittest.SkipTest("nonebot-plugin-rikka-extra not installed")
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_http_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.cleanup_started = threading.Event()
        self.release_cleanup = threading.Event()
        self.server = None
        self.thread = None

        self._old_patch = qr_extract._QR_API_PATCHED
        self._old_client_qr = self.client_mod.qr_api
        self._old_chime_qr = self.chime_mod.qr_api
        self._old_client_sdgb = self.client_mod.sdgb_client
        qr_extract._QR_API_PATCHED = False

        async def raw_qr_api(_qr):
            return {"errorID": 0, "userID": int(self.UID), "token": "token"}

        async def forbidden_client_qr(_qr):
            raise AssertionError("the original QR parse must not be called again")

        self.chime_mod.qr_api = raw_qr_api
        self.client_mod.qr_api = forbidden_client_qr
        self.client_mod.sdgb_client = self._fake_sdgb

        async def fake_fetch_all(_ctx):
            return {
                "user_id": int(self.UID),
                "fetched_at": "2026-12-23T00:00:00+00:00",
                "api": {"GetUserPortraitApi": {"userPortraitList": []}},
            }

        self.fetch_patch = mock.patch.object(qr_extract, "_fetch_all", fake_fetch_all)
        self.fetch_patch.start()

        def fake_build_profile(raw, rows):
            uid = raw.get("user_id")
            return {
                "user_id": str(uid),
                "rating": 123,
                "rating_b35": 100,
                "rating_b15": 23,
                "b35": [],
                "b15": [],
                "user": {"name": "Http Test", "rating": 123},
                "score_count": 0,
                "total_pc": 0,
            }

        self.capture_mock = mock.AsyncMock(return_value="encrypted-http-id")
        self.patches = [
            mock.patch.object(arcade_sync, "available", return_value=True),
            mock.patch.object(arcade_sync, "capture_credential", new=self.capture_mock),
            mock.patch.object(self.api_server, "DATA_DIR", self.data_dir),
            mock.patch.object(self.api_server, "PLAYERS_DIR", self.data_dir / "players"),
            mock.patch.object(self.api_server, "SESSIONS_PATH", self.data_dir / "sessions.json"),
            mock.patch.object(self.api_server, "INVITE_CODE", ""),
            mock.patch.object(self.api_server, "BIND_CONCURRENCY", 2),
            mock.patch.object(self.api_server, "_bind_gate", threading.BoundedSemaphore(2)),
            mock.patch.object(self.api_server, "_rows", lambda: []),
            mock.patch.object(self.api_server.player, "build_profile", fake_build_profile),
        ]
        for patch in self.patches:
            patch.start()
        self.server = self.api_server.LensHTTPServer(("127.0.0.1", 0), self.api_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.release_cleanup.set()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        if self.thread is not None:
            self.thread.join(3)
        for patch in reversed(self.patches):
            patch.stop()
        self.fetch_patch.stop()
        self.client_mod.qr_api = self._old_client_qr
        self.chime_mod.qr_api = self._old_chime_qr
        self.client_mod.sdgb_client = self._old_client_sdgb
        qr_extract._QR_API_PATCHED = self._old_patch
        concurrency.release_binding_lock()
        self.tmp.cleanup()

    @contextlib.asynccontextmanager
    async def _fake_sdgb(self, _qr, **kwargs):
        cached = await self.client_mod.qr_api(_qr)
        if cached.get("userID") != int(self.UID):
            raise AssertionError("cached QR response was not reused")
        yield SimpleNamespace(user_id=int(self.UID), token="token", maimai_client=None, client=None)
        self.cleanup_started.set()
        await asyncio.to_thread(self.release_cleanup.wait, 5)

    def _request(self, method, path, payload=None, cookie=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        if cookie:
            headers["Cookie"] = cookie
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            response_headers = resp.getheaders()
            status = resp.status
        finally:
            conn.close()
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        return status, response_headers, parsed

    def test_http_bind_capture_failure_still_returns_and_reports_status(self):
        self.capture_mock.side_effect = arcade_sync.ArcadeSyncError(
            "凭据捕获失败：AimeServerError")
        qr = "SGWCMAID" + "F" * 64
        status, headers, body = self._request("POST", "/api/b50", {"qr": qr, "invite": ""})
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("ok"))
        self.assertFalse(body.get("meta", {}).get("auto_refresh_enabled"))
        capture = body["meta"].get("auto_refresh_capture") or {}
        self.assertEqual(capture.get("state"), "failed")
        self.assertIn("凭据捕获失败", capture.get("message", ""))
        self.assertFalse(arcade_sync.credential_path(self.UID, self.data_dir).exists())
        self.assertNotIn(qr, json.dumps(body, ensure_ascii=False))
        self.assertFalse(any(qr in p.read_text(encoding="utf-8", errors="ignore")
                             for p in (self.data_dir / "players" / self.UID).glob("*")
                             if p.is_file()))
        self.assertTrue(self.cleanup_started.wait(3))
        self.release_cleanup.set()
        deadline = time.monotonic() + 3
        marker = pending_logout.marker_path(self.UID, self.data_dir)
        while time.monotonic() < deadline and marker.exists():
            time.sleep(0.02)
        self.assertFalse(marker.exists())

    def test_http_returns_before_logout_while_lock_slot_and_409_remain(self):
        qr1 = "SGWCMAID" + "C" * 64
        qr2 = "SGWCMAID" + "D" * 64
        started = time.monotonic()
        status, headers, body = self._request("POST", "/api/b50", {"qr": qr1, "invite": ""})
        elapsed = time.monotonic() - started
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("meta", {}).get("auto_refresh_enabled"))
        self.assertEqual(body["meta"]["auto_refresh_capture"]["state"], "ok")
        self.assertEqual(
            arcade_sync.load_credential(self.UID, self.data_dir), "encrypted-http-id")
        self.assertLess(elapsed, 3.0, "data should be returned before the logout wait")
        set_cookie = next((v for k, v in headers if k.lower() == "set-cookie"), "")
        self.assertIn("ml_sid=", set_cookie)
        self.assertTrue((self.data_dir / "players" / self.UID / "raw.json").exists())
        marker = pending_logout.marker_path(self.UID, self.data_dir)
        self.assertTrue(marker.exists())

        status_health, _, health = self._request("GET", "/api/health")
        self.assertEqual(status_health, 200, health)
        self.assertEqual(health.get("pending_logout_count"), 1)

        # The HTTP response is out, but the player lock is still held.
        self.assertFalse(concurrency.try_acquire_binding_lock(self.UID))

        # A second bind for the same uid must be 409 while logout is in flight.
        # Reusing the same QR also exercises the in-memory active-QR reservation
        # without a second Aime parse.
        status2, _, body2 = self._request("POST", "/api/b50", {"qr": qr1, "invite": ""})
        self.assertEqual(status2, 409, body2)
        self.assertIn("正在绑定或同步", (body2 or {}).get("error", ""))

        # /api/refresh for this uid must also be 409, not wait for logout.
        status3, _, body3 = self._request(
            "POST", "/api/refresh", payload={}, cookie=set_cookie.split(";", 1)[0]
        )
        self.assertEqual(status3, 409, body3)

        # Returned data is immediately readable with the browser cookie.
        status4, _, me = self._request(
            "GET", "/api/me", cookie=set_cookie.split(";", 1)[0]
        )
        self.assertEqual(status4, 200, me)
        self.assertEqual(me.get("user_id"), self.UID)

        self.assertTrue(self.cleanup_started.wait(3))
        self.release_cleanup.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and marker.exists():
            time.sleep(0.02)
        self.assertFalse(marker.exists(), "pending marker was not cleared after logout")
        self.assertTrue(concurrency.try_acquire_binding_lock(self.UID))
        concurrency.release_binding_lock()

        # After logout cleanup, the same uid is no longer reported busy.
        status5, _, body5 = self._request(
            "POST", "/api/refresh", payload={}, cookie=set_cookie.split(";", 1)[0]
        )
        self.assertEqual(status5, 400, body5)


class FifteenWayHttpSimulationTest(unittest.TestCase):
    """15 concurrent slots via real HTTP/raw/session, with a fake official login.

    This is a simulation only; the final acceptance still needs 15 fresh real
    QR codes and the official 62-second logout confirmation.
    """

    BASE_UID = 910000
    COUNT = 16

    @classmethod
    def setUpClass(cls):
        import importlib.util
        try:
            cls.client_mod = importlib.import_module("nonebot_plugin_rikka_extra._client")
            cls.chime_mod = importlib.import_module("nonebot_plugin_rikka_extra.sdgb.chime")
        except Exception:
            raise unittest.SkipTest("nonebot-plugin-rikka-extra not installed")
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_sim_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.release_cleanup = threading.Event()
        self.cleanup_started = 0
        self.cleanup_lock = threading.Lock()
        self.qr_to_uid = {}
        for i in range(self.COUNT):
            uid = self.BASE_UID + i
            self.qr_to_uid["SGWCMAID" + ("%04d" % i) + "S" * 56] = uid

        self._old_patch = qr_extract._QR_API_PATCHED
        self._old_client_qr = self.client_mod.qr_api
        self._old_chime_qr = self.chime_mod.qr_api
        self._old_client_sdgb = self.client_mod.sdgb_client
        qr_extract._QR_API_PATCHED = False

        async def raw_qr_api(qr):
            return {"errorID": 0, "userID": self.qr_to_uid[qr], "token": "token"}

        async def forbidden_client_qr(_qr):
            raise AssertionError("the original QR parse must not be called again")

        self.chime_mod.qr_api = raw_qr_api
        self.client_mod.qr_api = forbidden_client_qr
        self.client_mod.sdgb_client = self._fake_sdgb

        async def fake_fetch_all(ctx):
            return {
                "user_id": ctx.user_id,
                "fetched_at": "2026-12-23T00:00:00+00:00",
                "api": {"GetUserPortraitApi": {"userPortraitList": []}},
            }

        self.fetch_patch = mock.patch.object(qr_extract, "_fetch_all", fake_fetch_all)
        self.fetch_patch.start()

        def fake_build_profile(raw, rows):
            uid = int(raw.get("user_id"))
            return {
                "user_id": str(uid),
                "rating": 100 + uid % 100,
                "rating_b35": 60,
                "rating_b15": 20,
                "b35": [],
                "b15": [],
                "user": {"name": "sim-%s" % uid, "rating": 100 + uid % 100},
                "score_count": 0,
                "total_pc": 0,
            }

        self.capture_mock = mock.AsyncMock(return_value="encrypted-sim-id")
        self.patches = [
            mock.patch.object(arcade_sync, "available", return_value=True),
            mock.patch.object(arcade_sync, "capture_credential", new=self.capture_mock),
            mock.patch.object(self.api_server, "DATA_DIR", self.data_dir),
            mock.patch.object(self.api_server, "PLAYERS_DIR", self.data_dir / "players"),
            mock.patch.object(self.api_server, "SESSIONS_PATH", self.data_dir / "sessions.json"),
            mock.patch.object(self.api_server, "INVITE_CODE", ""),
            mock.patch.object(self.api_server, "BIND_CONCURRENCY", 15),
            mock.patch.object(self.api_server, "_bind_gate", threading.BoundedSemaphore(15)),
            mock.patch.object(self.api_server, "_rows", lambda: []),
            mock.patch.object(self.api_server.player, "build_profile", fake_build_profile),
        ]
        for patch in self.patches:
            patch.start()
        self.server = self.api_server.LensHTTPServer(("127.0.0.1", 0), self.api_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.release_cleanup.set()
        if getattr(self, "server", None) is not None:
            self.server.shutdown()
            self.server.server_close()
        if getattr(self, "thread", None) is not None:
            self.thread.join(3)
        for patch in reversed(getattr(self, "patches", [])):
            patch.stop()
        if getattr(self, "fetch_patch", None) is not None:
            self.fetch_patch.stop()
        self.client_mod.qr_api = self._old_client_qr
        self.chime_mod.qr_api = self._old_chime_qr
        self.client_mod.sdgb_client = self._old_client_sdgb
        qr_extract._QR_API_PATCHED = self._old_patch
        concurrency.release_binding_lock()
        self.tmp.cleanup()

    @contextlib.asynccontextmanager
    async def _fake_sdgb(self, qr, **kwargs):
        cached = await self.client_mod.qr_api(qr)
        uid = self.qr_to_uid[qr]
        if cached.get("userID") != uid:
            raise AssertionError("cached QR response was not reused")
        with self.cleanup_lock:
            self.cleanup_started += 1
        yield SimpleNamespace(user_id=uid, token="token", maimai_client=None, client=None)
        await asyncio.to_thread(self.release_cleanup.wait, 10)

    def _request(self, method, path, payload=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            status = resp.status
            response_headers = resp.getheaders()
        finally:
            conn.close()
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        return status, response_headers, parsed

    def _post_bind(self, qr):
        return self._request("POST", "/api/b50", {"qr": qr, "invite": ""})

    def test_fifteen_data_responses_and_sixteenth_waits_for_cleanup(self):
        import concurrent.futures

        qrs = list(self.qr_to_uid)
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.COUNT) as pool:
            first = [pool.submit(self._post_bind, qr) for qr in qrs[:15]]
            results = [future.result(5) for future in first]
            for status, _, body in results:
                self.assertEqual(status, 200, body)
                self.assertTrue(body.get("ok"))
            user_names = {body["user"]["name"] for _, _, body in results}
            self.assertEqual(len(user_names), 15)
            raw_dir = self.data_dir / "players"
            self.assertEqual(len(list(raw_dir.glob("*/raw.json"))), 15)
            sessions = json.loads((self.data_dir / "sessions.json").read_text(encoding="utf-8"))
            self.assertEqual(len(sessions), 15)
            self.assertEqual(len(pending_logout.list_pending(self.data_dir)), 15)
            self.assertEqual(self.cleanup_started, 15)
            # All 15 data responses are already out while cleanups still block.

            sixteenth = pool.submit(self._post_bind, qrs[15])
            time.sleep(0.3)
            self.assertFalse(sixteenth.done(), "16th request must wait for a released slot")
            self.assertEqual(len(list(raw_dir.glob("*/raw.json"))), 15)
            self.assertEqual(len(pending_logout.list_pending(self.data_dir)), 15)

            self.release_cleanup.set()
            status, _, body = sixteenth.result(5)
            self.assertEqual(status, 200, body)
            self.assertTrue(body.get("ok"))
            self.assertEqual(len(list(raw_dir.glob("*/raw.json"))), 16)
            sessions = json.loads((self.data_dir / "sessions.json").read_text(encoding="utf-8"))
            self.assertEqual(len(sessions), 16)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and pending_logout.list_pending(self.data_dir):
                time.sleep(0.02)
            self.assertEqual(pending_logout.list_pending(self.data_dir), [])
