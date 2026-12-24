# -*- coding: utf-8 -*-
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from maimai_lens import arcade_queue, qq_bridge

ROOT = Path(__file__).resolve().parent.parent
STORE = 10014418


class QueueCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data_root = ROOT / "data"
        os.symlink((data_root / "players").resolve(), self.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), self.root / "features.jsonl")
        self.bridge = qq_bridge.QQBridge(self.root)
        self.openid = "cli-queue-openid"
        self.group = "cli-queue-group"
        self.name = "CLI排队"
        code = self.bridge.generate_code("11753521")["code"]
        self.bridge.bind(code, self.openid, nickname=self.name, group_openid=self.group)
        self.store, _ = arcade_queue.resolve_store(STORE)
        arcade_queue.set_group_default(self.root, self.bridge.group_hash(self.group), self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, env=None):
        merged = dict(os.environ)
        if env:
            merged.update(env)
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "qq_bridge.py"),
             "--data-dir", str(self.root), *args],
            capture_output=True, text=True, timeout=60, check=False, env=merged,
        )

    def join(self):
        result = self.cli("command", "--openid", self.openid, "--text", "排队",
                          "--nickname", self.name, "--group-openid", self.group)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertIn("已排队", payload["fallback_text"])
        self.assertEqual(payload["images"], [])
        return payload

    def test_notifications_list_ack_fail_export(self):
        self.join()
        result = self.cli("notifications", "--list")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["count"], 2)
        self.assertEqual({row["target_type"] for row in data["notifications"]}, {"group", "private"})
        for value in (self.openid, self.group):
            self.assertNotIn(value, result.stdout)
        group_row = next(row for row in data["notifications"] if row["target_type"] == "group")
        private_row = next(row for row in data["notifications"] if row["target_type"] == "private")
        ack = self.cli("notifications", "--ack", str(private_row["id"]))
        self.assertEqual(json.loads(ack.stdout)["sent"], True)
        fail = self.cli("notifications", "--fail", str(group_row["id"]), "--error", "network")
        self.assertEqual(json.loads(fail.stdout)["failed"], True)
        result2 = self.cli("notifications", "--list")
        data2 = json.loads(result2.stdout)
        self.assertEqual(data2["count"], 1)
        self.assertEqual(data2["notifications"][0]["attempts"], 1)
        self.assertEqual(data2["notifications"][0]["last_error"], "network")
        export = Path(self.tmp.name) / "targets.json"
        exported = self.cli("notifications", "--export-targets", str(export))
        export_payload = json.loads(exported.stdout)
        self.assertEqual(export_payload["count"], 1)
        self.assertNotIn(self.openid, exported.stdout)
        target = json.loads(export.read_text(encoding="utf-8"))
        self.assertEqual(target["notifications"][0]["openid"], self.openid)
        self.assertEqual(target["notifications"][0]["group_openid"], self.group)
        self.assertEqual(stat.S_IMODE(os.stat(export).st_mode), 0o600)

    def test_queue_admin_list_clear_and_set_default(self):
        self.join()
        listing = self.cli("queue-admin", "--list")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        data = json.loads(listing.stdout)
        self.assertEqual(len(data["entries"]), 1)
        self.assertEqual(data["entries"][0]["display_name"], self.name)
        for value in (self.openid, self.group, "11753521"):
            self.assertNotIn(value, listing.stdout)
        cleared = self.cli("queue-admin", "--clear-store", str(STORE))
        self.assertEqual(json.loads(cleared.stdout)["cleared"], 1)
        self.assertEqual(json.loads(self.cli("queue-admin", "--list").stdout)["entries"], [])
        sweep = self.cli("queue-admin", "--sweep")
        self.assertTrue(json.loads(sweep.stdout)["ok"])
        group_file = Path(self.tmp.name) / "group.json"
        group_file.write_text(json.dumps({"groupOpenid": "other-group-id", "groupSessionId": "x",
                                          "note": "test"}), encoding="utf-8")
        os.chmod(group_file, 0o600)
        changed = self.cli("queue-admin", "--set-default", "--store-id", "4720",
                           "--group-file", str(group_file))
        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertIn("AKIBAGO", changed.stdout)
        self.assertNotIn("other-group-id", changed.stdout)
        row = arcade_queue.get_group_default(self.root, self.bridge.group_hash("other-group-id"))
        self.assertEqual(row["arcade_id"], 4720)


if __name__ == "__main__":
    unittest.main()
