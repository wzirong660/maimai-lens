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
        for command in ("B50", "查分", "回顾", "最近", "最近游玩", "查成绩 raputa",
                        "能力", "分析", "完成表", "未完成", "定数表", "FCAP", "FC/AP", "随机", "随机推分"):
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
        calc = self.text("计算 14.0 100.5", unbound)
        self.assertIn("单曲 Rating：315", calc["reply"])
        help_result = self.text("帮助", unbound)
        for word in ("B50", "回顾", "能力", "搜歌", "练法", "机厅", "计算", "猜歌", "绑定", "查成绩"):
            self.assertIn(word, help_result["reply"])
        self.assertNotIn("token", help_result["reply"].lower())
        arcade = self.text("机厅 广州", unbound)
        self.assertIn("舞萌", arcade["reply"])
        self.assertIn("可地图", arcade["reply"])
        mapped = self.text("地图", unbound)
        self.assertIn("全国机厅", mapped["reply"])
        fortune = self.text("今日运势", unbound)
        self.assertIn("仅供娱乐", fortune["reply"])
        self.assertIn("访客", fortune["reply"])
        guess = self.text("猜歌", unbound)
        self.assertIn("猜歌", guess["reply"])
        self.assertEqual(guess.get("card", {}).get("type"), "generic")
        letters = self.text("开字母", unbound)
        self.assertIn("遮字", letters["reply"])
        chain = self.text("练法 raputa", unbound)
        self.assertIn("未绑定", chain["reply"])
        self.assertIn("能力带", chain["reply"])

    def test_b50_review_ability_real_117(self):
        b50 = self.text("B50")
        self.assertIn("玩家：", b50["reply"])
        self.assertIn("Rating：15296", b50["reply"])
        self.assertIn("B35 10762 / B15 4534", b50["reply"])
        self.assertIn("完整 B50：", b50["reply"])
        self.assertEqual(b50.get("card", {}).get("type"), "b50")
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
        self.assertEqual(ability.get("card", {}).get("type"), "ability")
        self.assertIn("覆盖：纳入 1596/1616", ability["reply"])
        self.assertIn("强项：", ability["reply"])
        self.assertIn("弱项：", ability["reply"])
        self.assertNotIn("11753521", ability["reply"])

    def test_second_player_and_score_106(self):
        b50 = self.text("B50", self.openid106)
        self.assertIn("Rating：15249", b50["reply"])
        self.assertEqual(b50.get("card", {}).get("type"), "b50")
        score = self.text("查成绩 弱虫モンブラン", self.openid106)
        self.assertIn("达成率 101.0000%", score["reply"])
        self.assertEqual(score.get("card", {}).get("type"), "score")
        recent = self.text("最近", self.openid106)
        self.assertEqual(recent.get("card", {}).get("type"), "recent")
        self.assertNotIn("11753521", recent["reply"])

    def test_completion_and_fcap(self):
        done = self.text("完成表")
        self.assertIn("完成 1555", done["reply"])
        self.assertIn("未完成 23", done["reply"])
        self.assertIn("未游玩 4067", done["reply"])
        self.assertEqual(done["card"]["kind"], "complete")
        incomplete = self.text("未完成")
        self.assertIn("未完成（有成绩但达成率 <80%）", incomplete["reply"])
        self.assertEqual(incomplete["card"]["kind"], "incomplete")
        const = self.text("定数表")
        self.assertIn("定数表", const["reply"])
        self.assertEqual(const["card"]["kind"], "constant")
        fcap = self.text("FCAP")
        self.assertIn("FC 257 / FC+ 123 / AP 50 / AP+ 11", fcap["reply"])
        self.assertIn("FS/SYNC", fcap["reply"])
        self.assertEqual(fcap["card"]["kind"], "fc")
        fcap_slash = self.text("FC/AP")
        self.assertEqual(fcap_slash["card"]["kind"], "fc")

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

    def test_chain_command_and_aliases(self):
        result = self.text("练法 raputa")
        self.assertIn("共 10 首", result["reply"])
        self.assertIn("能力带：13.2–14.0", result["reply"])
        self.assertIn("建议 1 次完成", result["reply"])
        self.assertIn("#/path/1975", result["link"])
        self.assertEqual(result["card"]["type"], "chain")
        alias = self.text("链法 11662-5")
        self.assertIn("raputa[DX]", alias["reply"])
        self.assertIn("#/path/1975", alias["link"])
        unbound = self.text("练法 raputa", "fake-cmd-chain-unbound")
        self.assertIn("未绑定", unbound["reply"])
        not_cn = self.text("练法 10560-2")
        self.assertIn("国服", not_cn["reply"])
        not_found = self.text("练法 不存在的曲名xyz")
        self.assertIn("找不到这首歌", not_found["reply"])

    def test_arcades_map_status(self):
        arcade = self.text("机厅 广州")
        self.assertIn("舞萌", arcade["reply"])
        self.assertIn("可地图", arcade["reply"])
        self.assertTrue(arcade["card"]["type"] == "generic")
        mapped = self.text("地图")
        self.assertIn("舞萌 3531 家", mapped["reply"])
        self.assertEqual(mapped["card"]["type"], "generic")
        payload = {
            "ok": True, "available": True, "data": {
                "verdict": "ok", "verdict_text": "正常", "summary": "一切正常",
                "timestamp": "2026-12-24T06:00:00+08:00",
            }, "fetched_at": "2026-12-24T06:00:00+08:00",
        }
        with mock.patch.object(arcades, "status", return_value=payload):
            status = self.text("状态")
        self.assertIn("服务器：正常", status["reply"])
        self.assertIn("数据时间：", status["reply"])
        self.assertIn("来源 isMaiDown", status["reply"])
        self.assertEqual(status["card"]["type"], "generic")
        with mock.patch.object(arcades, "status", return_value={"ok": False, "available": False}):
            failed = self.text("服务器")
        self.assertIn("暂不可用", failed["reply"])
        self.assertNotIn("card", failed)

    def test_random_push_20_samples_and_alias(self):
        modes = set()
        seen = set()
        for _ in range(20):
            result = self.text("随机")
            rec = result["card"]["recommendation"]
            modes.add(rec["mode"])
            seen.add(rec["chart_id"])
            self.assertLess(rec["current_ach"] if rec["current_ach"] is not None else 0, 100.5)
            self.assertTrue(rec["strong_hits"])
            if rec["mode"] == "unplayed":
                self.assertTrue(rec["estimated"])
                self.assertIn("预估", result["reply"])
            if rec["mode"] != "b50":
                self.assertGreater(rec["target_rating"], rec["floor"])
            self.assertIn("为什么能吃分", result["reply"])
        self.assertIn("b50", modes)
        self.assertTrue(any(mode in ("played_out", "unplayed") for mode in modes))
        self.assertGreater(len(seen), 1)
        alias = self.text("随机推分")
        self.assertEqual(alias["card"]["type"], "random")
        self.assertIn("全 CN 池", alias["reply"])

    def test_random_push_hand_group_display_label(self):
        rec = {
            "chart_id": "11662-5", "title": "raputa[DX]", "difficulty_name": "Master",
            "level_num": 14.9, "mode": "b50", "estimated": False,
            "strong_hits": [{"tag": "BPM突变", "residual": 1.153}],
            "group_hits": [{"group": "手", "residual": 0.5}, {"group": "交互", "residual": 0.4}],
            "weak_hits": [], "reason": "当前在 B50 内，下一档可涨。",
            "current_ach": 100.0, "next_ach": 100.5, "current_rating": 300,
            "target_rating": 310, "gain": 10,
        }
        with mock.patch.object(qq_commands.recommend, "recommend", return_value={
            "ok": True, "recommendation": rec, "definition": "全 CN 池口径",
        }):
            result = self.text("随机推分")
        self.assertIn("能力组：手序（+0.50）", result["reply"])
        self.assertNotIn("能力组：手（+0.50）", result["reply"])
        self.assertEqual(result["card"]["type"], "random")

    def test_random_push_empty_state_has_no_fallback(self):
        with mock.patch.object(qq_commands.recommend, "recommend", return_value={
            "ok": True, "recommendation": None, "candidate": None, "empty": True,
            "message": "当前没有同时满足强项 + 吃分的推荐（已排除 100.5%+）。",
        }):
            result = self.text("随机")
        self.assertTrue(result["ok"])
        self.assertIn("当前没有同时满足强项 + 吃分", result["reply"])
        self.assertNotIn("card", result)

    def test_random_fortune_calc_help_and_unknown(self):
        random_result = self.text("随机")
        self.assertIn("随机推分（全 CN 池", random_result["reply"])
        self.assertIn("为什么能吃分", random_result["reply"])
        self.assertEqual(random_result["card"]["type"], "random")
        rec = random_result["card"]["recommendation"]
        self.assertLess(rec["current_ach"] if rec["current_ach"] is not None else 0, 100.5)
        self.assertTrue(rec["strong_hits"])
        self.assertTrue("B50" in random_result["reply"])
        fortune = self.text("今日运势")
        self.assertIn("今日签（仅供娱乐）", fortune["reply"])
        expected = qq_commands._fortune("１＋１＝３|15296")
        self.assertIn(expected["name"], fortune["reply"])
        calc = self.text("计算 14.0 100.5")
        self.assertIn("315", calc["reply"])
        self.assertEqual(calc["card"]["title"], "单曲 Rating 计算")
        bad_calc = self.text("计算 14")
        self.assertIn("用法：计算", bad_calc["reply"])
        help_result = self.text("菜单")
        self.assertIn("FCAP/FC/AP", help_result["reply"])
        self.assertIn("查成绩", help_result["reply"])
        unknown = self.text("随便说点什么")
        self.assertIn("没听懂", unknown["reply"])
        special = self.text("!B50")
        self.assertIn("不需要", special["reply"])

    def test_fuzzy_phrases_route_to_commands(self):
        b50 = self.text("帮我看看我的 B50")
        self.assertIn("玩家：", b50["reply"])
        self.assertIn("Rating：", b50["reply"])
        review = self.text("我最近打得怎么样")
        self.assertIn("最近活动", review["reply"])
        ability = self.text("我强不强")
        self.assertIn("强项：", ability["reply"])
        help_result = self.text("你能干嘛")
        self.assertIn("可用命令", help_result["reply"])
        bind = self.text("怎么绑定")
        self.assertIn("用法：绑定", bind["reply"])
        search = self.text("帮我找歌 曲师 Kai")
        self.assertIn("共 8 条", search["reply"])
        status = self.text("服务器挂了吗")
        self.assertNotIn("没听懂", status["reply"])
        fortune = self.text("今天运势")
        self.assertIn("今日签", fortune["reply"])
        unknown = self.text("今天好热啊")
        self.assertIn("没听懂", unknown["reply"])

    def test_games_are_per_openid_and_answerable(self):
        first = self.text("猜歌", "fake-game-a")
        self.assertEqual(first["card"]["type"], "generic")
        state = self.bridge.get_state("fake-game-a", "game")
        self.assertEqual(state["mode"], "guess")
        options = state["options"]
        correct_index = options.index(state["title"])
        answer = "ABCD"[correct_index]
        response = self.text(answer, "fake-game-a")
        self.assertIn("答对了", response["reply"])
        self.assertIsNone(self.bridge.get_state("fake-game-a", "game"))
        self.assertIsNone(self.bridge.get_state("fake-game-b", "game"))
        # letters flow
        start = self.text("开字母", "fake-game-b")
        self.assertIn("遮字", start["reply"])
        state2 = self.bridge.get_state("fake-game-b", "game")
        print_guess = state2["visible"][:]
        reveal = self.text("开字", "fake-game-b")
        self.assertIn("遮字", reveal["reply"])
        state3 = self.bridge.get_state("fake-game-b", "game")
        self.assertEqual(len(state3["visible"]), len(print_guess) + 1)
        answer2 = self.text(state2["title"], "fake-game-b")
        self.assertIn("答对了", answer2["reply"])
        self.assertIsNone(self.bridge.get_state("fake-game-b", "game"))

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
