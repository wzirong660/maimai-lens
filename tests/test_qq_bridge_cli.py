# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from maimai_lens import qq_bridge

ROOT = Path(__file__).resolve().parent.parent


class QQBridgeCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data_root = ROOT / "data"
        os.symlink((data_root / "players").resolve(), self.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), self.root / "features.jsonl")
        self.bridge = qq_bridge.QQBridge(self.root)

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

    def test_handle_bind_b50_unbind(self):
        code = self.bridge.generate_code("11753521")["code"]
        openid = "fake-cli-openid-117"
        result = self.cli("handle", "--openid", openid, "--text", "绑定 " + code,
                          "--nickname", "CLI测试")
        self.assertEqual(result.returncode, 0)
        self.assertIn("绑定成功", result.stdout)
        result = self.cli("handle", "--openid", openid, "--text", "B50")
        self.assertEqual(result.returncode, 0)
        self.assertIn("舞萌 B50 摘要", result.stdout)
        self.assertIn("Rating：15289", result.stdout)
        self.assertIn("B35 10762 / B15 4527", result.stdout)
        self.assertIn("完整 B50：", result.stdout)
        for private in (openid, "11753521", code, str(self.root)):
            self.assertNotIn(private, result.stdout)
            self.assertNotIn(private, result.stderr)
        result = self.cli("status", "--openid", openid)
        self.assertIn("已绑定 QQ", result.stdout)
        self.assertIn("CLI测试", result.stdout)
        result = self.cli("unbind", "--openid", openid)
        self.assertIn("已解绑", result.stdout)
        result = self.cli("handle", "--openid", openid, "--text", "B50")
        self.assertIn("尚未绑定", result.stdout)
        self.assertIn("https://maimai-lens.tail2adf91.ts.net/#/b50", result.stdout)

    def test_plain_group_commands_and_special_symbols(self):
        result = self.cli("handle", "--openid", "fake-cli-unbound", "--text", "B50")
        self.assertEqual(result.returncode, 0)
        self.assertIn("尚未绑定", result.stdout)
        result = self.cli("handle", "--openid", "fake-cli-unbound", "--text", "!B50")
        self.assertEqual(result.returncode, 0)
        self.assertIn("不需要", result.stdout)
        result = self.cli("handle", "--openid", "fake-cli-unbound", "--text", "@机器人 B50")
        self.assertIn("尚未绑定", result.stdout)
        result = self.cli("handle", "--openid", "fake-cli-unbound", "--text", "绑定 123456")
        self.assertIn("绑定码无效、已过期或已被使用", result.stdout)

    def test_command_json_images_and_fallback_fields(self):
        code = self.bridge.generate_code("11753521")["code"]
        openid = "fake-cli-image-openid"
        self.cli("handle", "--openid", openid, "--text", "绑定 " + code, "--nickname", "图片CLI")
        with tempfile.TemporaryDirectory() as outbox:
            result = self.cli("command", "--openid", openid, "--text", "B50",
                              env={"MAIMAI_LENS_QQ_OUTBOX": outbox})
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["ok"], True)
            self.assertEqual(len(payload["images"]), 1)
            self.assertTrue(Path(payload["images"][0]).is_file())
            self.assertTrue(Path(payload["images"][0]).resolve().is_relative_to(Path(outbox).resolve()))
            self.assertIn("B50", payload["caption"])
            self.assertIn("Rating：15289", payload["fallback_text"])
            self.assertTrue(payload["link"].endswith("#/b50"))
            ability = self.cli("command", "--openid", openid, "--text", "能力",
                               env={"MAIMAI_LENS_QQ_OUTBOX": outbox})
            self.assertEqual(ability.returncode, 0, ability.stderr)
            ability_payload = json.loads(ability.stdout)
            self.assertEqual(ability_payload["images"], payload["images"])
            self.assertIn("能力", ability_payload["caption"])
            self.assertTrue(ability_payload["link"].endswith("#/ability"))
            for value in (openid, "11753521", self.bridge.internal_token()):
                self.assertNotIn(value, result.stdout)
                self.assertNotIn(value, result.stderr)
            legacy_json = self.cli("handle", "--json", "--openid", openid, "--text", "B50",
                                   env={"MAIMAI_LENS_QQ_OUTBOX": outbox})
            self.assertEqual(legacy_json.returncode, 0, legacy_json.stderr)
            legacy_payload = json.loads(legacy_json.stdout)
            self.assertEqual(legacy_payload["images"], payload["images"])
            self.assertEqual(legacy_payload["caption"], payload["caption"])

    def test_json_output_and_no_token_or_openid(self):
        code = self.bridge.generate_code("11753521")["code"]
        openid = "fake-cli-json-openid"
        self.cli("handle", "--openid", openid, "--text", "绑定 " + code, "--nickname", "JSON测试")
        result = self.cli("--json", "b50", "--openid", openid)
        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["summary"]["rating"], 15289)
        self.assertIn("舞萌 B50 摘要", payload["text"])
        self.assertNotIn(openid, result.stdout)
        self.assertNotIn("11753521", result.stdout)
        self.assertNotIn(self.bridge.internal_token(), result.stdout)


if __name__ == "__main__":
    unittest.main()
