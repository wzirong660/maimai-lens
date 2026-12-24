# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
from pathlib import Path

from maimai_lens import arcade_queue, qq_bridge, qq_commands

STORE = 10014418  # 猫窝（大石店）
MACHINE_STORE = 4720  # AKIBAGO（上海杨浦百联ZX造趣场店）


class QQQueueCommandsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data_root = Path(__file__).resolve().parent.parent / "data"
        os.symlink((data_root / "players").resolve(), self.root / "players")
        os.symlink((data_root / "features.jsonl").resolve(), self.root / "features.jsonl")
        self.bridge = qq_bridge.QQBridge(self.root)
        self.openid117 = "fakequeue117"
        self.openid106 = "fakequeue106"
        self.group = "fakequeuegroup"
        for uid, openid, name in (("11753521", self.openid117, "甲"),
                                  ("10667199", self.openid106, "乙")):
            code = self.bridge.generate_code(uid)["code"]
            self.bridge.bind(code, openid, nickname=name, group_openid=self.group)
        store, _ = arcade_queue.resolve_store(STORE)
        arcade_queue.set_group_default(self.root, self.bridge.group_hash(self.group), store)

    def tearDown(self):
        self.tmp.cleanup()

    def cmd(self, text, openid=None, group=None, name="甲"):
        return qq_commands.dispatch(
            self.bridge, self.openid117 if openid is None else openid, text,
            nickname=name, group_openid=self.group if group is None else group)

    def test_unbound_and_help(self):
        unbound = self.cmd("排队", openid="unboundqueue")
        self.assertIn("还没绑定 QQ", unbound["reply"])
        help_result = self.cmd("帮助")
        self.assertIn("排卡", help_result["reply"])
        self.assertIn("我的排队", help_result["reply"])
        self.assertIn("排队情况", help_result["reply"])

    def test_default_store_join_status_complete_cancel(self):
        first = self.cmd("排队", name="甲")
        self.assertIn("已排队", first["reply"])
        self.assertIn("已到队首", first["reply"])
        self.assertIn("使用默认店", first["reply"])
        self.assertIn("猫窝（大石店）", first["reply"])
        second = self.cmd("排队", openid=self.openid106, name="乙")
        self.assertIn("第 2 位", second["reply"])
        my = self.cmd("我的排队", openid=self.openid106, name="乙")
        self.assertIn("等待中", my["reply"])
        self.assertIn("第 2 位", my["reply"])
        status = self.cmd("排队情况", openid=self.openid106, name="乙")
        self.assertIn("全店队列：2 人", status["reply"])
        self.assertIn("甲", status["reply"])
        self.assertIn("乙", status["reply"])
        self.assertNotIn(self.openid117, status["reply"])
        self.assertNotIn(self.openid106, status["reply"])
        self.assertNotIn("11753521", status["reply"])
        self.assertNotIn("10667199", status["reply"])
        complete = self.cmd("完成", name="甲")
        self.assertIn("已完成", complete["reply"])
        my2 = self.cmd("我的排队", openid=self.openid106, name="乙")
        self.assertIn("已叫号", my2["reply"])
        cancelled = self.cmd("取消", openid=self.openid106, name="乙")
        self.assertIn("已取消排队", cancelled["reply"])
        status2 = self.cmd("排队情况")
        self.assertIn("当前无人排队", status2["reply"])
        notif = arcade_queue.notifications_pending(self.root)
        # Calls were completed/cancelled, so their notifications were closed.
        self.assertEqual(notif["count"], 0)

    def test_machine_queue_preference_and_default_machine(self):
        result = self.cmd("排队 猫窝（大石店） 2号机 1P")
        self.assertIn("2号机/1P", result["reply"])
        status = self.cmd("排队情况")
        self.assertIn("2号机", status["reply"])
        self.assertIn("叫号中", status["reply"])
        self.assertIn("甲", status["reply"])
        # cancel the machine queue, then use the default store + machine syntax
        self.cmd("取消")
        result2 = self.cmd("排队 3号机 2P")
        self.assertIn("3号机/2P", result2["reply"])
        self.assertIn("使用默认店", result2["reply"])
        self.cmd("取消")

    def test_default_store_show_change_and_group_required(self):
        shown = self.cmd("默认店")
        self.assertIn("本群默认店：猫窝（大石店）", shown["reply"])
        changed = self.cmd("默认店 AKIBAGO（上海杨浦百联ZX造趣场店）")
        self.assertIn("默认店已设置", changed["reply"])
        self.assertIn("AKIBAGO", changed["reply"])
        joined = self.cmd("排队")
        self.assertIn("AKIBAGO", joined["reply"])
        self.cmd("取消")
        private = self.cmd("默认店", group="")
        self.assertIn("默认店只能在 QQ 群里设置", private["reply"])
        # public read cannot require a group default when none exists
        no_default = self.cmd("排队", group="group-without-default", name="甲")
        self.assertIn("没有默认店", no_default["reply"])

    def test_duplicate_cross_store_and_error_messages(self):
        first = self.cmd("排队")
        self.assertIn("已排队", first["reply"])
        duplicate = self.cmd("排队")
        self.assertIn("已经在这家店排队", duplicate["reply"])
        # A second store is allowed for the same player.
        other = self.cmd("排队 AKIBAGO（上海杨浦百联ZX造趣场店）")
        self.assertIn("已排队", other["reply"])
        multiple = self.cmd("取消")
        self.assertIn("你有多个有效排队", multiple["reply"])
        cancel_one = self.cmd("取消 AKIBAGO（上海杨浦百联ZX造趣场店）")
        self.assertIn("已取消排队", cancel_one["reply"])
        bad_machine = self.cmd("排队 猫窝（大石店） 99号机")
        self.assertIn("机台号只能是", bad_machine["reply"])
        unknown = self.cmd("排队 不存在的机厅xyz")
        self.assertIn("没找到机厅", unknown["reply"])
        waiting_complete = self.cmd("完成", openid=self.openid106, name="乙")
        self.assertIn("没有已叫号", waiting_complete["reply"])
        no_queue = self.cmd("取消", openid=self.openid106, name="乙")
        self.assertIn("没有有效排队", no_queue["reply"])

    def test_2p_machine_alias_and_explicit_store_preference(self):
        result = self.cmd("排队 猫窝（大石店） 2P")
        self.assertIn("2号机/2P", result["reply"])
        self.cmd("取消")
        result2 = self.cmd("排队 全店 1P")
        self.assertIn("全店队列/1P", result2["reply"])
        self.cmd("取消")
        result3 = self.cmd("排队 2P 1P")
        self.assertIn("2号机/1P", result3["reply"])
        self.cmd("取消")

    def test_notifications_have_group_and_private_targets(self):
        self.cmd("排队")
        pending = arcade_queue.notifications_pending(self.root)
        self.assertEqual(pending["count"], 2)
        self.assertEqual({row["target_type"] for row in pending["notifications"]}, {"group", "private"})
        group_text = next(row["text"] for row in pending["notifications"] if row["target_type"] == "group")
        private_text = next(row["text"] for row in pending["notifications"] if row["target_type"] == "private")
        self.assertIn("@甲", group_text)
        self.assertNotIn("@甲", private_text)
        raw = json.dumps(pending, ensure_ascii=False)
        self.assertNotIn(self.openid117, raw)
        self.assertNotIn(self.group, raw)
        # Starting a new call for the same entry does not duplicate rows.
        self.cmd("排队情况")
        self.assertEqual(arcade_queue.notifications_pending(self.root)["count"], 2)


if __name__ == "__main__":
    unittest.main()
