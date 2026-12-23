# -*- coding: utf-8 -*-
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import qq_bridge, qq_commands, qq_images

ROOT = Path(__file__).resolve().parent.parent


def png_size(path):
    data = Path(path).read_bytes()[:24]
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


class QQImagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            qq_images._browser()
        except Exception as exc:
            raise unittest.SkipTest("headless Chromium unavailable: %s" % exc)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        data_root = ROOT / "data"
        os.symlink((data_root / "players").resolve(), cls.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), cls.root / "features.jsonl")
        cls.outbox = cls.root / "outbox"
        cls.patch_outbox = mock.patch.object(qq_images, "OUTBOX", cls.outbox)
        cls.patch_outbox.start()
        cls.bridge = qq_bridge.QQBridge(cls.root)
        cls.openid117 = "fake-img-openid-117"
        cls.openid106 = "fake-img-openid-106"
        for uid, openid in (("11753521", cls.openid117), ("10667199", cls.openid106)):
            code = cls.bridge.generate_code(uid)["code"]
            cls.bridge.bind(code, openid, nickname="图片测试")

    @classmethod
    def tearDownClass(cls):
        # The temp dir cannot be removed while OUTBOX points into it on some
        # platforms; restore before cleanup.
        cls.patch_outbox.stop()
        cls.tmp.cleanup()

    def assert_card(self, result, openid, uid, expected_link):
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["images"]), 1)
        image = Path(result["images"][0])
        self.assertTrue(image.is_file())
        self.assertTrue(str(image.resolve()).startswith(str(self.outbox.resolve())))
        width, height = png_size(image)
        self.assertEqual(width, 1080)
        self.assertGreaterEqual(height, 300)
        self.assertLessEqual(height, 4096)
        self.assertGreater(image.stat().st_size, 10000)
        self.assertTrue(result["caption"])
        self.assertNotIn(openid, image.name)
        self.assertNotIn(uid, image.name)
        for text in (result["caption"], result["fallback_text"], result.get("link", "")):
            self.assertNotIn(openid, text or "")
            self.assertNotIn(uid, text or "")
        self.assertIn(expected_link, result["link"])
        self.assertTrue(result["fallback_text"])

    def test_priority_cards_117(self):
        expectations = [
            ("B50", "#/b50"),
            ("最近", "#/review"),
            ("查成绩 raputa", "#/chart/1975"),
            ("回顾", "#/review"),
            ("能力", "#/ability"),
            ("练法 raputa", "#/path/1975"),
            ("完成表", "#/scores"),
            ("FCAP", "#/scores"),
        ]
        for command, link in expectations:
            result = qq_commands.dispatch_rich(self.bridge, self.openid117, command)
            self.assert_card(result, self.openid117, "11753521", link)
        recent = qq_commands.dispatch_rich(self.bridge, self.openid117, "最近")
        self.assertIn("9 条", recent["caption"])

    def test_b50_recent_score_106(self):
        for command, link in (("B50", "#/b50"), ("最近", "#/review"),
                              ("查成绩 弱虫モンブラン", "#/chart/3955")):
            result = qq_commands.dispatch_rich(self.bridge, self.openid106, command)
            self.assert_card(result, self.openid106, "10667199", link)

    def test_generic_cards_and_links(self):
        expectations = [
            ("搜歌 曲师 Kai", "#/charts?artist=Kai"),
            ("机厅 广州", "#/arcades"),
            ("地图", "#/arcades"),
            ("计算 14.0 100.5", "#/arcades"),
            ("帮助", "/"),
            ("猜歌", "#/charts"),
        ]
        for command, link in expectations:
            result = qq_commands.dispatch_rich(self.bridge, self.openid117, command)
            self.assert_card(result, self.openid117, "11753521", link)

    def test_missing_and_unplayed_score_cards(self):
        missing = qq_commands.dispatch_rich(self.bridge, self.openid117, "查成绩 魔法仕掛け")
        self.assertIn("features 未收录", missing["caption"] + missing["fallback_text"])
        self.assertEqual(len(missing["images"]), 1)
        unplayed = qq_commands.dispatch_rich(self.bridge, self.openid117, "查成绩 火炎地獄")
        self.assertIn("未游玩", unplayed["caption"] + unplayed["fallback_text"])
        self.assertEqual(len(unplayed["images"]), 1)

    def test_cache_and_render_failure_fallback(self):
        first = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        second = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        self.assertEqual(first["images"], second["images"])
        with mock.patch.object(qq_images, "render_card", side_effect=RuntimeError("no browser")):
            failed = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        self.assertEqual(failed["images"], [])
        self.assertEqual(failed["caption"], failed["fallback_text"])
        self.assertIn("Rating：15289", failed["fallback_text"])


if __name__ == "__main__":
    unittest.main()
