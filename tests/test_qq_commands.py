# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcades, qq_bridge, qq_commands

ROOT = Path(__file__).resolve().parent.parent


class QQCommandsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        data_root = ROOT / "data"
        os.symlink((data_root / "players").resolve(), cls.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), cls.root / "features.jsonl")
        cls.bridge = qq_bridge.QQBridge(cls.root)
        cls.openid117 = "fake-cmd-openid-117"
        cls.openid106 = "fake-cmd-openid-106"
        for uid, openid in (("11753521", cls.openid117), ("10667199", cls.openid106)):
            code = cls.bridge.generate_code(uid)["code"]
            cls.bridge.bind(code, openid, nickname="命令测试")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def text(self, command, openid=None):
        return qq_commands.dispatch(self.bridge, self.openid117 if openid is None else openid, command)

    def test_personal_commands_prompt_when_unbound(self):
        unbound = "fake-cmd-unbound"
        for command in ("B50", "查分", "回顾", "最近", "最近游玩", "查成绩 raputa", "能力", "分析"):
            result = self.text(command, unbound)
            self.assertTrue(result.get("ok"), command)
            self.assertIn("绑定", result.get("reply", ""), command)
            self.assertNotIn("15296", result.get("reply", ""), command)
            self.assertNotIn(unbound, result.get("reply", ""), command)

    def test_public_commands_work_when_unbound(self):
        unbound = "fake-cmd-public"
        search = self.text("搜歌 曲师 Kai", unbound)
        self.assertIn("共 8 条", search["reply"])
        self.assertEqual(search.get("card", {}).get("type"), "search")
        help_result = self.text("帮助", unbound)
        for word in ("B50", "回顾", "能力", "搜歌", "机厅", "绑定", "查成绩"):
            self.assertIn(word, help_result["reply"])
        self.assertNotIn("token", help_result["reply"].lower())
        self.assertIn("QQ群已精简", help_result["reply"])
        arcade = self.text("机厅 广州", unbound)
        self.assertIn("舞萌", arcade["reply"])
        self.assertIn("可地图", arcade["reply"])

    def test_b50_review_ability_real_117(self):
        b50 = self.text("B50")
        self.assertIn("玩家：", b50["reply"])
        self.assertIn("Rating：15296", b50["reply"])
        self.assertIn("B35 10762 / B15 4534", b50["reply"])
        self.assertIn("完整 B50：", b50["reply"])
        self.assertEqual(b50.get("card", {}).get("type"), "portrait")
        for value in (self.openid117, "11753521"):
            self.assertNotIn(value, b50["reply"])
        recent = self.text("最近")
        self.assertEqual(recent.get("card", {}).get("type"), "recent")
        self.assertEqual(len(recent["card"]["data"]["activities"]), 9)
        self.assertIn("最近活动", recent["reply"])
        self.assertNotIn("11753521", recent["reply"])
        review = self.text("回顾")
        self.assertEqual(review.get("card", {}).get("type"), "review")
        self.assertIn("十段", review["reply"])
        ability = self.text("能力")
        self.assertEqual(ability.get("card", {}).get("type"), "portrait")
        self.assertIn("覆盖：纳入 1596/1616", ability["reply"])
        self.assertIn("强项：", ability["reply"])
        self.assertIn("弱项：", ability["reply"])
        self.assertNotIn("11753521", ability["reply"])

    def test_second_player_and_score_106(self):
        b50 = self.text("B50", self.openid106)
        self.assertIn("Rating：15249", b50["reply"])
        self.assertEqual(b50.get("card", {}).get("type"), "portrait")
        score = self.text("查成绩 弱虫モンブラン", self.openid106)
        self.assertIn("达成率 101.0000%", score["reply"])
        self.assertEqual(score.get("card", {}).get("type"), "score")
        recent = self.text("最近", self.openid106)
        self.assertEqual(recent.get("card", {}).get("type"), "recent")
        self.assertNotIn("11753521", recent["reply"])

    def test_score_command_edges(self):
        normal = self.text("查成绩 raputa")
        self.assertIn("raputa[DX]", normal["reply"])
        self.assertIn("达成率 95.5420%", normal["reply"])
        self.assertEqual(normal["card"]["type"], "score")
        missing = self.text("查成绩 魔法仕掛け")
        self.assertIn("features 未收录", missing["reply"])
        self.assertIn("98.4495%", missing["reply"])
        self.assertEqual(missing["card"]["type"], "score")
        unplayed = self.text("查成绩 火炎地獄")
        self.assertIn("未游玩", unplayed["reply"])
        self.assertIsNone(unplayed["card"].get("score"))
        usage = self.text("查成绩")
        self.assertIn("用法：查成绩", usage["reply"])
        no_target = self.text("查成绩 不存在的曲名xyz")
        self.assertIn("找不到这首歌", no_target["reply"])
        for result in (normal, missing, unplayed):
            self.assertNotIn("11753521", result["reply"])
            self.assertNotIn(self.openid117, result["reply"])

    def test_search_parameters_and_missing(self):
        cases = [
            ("搜歌 raputa", "共 4 条", "charts?q=raputa"),
            ("搜歌 曲师 Kai", "共 8 条", "charts?artist=Kai"),
            ("搜歌 谱师 譜面-100号", "共 89 条", "charts?charter="),
            ("搜歌 BPM 180-200", "共 1693 条", "charts?bpm_min=180"),
            ("搜歌 定数 14-14.5", "共 206 条", "charts?level_min=14"),
            ("搜歌 版本 maimai DX PLUS", "共 205 条", "charts?version="),
            ("搜歌 类别 POPSアニメ", "共 471 条", "charts?category="),
            ("搜歌 魔法仕掛け", "未收录谱面", "charts?q="),
            ("搜歌 曲师 Kai BPM 180-200", "共 4 条", "charts?artist=Kai"),
        ]
        for command, expected, link_part in cases:
            result = self.text(command)
            self.assertIn(expected, result["reply"], command)
            self.assertIn(link_part, result["link"], command)
            expected_type = "generic" if expected == "未收录谱面" else "search"
            self.assertEqual(result.get("card", {}).get("type"), expected_type, command)
        self.assertIn("未收录谱面", self.text("搜歌 魔法仕掛け")["reply"])
        bad = self.text("搜歌 曲师")
        self.assertIn("需要参数", bad["reply"])

    def test_fuzzy_phrases_route_to_commands(self):
        b50 = self.text("帮我看看我的 B50")
        self.assertIn("玩家：", b50["reply"])
        self.assertIn("Rating：", b50["reply"])
        review = self.text("我最近打得怎么样")
        self.assertIn("最近活动", review["reply"])
        ability = self.text("我强不强")
        self.assertIn("强项：", ability["reply"])
        help_result = self.text("你能干嘛")
        self.assertIn("QQ群精简版", help_result["reply"])
        bind = self.text("怎么绑定")
        self.assertIn("用法：绑定", bind["reply"])
        search = self.text("帮我找歌 曲师 Kai")
        self.assertIn("共 8 条", search["reply"])
        unknown = self.text("今天好热啊")
        self.assertIn("没听懂", unknown["reply"])

    def test_removed_commands_are_trimmed_with_site_hint(self):
        # These QQ group features moved to the website. They must not execute
        # and must return the same short pointer, for exact and fuzzy forms.
        commands = ["练法 raputa", "链法 11662-5", "随机", "随机推分", "今日运势", "运势",
                    "计算 14.0 100.5", "猜歌", "开字母", "完成表", "未完成", "定数表",
                    "FCAP", "FC/AP", "地图", "状态", "服务器", "服务器挂了吗"]
        for command in commands:
            result = self.text(command)
            self.assertIn("QQ群已精简，去网站用；发 帮助 看可用命令。", result["reply"], command)
            self.assertNotIn("card", result, command)

    def test_bind_unbind_confirmation_on_fresh_store(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            os.symlink((ROOT / "data" / "players").resolve(), root / "players")
            os.symlink((ROOT / "data" / "features.jsonl").resolve(), root / "features.jsonl")
            bridge = qq_bridge.QQBridge(root)
            openid = "fake-bind-command-openid"
            initial = qq_commands.dispatch(bridge, openid, "我的绑定")
            self.assertIn("尚未绑定", initial["reply"])
            code = bridge.generate_code("11753521")["code"]
            bound = qq_commands.dispatch(bridge, openid, "绑定 " + code, nickname="命令绑定")
            self.assertIn("绑定成功", bound["reply"])
            # QQ 群里用户可能不打空格；绑定码前空格可选
            code2 = bridge.generate_code("10667199")["code"]
            bound2 = qq_commands.dispatch(bridge, "fake-nospace-openid", "绑定" + code2, nickname="无空格绑定")
            self.assertIn("绑定成功", bound2["reply"])
            mine = qq_commands.dispatch(bridge, openid, "我的绑定")
            self.assertIn("我的绑定：命令绑定", mine["reply"])
            self.assertIn("命令绑定", mine["reply"])
            ask = qq_commands.dispatch(bridge, openid, "解绑")
            self.assertIn("确认解绑", ask["reply"])
            self.assertTrue(bridge.status_by_openid(openid)["bound"])
            confirmed = qq_commands.dispatch(bridge, openid, "确认解绑")
            self.assertIn("已解绑", confirmed["reply"])
            self.assertFalse(bridge.status_by_openid(openid)["bound"])
            b50 = qq_commands.dispatch(bridge, openid, "B50")
            self.assertIn("尚未绑定", b50["reply"])


if __name__ == "__main__":
    unittest.main()
