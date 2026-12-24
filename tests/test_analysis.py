import unittest

from web import api_server


class AnalysisApiTest(unittest.TestCase):
    def test_115_counts_quadrants_and_residual_tags(self):
        data = api_server._api_analysis({"level_min": ["14.0"]}, "11591140")
        self.assertTrue(data["ok"])
        self.assertEqual(data["user"]["name"], "ё＿γθ．")
        self.assertEqual(data["count"], 2058)
        self.assertEqual(data["count_total"], 2058)
        self.assertEqual(data["count_filtered"], 292)
        self.assertEqual(data["quadrants"], {"真卡点": 2, "没练": 7, "强项": 145, "已掌握": 138})
        self.assertEqual(data["quadrants_total"], 292)
        self.assertEqual(data["tag_scope"], "filtered")
        self.assertEqual(data["tag_scope_count"], 292)
        self.assertEqual(data["tag_eligible"], 37)
        self.assertEqual(data["weak_total"], 0)
        self.assertEqual(data["strong_total"], 37)
        # 115's raw average is low on 变速/BPM突变, but both are above their
        # own chart references.  They must not be called weak.
        self.assertEqual(data["weak"], [])
        self.assertGreater(data["strong"][0]["res"], 0)
        self.assertEqual(data["strong"][0]["tag"], "BPM突变")
        row = data["strong"][0]
        for key in ("tag", "res", "avg", "weight", "count"):
            self.assertIn(key, row)
        self.assertEqual(row["count"], 43)
        self.assertEqual(row["avg"], 98.73)
        self.assertEqual(row["weight"], 22.7)

    def test_115_scope_all_keeps_quadrants_separate(self):
        data = api_server._api_analysis(
            {"level_min": ["14"], "tag_scope": ["all"]}, "11591140"
        )
        self.assertEqual(data["tag_scope"], "all")
        self.assertEqual(data["tag_scope_count"], 2058)
        self.assertEqual(data["count_filtered"], 292)
        self.assertEqual(data["quadrants_total"], 292)
        self.assertEqual(data["weak"], [])
        self.assertEqual(data["strong_total"], 38)
        self.assertEqual(data["tag_eligible"], 38)

    def test_117_and_106_counts_and_scope(self):
        data117 = api_server._api_analysis({"level_min": ["14"]}, "11753521")
        self.assertEqual(data117["user"]["name"], "１＋１＝３")
        self.assertEqual(data117["count_total"], 1593)
        self.assertEqual(data117["count_filtered"], 250)
        self.assertEqual(data117["quadrants"], {"真卡点": 24, "没练": 45, "强项": 87, "已掌握": 94})
        self.assertEqual(data117["quadrants_total"], 250)
        self.assertEqual(data117["weak_total"], 0)
        self.assertEqual(data117["strong_total"], 37)

        data117_all = api_server._api_analysis(
            {"level_min": ["14"], "tag_scope": ["all"]}, "11753521"
        )
        self.assertEqual(data117_all["tag_scope_count"], 1593)
        self.assertEqual(data117_all["count_filtered"], 250)
        self.assertEqual(data117_all["weak_total"], 8)
        self.assertEqual(data117_all["strong_total"], 29)

        data106 = api_server._api_analysis({"level_min": ["14"]}, "10667199")
        self.assertEqual(data106["user"]["name"], "ＳＣｌｕＴｅｒ†")
        self.assertEqual(data106["count_total"], 2250)
        self.assertEqual(data106["count_filtered"], 271)
        self.assertEqual(data106["quadrants"], {"真卡点": 30, "没练": 113, "强项": 62, "已掌握": 66})
        self.assertEqual(data106["quadrants_total"], 271)
        self.assertEqual(data106["weak_total"], 33)
        self.assertEqual(data106["strong_total"], 4)

    def test_invalid_scope_falls_back_to_filtered(self):
        data = api_server._api_analysis(
            {"level_min": ["14"], "tag_scope": ["bogus"]}, "11591140"
        )
        self.assertEqual(data["tag_scope"], "filtered")
        self.assertEqual(data["tag_scope_count"], 292)

    def test_empty_scope_is_marked_as_no_samples(self):
        data = api_server._api_analysis({"level_min": ["14"]}, "13991443")
        self.assertEqual(data["user"]["name"], "Ａｌｔｌａ４０４")
        self.assertEqual(data["count_total"], 559)
        self.assertEqual(data["count_filtered"], 0)
        self.assertEqual(data["quadrants_total"], 0)
        self.assertEqual(data["tag_scope_count"], 0)
        self.assertEqual(data["tag_eligible"], 0)
        self.assertEqual(data["weak"], [])
        self.assertEqual(data["strong"], [])

    def test_unbound_and_missing_player_are_empty(self):
        unbound = api_server._api_analysis({}, None)
        self.assertFalse(unbound["ok"])
        self.assertIn("未绑定", unbound["error"])
        missing = api_server._api_analysis({}, "99999999")
        self.assertFalse(missing["ok"])
        self.assertIn("找不到玩家数据", missing["error"])


if __name__ == "__main__":
    unittest.main()
