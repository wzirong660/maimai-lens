# -*- coding: utf-8 -*-
import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcade_queue as q

STORE = 10014418   # 猫窝（大石店）, 广州, 5 台舞萌
MACHINE_STORE = 4720  # AKIBAGO（上海杨浦百联ZX造趣场店）, 7 台舞萌
NOW = 1_800_000_000.0


class ArcadeQueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "data"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, uid, name, store=STORE, **kwargs):
        return q.join(self.root, store, player_uid=uid, display_name=name, channel="qq",
                      openid=kwargs.pop("openid", "openid-" + uid),
                      group_openid=kwargs.pop("group_openid", "group-test"),
                      now=kwargs.pop("now", NOW), **kwargs)

    def test_first_join_called_and_second_waiting(self):
        first = self.add("u1", "甲")
        self.assertEqual(first["entry"]["status"], "called")
        self.assertEqual(first["entry"]["position"], 1)
        second = self.add("u2", "乙", now=NOW + 1)
        self.assertEqual(second["entry"]["status"], "waiting")
        self.assertEqual(second["entry"]["position"], 2)
        self.assertEqual(second["store"]["machine_count"], 5)
        pending = q.notifications_pending(self.root, now=NOW + 1)
        self.assertEqual(pending["count"], 2)
        self.assertEqual({row["target_type"] for row in pending["notifications"]}, {"group", "private"})
        self.assertIn("@甲", [row["text"] for row in pending["notifications"] if row["target_type"] == "group"][0])

    def test_same_store_one_active_and_other_store_allowed(self):
        self.add("u1", "甲")
        with self.assertRaises(q.QueueError) as ctx:
            self.add("u1", "甲", scope="machine", machine_no="1号机", now=NOW + 1)
        self.assertEqual(ctx.exception.code, "already_queued")
        with self.assertRaises(q.QueueError) as ctx2:
            self.add("u1", "甲", now=NOW + 2)
        self.assertEqual(ctx2.exception.code, "already_queued")
        other = self.add("u1", "甲", store=MACHINE_STORE, now=NOW + 3)
        self.assertEqual(other["entry"]["status"], "called")
        self.assertEqual(len(q.my_entries(self.root, "u1")["entries"]), 2)
        with self.assertRaises(q.QueueError) as ctx3:
            q.leave(self.root, "u1", now=NOW + 4)
        self.assertEqual(ctx3.exception.code, "multiple_queues")

    def test_machine_queue_and_preference(self):
        result = self.add("u1", "甲", scope="machine", machine_no="2号机", preference="1P")
        entry = result["entry"]
        self.assertEqual(entry["scope"], "machine")
        self.assertEqual(entry["machine_no"], 2)
        self.assertEqual(entry["preference"], "1P")
        self.assertEqual(entry["queue_label"], "2号机/1P")
        with self.assertRaises(q.QueueError) as ctx:
            self.add("u2", "乙", scope="machine", machine_no=8)
        self.assertEqual(ctx.exception.code, "bad_machine")
        with self.assertRaises(q.QueueError) as ctx2:
            self.add("u2", "乙", preference="3P")
        self.assertEqual(ctx2.exception.code, "bad_preference")
        status = q.store_status(self.root, STORE, player_uid="u1")
        self.assertEqual(status["store_queue"]["count"], 0)
        self.assertEqual(status["machine_queues"][1]["count"], 1)
        self.assertEqual(status["machine_queues"][1]["called"]["display_name"], "甲")
        self.assertEqual(status["my"][0]["queue_label"], "2号机/1P")

    def test_unknown_machine_count_only_store(self):
        store, _ = q.resolve_store(STORE)
        with mock.patch.object(q, "resolve_store", return_value=(store, None)):
            with self.assertRaises(q.QueueError) as ctx:
                self.add("u1", "甲", scope="machine", machine_no=1)
        self.assertEqual(ctx.exception.code, "no_machine_count")
        with mock.patch.object(q, "resolve_store", return_value=(store, None)):
            self.assertEqual(self.add("u1", "甲")["entry"]["scope"], "store")

    def test_complete_cancel_and_called_expiry_promote_next(self):
        self.add("u1", "甲", now=NOW)
        self.add("u2", "乙", now=NOW + 1)
        self.add("u3", "丙", now=NOW + 2)
        done = q.complete(self.root, "u1", arcade_id=STORE, now=NOW + 3)
        self.assertEqual(done["entry"]["status"], "done")
        status = q.store_status(self.root, STORE, player_uid="u2", now=NOW + 3)
        self.assertEqual(status["store_queue"]["called"]["display_name"], "乙")
        self.assertEqual(status["store_queue"]["waiting_count"], 1)
        left = q.leave(self.root, "u2", arcade_id=STORE, now=NOW + 4)
        self.assertEqual(left["entry"]["status"], "cancelled")
        status = q.store_status(self.root, STORE, now=NOW + 4)
        self.assertEqual(status["store_queue"]["called"]["display_name"], "丙")
        q.sweep(self.root, now=NOW + 4 + q.CALLED_TTL + 1)
        status = q.store_status(self.root, STORE, now=NOW + 4 + q.CALLED_TTL + 1)
        self.assertIsNone(status["store_queue"]["called"])
        self.assertEqual(status["store_queue"]["count"], 0)

    def test_called_expiry_notifies_next(self):
        self.add("u1", "甲", now=NOW)
        self.add("u2", "乙", openid="openid-u2", now=NOW + 1)
        q.sweep(self.root, now=NOW + q.CALLED_TTL + 2)
        status = q.store_status(self.root, STORE, now=NOW + q.CALLED_TTL + 2)
        self.assertEqual(status["store_queue"]["called"]["display_name"], "乙")
        pending = q.notifications_pending(self.root, now=NOW + q.CALLED_TTL + 3)
        texts = [row["text"] for row in pending["notifications"] if row["target_type"] == "group"]
        self.assertTrue(any("乙" in text for text in texts))
        self.assertFalse(any("甲" in text for text in texts))

    def test_waiting_expiry(self):
        with mock.patch.object(q, "CALLED_TTL", 8 * 3600):
            self.add("u1", "甲", now=NOW)
            self.add("u2", "乙", now=NOW + 1)
            q.sweep(self.root, now=NOW + q.WAITING_TTL + 2)
            status = q.store_status(self.root, STORE, now=NOW + q.WAITING_TTL + 2)
        self.assertEqual(status["store_queue"]["called"]["display_name"], "甲")
        self.assertEqual(status["store_queue"]["waiting_count"], 0)
        self.assertEqual(status["store_queue"]["count"], 1)

    def test_reopen_restores_active_queue(self):
        self.add("u1", "甲")
        self.add("u2", "乙", now=NOW + 1)
        # Every access opens a fresh SQLite connection; this is the same state a
        # restart would reload.
        entries = q.my_entries(self.root, "u2", now=NOW + 1)["entries"]
        self.assertEqual(entries[0]["status"], "waiting")
        self.assertEqual(entries[0]["position"], 2)

    def test_notifications_dedupe_ack_fail_export_masked(self):
        self.add("u1", "甲")
        pending = q.notifications_pending(self.root, now=NOW + 1)
        self.assertEqual(pending["count"], 2)
        raw = json.dumps(pending, ensure_ascii=False)
        self.assertNotIn("openid-u1", raw)
        private = next(row for row in pending["notifications"] if row["target_type"] == "private")
        group = next(row for row in pending["notifications"] if row["target_type"] == "group")
        self.assertEqual(q.ack_notification(self.root, private["id"], now=NOW + 2)["sent"], True)
        self.assertEqual(q.fail_notification(self.root, group["id"], "network", now=NOW + 2)["failed"], True)
        pending2 = q.notifications_pending(self.root, now=NOW + 3)
        self.assertEqual(pending2["count"], 1)
        self.assertEqual(pending2["notifications"][0]["attempts"], 1)
        self.assertEqual(pending2["notifications"][0]["last_error"], "network")
        export = Path(self.tmp.name) / "targets.json"
        result = q.export_targets(self.root, export, now=NOW + 4)
        self.assertEqual(result["count"], 1)
        payload = json.loads(export.read_text(encoding="utf-8"))
        self.assertEqual(payload["notifications"][0]["openid"], "openid-u1")
        self.assertEqual(payload["notifications"][0]["group_openid"], "group-test")
        self.assertEqual(stat.S_IMODE(os.stat(export).st_mode), 0o600)

    def test_queue_max_and_rate_limit(self):
        with mock.patch.object(q, "_max_queue", return_value=2):
            self.add("u1", "甲", openid="o1")
            self.add("u2", "乙", openid="o2", now=NOW + 1)
            with self.assertRaises(q.QueueError) as ctx:
                self.add("u3", "丙", openid="o3", now=NOW + 2)
            self.assertEqual(ctx.exception.code, "queue_full")
        with mock.patch.object(q, "_max_queue", return_value=50):
            for i in range(q.JOIN_RATE_LIMIT):
                self.add("ratelimit", "限流", openid="rl", now=NOW + 100 + i)
                q.leave(self.root, "ratelimit", arcade_id=STORE, now=NOW + 100 + i)
            with self.assertRaises(q.QueueError) as ctx2:
                self.add("ratelimit", "限流", openid="rl", now=NOW + 120)
            self.assertEqual(ctx2.exception.code, "rate_limited")
            self.assertGreater(ctx2.exception.retry_after or 0, 0)

    def test_default_store_and_admin_clear(self):
        store, _ = q.resolve_store(STORE)
        q.set_group_default(self.root, "ghash", store, now=NOW)
        row = q.get_group_default(self.root, "ghash")
        self.assertEqual(row["arcade_id"], STORE)
        self.assertIn("猫窝", row["arcade_name"])
        self.assertEqual(row["arcade_name"], "猫窝（大石店）")
        self.add("u1", "甲")
        self.add("u2", "乙", now=NOW + 1)
        self.assertEqual(q.admin_list(self.root)["entries"].__len__(), 2)
        cleared = q.admin_clear(self.root, arcade_id=STORE, now=NOW + 2)
        self.assertEqual(cleared["cleared"], 2)
        self.assertEqual(q.admin_list(self.root)["entries"], [])
        self.assertEqual(q.admin_list(self.root, active_only=False)["entries"][0]["close_reason"], "admin_clear")

    def test_no_uid_or_openid_in_public_views(self):
        self.add("uid-secret-117", "甲", openid="openid-secret-117")
        raw = json.dumps({
            "status": q.store_status(self.root, STORE),
            "my": q.my_entries(self.root, "uid-secret-117"),
            "admin": q.admin_list(self.root, active_only=False),
        }, ensure_ascii=False)
        self.assertNotIn("uid-secret-117", raw)
        self.assertNotIn("openid-secret-117", raw)
        self.assertNotIn("group-test", raw)


if __name__ == "__main__":
    unittest.main()
