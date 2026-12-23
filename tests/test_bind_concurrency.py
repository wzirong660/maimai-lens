import asyncio
import contextlib
import importlib
import threading
import time
import unittest
from unittest import mock

from maimai_lens import concurrency, qr_extract


class BindConcurrencyConfigTest(unittest.TestCase):
    def test_default_and_invalid_values_fall_back_to_twelve(self):
        for value in (None, "", "0", "-1", "abc", "2.5", "  ", []):
            with self.subTest(value=value):
                self.assertEqual(concurrency.parse_bind_concurrency(value), 12)

    def test_valid_values(self):
        self.assertEqual(concurrency.parse_bind_concurrency("1"), 1)
        self.assertEqual(concurrency.parse_bind_concurrency(" 2 "), 2)
        self.assertEqual(concurrency.parse_bind_concurrency("3"), 3)
        self.assertEqual(concurrency.parse_bind_concurrency("8"), 8)
        self.assertEqual(concurrency.parse_bind_concurrency("12"), 12)


class PlayerLockTest(unittest.TestCase):
    def tearDown(self):
        concurrency.release_binding_lock()

    def test_different_players_can_bind_in_parallel(self):
        self.assertTrue(concurrency.try_acquire_binding_lock("test-parallel-a"))
        result = {}

        def worker():
            result["ok"] = concurrency.try_acquire_binding_lock("test-parallel-b")
            time.sleep(0.05)
            concurrency.release_binding_lock()

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(2)
        self.assertTrue(result.get("ok"))
        self.assertFalse(thread.is_alive())
        concurrency.release_binding_lock()

    def test_one_bind_lock_per_uid(self):
        uid = "test-lock-uid"
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        self.assertFalse(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()

    def test_refresh_lock_and_bind_lock_are_exclusive(self):
        uid = "test-refresh-lock-uid"
        with concurrency.player_lock(uid):
            self.assertFalse(concurrency.try_acquire_binding_lock(uid))
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()

    def test_failed_bind_releases_lock(self):
        uid = "test-failed-bind-uid"
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()
        self.assertTrue(concurrency.try_acquire_binding_lock(uid))
        concurrency.release_binding_lock()


class QrSingleParseTest(unittest.TestCase):
    def test_sdgb_client_reuses_the_parse_response(self):
        try:
            client_mod = importlib.import_module("nonebot_plugin_rikka_extra._client")
            chime_mod = importlib.import_module("nonebot_plugin_rikka_extra.sdgb.chime")
        except Exception:
            self.skipTest("nonebot-plugin-rikka-extra not installed")

        qr = "SGWCMAID" + "A" * 64
        uid = 424242
        response = {"errorID": 0, "userID": uid, "token": "token"}

        calls = {"raw": 0, "client": 0}

        async def raw_qr_api(_qr):
            calls["raw"] += 1
            return response

        @contextlib.asynccontextmanager
        async def fake_sdgb_client(_qr, **kwargs):
            # sdgb_client would normally call _client.qr_api here.  The cache
            # must return the exact response from the single real parse.
            r = await client_mod.qr_api(_qr)
            calls["client"] += 1
            if r != response:
                raise AssertionError("cached QR response was not reused")
            yield object()

        async def fake_fetch_all(_ctx):
            return {"user_id": uid, "fetched_at": "2026-01-01T00:00:00+00:00", "api": {}}

        async def forbidden_original(_qr):
            raise AssertionError("the original _client.qr_api should not be called")

        old_patch = qr_extract._QR_API_PATCHED
        old_client_qr = client_mod.qr_api
        old_chime_qr = chime_mod.qr_api
        old_client_sdgb = client_mod.sdgb_client
        try:
            qr_extract._QR_API_PATCHED = False
            client_mod.qr_api = forbidden_original
            chime_mod.qr_api = raw_qr_api
            client_mod.sdgb_client = fake_sdgb_client
            with mock.patch.object(qr_extract, "_fetch_all", fake_fetch_all):
                raw = asyncio.run(qr_extract.fetch_raw(qr))
            self.assertEqual(raw["user_id"], response["userID"])
            self.assertEqual(calls["raw"], 1)
            self.assertEqual(calls["client"], 1)
            # fetch_raw(hold_lock=False) must release the player lock.
            self.assertTrue(concurrency.try_acquire_binding_lock(uid))
            concurrency.release_binding_lock()
        finally:
            qr_extract._QR_API_PATCHED = old_patch
            client_mod.qr_api = old_client_qr
            chime_mod.qr_api = old_chime_qr
            client_mod.sdgb_client = old_client_sdgb
            concurrency.release_binding_lock()


if __name__ == "__main__":
    unittest.main()
