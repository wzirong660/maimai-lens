# -*- coding: utf-8 -*-
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from maimai_lens import qq_bridge
from maimai_lens.qq_bridge import QQBridge, QQBridgeError


class Clock:
    def __init__(self, value=1000.0):
        self.value = float(value)

    def __call__(self):
        return self.value


def make_bridge(root, *, with_player=False, clock=None):
    root = Path(root)
    if with_player:
        os.symlink((Path(__file__).resolve().parent.parent / "data" / "players").resolve(), root / "players")
        os.symlink((Path(__file__).resolve().parent.parent / "data" / "features.jsonl").resolve(), root / "features.jsonl")
    return QQBridge(root, now=clock)


class QQBridgeCoreTest(unittest.TestCase):
    def test_code_lifecycle_conflicts_and_one_time(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = make_bridge(td)
            first = bridge.generate_code("11753521")
            self.assertRegex(first["code"], r"^[0-9]{6}$")
            self.assertEqual(first["expiresIn"], 600)
            bound = bridge.bind(first["code"], "fake-openid-117", nickname="测试QQ")
            self.assertTrue(bound["ok"])
            self.assertFalse(bound["already_bound"])
            self.assertIn("绑定成功", bound["message"])
            status = bridge.status_by_uid("11753521")
            self.assertTrue(status["bound"])
            self.assertEqual(status["nickname"], "测试QQ")
            self.assertNotIn("11753521", json.dumps(status, ensure_ascii=False))
            self.assertFalse(bridge.status_by_uid("10667199")["bound"])
            self.assertTrue(bridge.status_by_openid("fake-openid-117")["bound"])
            self.assertFalse(bridge.status_by_openid("fake-openid-other")["bound"])
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(first["code"], "fake-openid-other")
            self.assertEqual(ctx.exception.code, "invalid_code")
            # 同一网站账号可再生成一个码，把另一个机器人入口（不同
            # openid）追加到同一个账号；两个入口都能查分。
            alias_code = bridge.generate_code("11753521")
            self.assertRegex(alias_code["code"], r"^[0-9]{6}$")
            alias_bound = bridge.bind(alias_code["code"], "fake-openid-117-alias", nickname="奶萌")
            self.assertTrue(alias_bound["ok"])
            self.assertFalse(alias_bound["already_bound"])
            self.assertEqual(bridge.uid_for_openid("fake-openid-117-alias"), "11753521")
            self.assertTrue(bridge.status_by_openid("fake-openid-117-alias")["bound"])
            self.assertEqual(bridge.status_by_uid("11753521")["nickname"], "测试QQ")
            # A different player's code cannot steal an openid already bound
            # to another player.
            other = bridge.generate_code("10667199")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(other["code"], "fake-openid-117")
            self.assertEqual(ctx.exception.code, "qq_bound_other")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(other["code"], "fake-openid-117-alias")
            self.assertEqual(ctx.exception.code, "qq_bound_other")
            result = bridge.unbind_by_uid("11753521")
            self.assertTrue(result["unbound"])
            self.assertFalse(bridge.status_by_uid("11753521")["bound"])
            self.assertFalse(bridge.status_by_openid("fake-openid-117-alias")["bound"])
            self.assertFalse(bridge.status_by_openid("fake-openid-117")["bound"])
            # After unbinding, a fresh code can bind a different QQ.
            again = bridge.generate_code("11753521")
            bound2 = bridge.bind(again["code"], "fake-openid-117b", nickname="新QQ")
            self.assertTrue(bound2["ok"])
            self.assertEqual(bridge.status_by_openid("fake-openid-117b")["nickname"], "新QQ")

    def test_alias_unbind_by_openid_removes_all_entries(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = make_bridge(td)
            first = bridge.generate_code("11753521")
            bridge.bind(first["code"], "fake-primary", nickname="美咕噜")
            again = bridge.generate_code("11753521")
            alias = bridge.bind(again["code"], "fake-alias", nickname="奶萌")
            self.assertTrue(alias["ok"])
            self.assertEqual(bridge.uid_for_openid("fake-primary"), "11753521")
            self.assertEqual(bridge.uid_for_openid("fake-alias"), "11753521")
            result = bridge.unbind_by_openid("fake-alias")
            self.assertTrue(result["unbound"])
            self.assertFalse(bridge.status_by_uid("11753521")["bound"])
            self.assertFalse(bridge.status_by_openid("fake-primary")["bound"])
            self.assertFalse(bridge.status_by_openid("fake-alias")["bound"])

    def test_code_expiry_and_regeneration(self):
        with tempfile.TemporaryDirectory() as td:
            clock = Clock(1000.0)
            bridge = make_bridge(td, clock=clock)
            old = bridge.generate_code("11753521")
            clock.value = 1601.0
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(old["code"], "fake-expired-openid")
            self.assertEqual(ctx.exception.code, "invalid_code")
            with sqlite3.connect(str(bridge.db_path)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0], 0)
            clock.value = 2000.0
            a = bridge.generate_code("11753521")
            clock.value = 2001.0
            b = bridge.generate_code("11753521")
            self.assertNotEqual(a["code"], b["code"])
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(a["code"], "fake-expired-openid")
            self.assertEqual(ctx.exception.code, "invalid_code")
            self.assertTrue(bridge.bind(b["code"], "fake-expired-openid")["ok"])

    def test_generation_and_attempt_rate_limits(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = make_bridge(td)
            last = None
            for _ in range(qq_bridge.CODE_GENERATE_LIMIT):
                last = bridge.generate_code("11753521")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.generate_code("11753521")
            self.assertEqual(ctx.exception.code, "code_rate_limited")
            self.assertGreater(ctx.exception.retry_after, 0)
            # Ten failed bind attempts are recorded, then the next attempt is
            # rate-limited even if it contains the right code.
            for _ in range(qq_bridge.BIND_ATTEMPT_LIMIT):
                with self.assertRaises(QQBridgeError) as ctx:
                    bridge.bind("000000", "fake-attempt-openid")
                self.assertEqual(ctx.exception.code, "invalid_code")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(last["code"], "fake-attempt-openid")
            self.assertEqual(ctx.exception.code, "too_many_attempts")
            self.assertFalse(bridge.status_by_openid("fake-attempt-openid")["bound"])

    def test_b50_summary_real_players_and_privacy(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = make_bridge(td, with_player=True)
            self.assertIn("尚未绑定", str(self._unbound_error(bridge, "fake-unbound-openid")))
            code117 = bridge.generate_code("11753521")
            bridge.bind(code117["code"], "fake-b50-openid-117", nickname="摘要测试")
            summary = bridge.b50_for_openid("fake-b50-openid-117")
            self.assertEqual(summary["rating"], 15296)
            self.assertEqual(summary["b35_count"], 35)
            self.assertEqual(summary["b15_count"], 15)
            self.assertEqual(summary["highest_achievement"]["achievement"], 101.0)
            self.assertEqual(len(summary["b35_top"]), 3)
            text = qq_bridge.format_b50_text(summary)
            self.assertIn("Rating：15296", text)
            self.assertIn("B35 10762 / B15 4534", text)
            self.assertIn("https://maimai-lens.top/#/b50", text)
            for value in ("11753521", "fake-b50-openid-117"):
                self.assertNotIn(value, json.dumps(summary, ensure_ascii=False))
                self.assertNotIn(value, text)
            code106 = bridge.generate_code("10667199")
            bridge.bind(code106["code"], "fake-b50-openid-106", nickname="另一个")
            summary106 = bridge.b50_for_openid("fake-b50-openid-106")
            self.assertEqual(summary106["rating"], 15249)
            self.assertEqual(summary106["b35_count"], 35)
            self.assertEqual(summary106["b15_count"], 15)
            self.assertNotIn("11753521", json.dumps(summary106, ensure_ascii=False))
            self.assertTrue(bridge.unbind_by_openid("fake-b50-openid-117")["unbound"])
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.b50_for_openid("fake-b50-openid-117")
            self.assertEqual(ctx.exception.code, "not_bound")
            self.assertIn("网站 B50 页", ctx.exception.message)

    def test_storage_permissions_hashes_and_validation(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = make_bridge(td)
            info = bridge.generate_code("11753521")
            code = info["code"]
            openid = "fake-private-openid-value"
            bridge.bind(code, openid, nickname="隐私测试")
            bridge.internal_token()
            root = Path(td) / "qq_bridge"
            for path in (bridge.db_path, bridge.secret_path, bridge.token_path):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)
            raw = bridge.db_path.read_bytes()
            self.assertNotIn(code.encode(), raw)
            self.assertNotIn(openid.encode(), raw)
            with sqlite3.connect(str(bridge.db_path)) as conn:
                row = conn.execute("SELECT openid_hash, nickname FROM bindings").fetchone()
            self.assertEqual(len(row[0]), 64)
            self.assertEqual(row[1], "隐私测试")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind("12345", "fake-format-openid")
            self.assertEqual(ctx.exception.code, "invalid_code")
            with self.assertRaises(QQBridgeError) as ctx:
                bridge.bind(code, "bad openid with spaces")
            self.assertEqual(ctx.exception.code, "invalid_openid")
            self.assertFalse(bridge.status_by_openid("bad openid with spaces")["bound"])

    @staticmethod
    def _unbound_error(bridge, openid):
        try:
            bridge.b50_for_openid(openid)
        except QQBridgeError as exc:
            return exc
        raise AssertionError("expected QQBridgeError")


if __name__ == "__main__":
    unittest.main()
