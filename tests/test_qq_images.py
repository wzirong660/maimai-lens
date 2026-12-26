# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import qq_bridge, qq_commands, qq_images, qq_portrait

ROOT = Path(__file__).resolve().parent.parent


def png_size(path):
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    index = 2
    while index + 9 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        index += 2
        if marker in (0xD8, 0xD9):
            continue
        if marker == 0xDA:
            break
        length = int.from_bytes(data[index:index + 2], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height = int.from_bytes(data[index + 3:index + 5], "big")
            width = int.from_bytes(data[index + 5:index + 7], "big")
            return width, height
        index += length
    raise ValueError("unknown image format: %s" % path)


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

    def assert_card(self, result, openid, uid, expected_link, width=1080):
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["images"]), 1)
        image = Path(result["images"][0])
        self.assertTrue(image.is_file())
        self.assertEqual(image.suffix, ".jpg")
        self.assertTrue(str(image.resolve()).startswith(str(self.outbox.resolve())))
        actual_width, height = png_size(image)
        self.assertEqual(actual_width, width)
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
            ("B50", "#/b50", 1080),
            ("最近", "#/review", 1080),
            ("查成绩 raputa", "#/chart/1975", 1080),
            ("回顾", "#/review", 1080),
            ("能力", "#/ability", 1080),
        ]
        for command, link, width in expectations:
            result = qq_commands.dispatch_rich(self.bridge, self.openid117, command)
            self.assert_card(result, self.openid117, "11753521", link, width=width)
        recent = qq_commands.dispatch_rich(self.bridge, self.openid117, "最近")
        self.assertIn("9 条", recent["caption"])

    def test_b50_recent_score_106(self):
        for command, link, width in (("B50", "#/b50", 1080), ("最近", "#/review", 1080),
                                     ("查成绩 弱虫モンブラン", "#/chart/3955", 1080)):
            result = qq_commands.dispatch_rich(self.bridge, self.openid106, command)
            self.assert_card(result, self.openid106, "10667199", link, width=width)

    def test_generic_cards_and_links(self):
        expectations = [
            ("搜歌 曲师 Kai", "#/charts?artist=Kai"),
            ("机厅 广州", "#/arcades"),
            ("帮助", "/"),
        ]
        for command, link in expectations:
            result = qq_commands.dispatch_rich(self.bridge, self.openid117, command)
            self.assert_card(result, self.openid117, "11753521", link)

    def test_removed_commands_return_text_hint_not_card(self):
        for command in ("随机", "练法 raputa", "计算 14.0 100.5", "猜歌", "地图", "服务器", "完成表"):
            result = qq_commands.dispatch_rich(self.bridge, self.openid117, command)
            self.assertEqual(result["images"], [], command)
            self.assertIn("QQ群已精简", result["caption"], command)
            self.assertEqual(result["caption"], result["fallback_text"], command)

    def test_missing_and_unplayed_score_cards(self):
        missing = qq_commands.dispatch_rich(self.bridge, self.openid117, "查成绩 魔法仕掛け")
        self.assertIn("features 未收录", missing["caption"] + missing["fallback_text"])
        self.assertEqual(len(missing["images"]), 1)
        unplayed = qq_commands.dispatch_rich(self.bridge, self.openid117, "查成绩 火炎地獄")
        self.assertIn("未游玩", unplayed["caption"] + unplayed["fallback_text"])
        self.assertEqual(len(unplayed["images"]), 1)

    def test_search_and_score_difficulty_rings(self):
        search = qq_commands.dispatch(self.bridge, self.openid117, "搜歌 曲师 Kai")
        self.assertEqual(search["card"]["type"], "search")
        card = search["card"]
        self.assertEqual(card["total"], 8)
        self.assertEqual(card["caption"], "搜歌 · 8 条谱面 · 图中 2 首歌")
        self.assertIn("共 8 条谱面", search["reply"])
        html = qq_images.build_html(card, self.bridge)
        self.assertIn("diff-circle basic", html)
        self.assertIn("diff-const", html)
        self.assertIn("song-row", html)
        self.assertIn("高亮圈", html)
        self.assertIn("所有难度都列出", html)
        selected = sum(len(song.get("selected_chart_ids") or []) for song in card["songs"])
        self.assertGreater(selected, 0)
        self.assertEqual(html.count("diff-pair selected"), selected)
        score = qq_commands.dispatch(self.bridge, self.openid117, "查成绩 raputa")
        score_html = qq_images.build_html(score["card"], self.bridge)
        self.assertIn("这首歌的全难度定数", score_html)
        self.assertIn("diff-circle master", score_html)

    def test_b50_and_ability_use_focused_cards(self):
        b50 = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        ability = qq_commands.dispatch_rich(self.bridge, self.openid117, "能力")
        self.assertNotEqual(b50["images"], ability["images"])
        self.assertEqual(len(b50["images"]), 1)
        self.assertEqual(len(ability["images"]), 1)
        self.assertEqual(b50["caption"], "B50 · １＋１＝３ · Rating 15296")
        self.assertEqual(ability["caption"], "能力 · １＋１＝３ · Rating 15296")
        self.assertIn("#/b50", b50["link"])
        self.assertIn("#/ability", ability["link"])
        self.assertTrue(b50["images"][0].endswith(".jpg"))
        self.assertTrue(ability["images"][0].endswith(".jpg"))
        width, height = png_size(b50["images"][0])
        self.assertEqual(width, 1080)
        self.assertGreaterEqual(height, 1200)
        self.assertGreater(Path(b50["images"][0]).stat().st_size, 100000)
        # B50 的每首歌也要使用和搜歌/查成绩同一套全难度圈 + 定数，
        # 不能用旧的 Master 标签。
        b50_raw = qq_commands.dispatch(self.bridge, self.openid117, "B50")
        b50_html = qq_images.build_html(b50_raw["card"], self.bridge)
        self.assertIn("diff-rings compact", b50_html)
        self.assertIn("diff-circle master", b50_html)
        self.assertGreaterEqual(b50_html.count("diff-pair"), 200)

    def test_portrait_payload_uses_current_player_data(self):
        payload = qq_portrait.build_payload("11753521", self.root)
        data = payload["data"]
        self.assertEqual(data["user"]["name"], "１＋１＝３")
        self.assertEqual(data["rating"], 15296)
        self.assertEqual(data["score_count"], 1616)
        self.assertEqual(data["total_pc"], 6929)
        self.assertEqual(len(data["b35"]), 35)
        self.assertEqual(len(data["b15"]), 15)
        self.assertIn("１＋１＝３", json.dumps(payload, ensure_ascii=False))
        self.assertNotIn("咕咕嘎嘎", json.dumps(payload, ensure_ascii=False))
        self.assertNotIn("咕咕嘎嘎", (ROOT / "maimai_lens" / "qq_portrait.py").read_text(encoding="utf-8"))
        self.assertNotIn("咕咕嘎嘎", (ROOT / "web" / "b50poster.js").read_text(encoding="utf-8"))

    def test_ability_106_compact_card(self):
        result = qq_commands.dispatch_rich(self.bridge, self.openid106, "能力")
        self.assertTrue(result["images"][0].split("/")[-1].startswith("qq-ability-"))
        self.assertIn("能力 · ＳＣｌｕＴｅｒ† · Rating 15249", result["caption"])
        width, height = png_size(result["images"][0])
        self.assertEqual(width, 1080)
        self.assertGreaterEqual(height, 300)
        payload = qq_portrait.build_payload("10667199", self.root)
        self.assertEqual(payload["data"]["score_count"], 2277)
        self.assertEqual(payload["data"]["total_pc"], 11008)

    def test_ability_compact_card_hand_display_label(self):
        card = {
            "type": "ability",
            "data": {
                "user": {"name": "测试"}, "rating": 15000,
                "count": 1, "total_scores": 1, "matched": 1,
                "excluded_total": 0, "missing_chart_stats": 0,
                "b50": {"rates": {}, "avg_ach": 99.0},
                "groups": {"交互": 0.5, "手": 0.4},
                "strong_tags": [{"tag": "手", "res": 0.6, "weight": 1.0}],
                "weak_tags": [],
            },
        }
        html = qq_images.build_html(card, self.bridge)
        self.assertIn("手序", html)
        self.assertIn("旧称手", html)
        self.assertNotIn(">手<", html)

    def test_cache_and_render_failure_fallback(self):
        first = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        second = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        self.assertEqual(first["images"], second["images"])
        with mock.patch.object(qq_images, "render_card", side_effect=RuntimeError("no browser")):
            failed = qq_commands.dispatch_rich(self.bridge, self.openid117, "B50")
        self.assertEqual(failed["images"], [])
        self.assertEqual(failed["caption"], failed["fallback_text"])
        self.assertIn("Rating：15296", failed["fallback_text"])


if __name__ == "__main__":
    unittest.main()
