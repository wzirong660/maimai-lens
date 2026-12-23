# -*- coding: utf-8 -*-
"""Chain model V2: stamina cost, player profile, selection, sessions and legacy."""
import unittest
from unittest import mock

from web import api_server
from maimai_lens import chain_v2, player


def _query(chart_id="11662-5", steps=10, min_level=14.0, stamina=None, model=None,
           probe=False):
    qs = {
        "chart_id": [str(chart_id)],
        "steps": [str(steps)],
        "min_level": [str(min_level)],
        "min_gap": ["0.45"],
        "max_gap": ["1.10"],
    }
    if stamina:
        qs["stamina"] = [stamina]
    if model:
        qs["model"] = [model]
    if probe:
        qs["probe"] = ["1"]
    return qs


class ChainV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.stats = api_server._chart_stats()
        cls.index = api_server._segment_index()
        cls.target, cls.scoped, _ = api_server._api_scope(
            {"chart_id": ["11662-5"], "region": ["cn"]})
        cls.profile117 = chain_v2.build_player_profile(
            "11753521", player.load_raw("11753521"), cls.rows, cls.stats, "standard")
        cls.profile106 = chain_v2.build_player_profile(
            "10667199", player.load_raw("10667199"), cls.rows, cls.stats, "standard")

    def test_short_sparse_chart_is_cheaper_than_long_dense(self):
        by_title = {r["title"]: r for r in self.rows}
        sparse = by_title["JACKY [Remix][SD]"]
        dense = by_title["Xaleid◆scopiX (2)[DX]"]
        self.assertLess(chain_v2.chart_stamina_cost(sparse), 0.75)
        self.assertGreater(chain_v2.chart_stamina_cost(dense), 1.40)

    def test_profile_uses_scores_pc_and_relative_weakness(self):
        p = self.profile117
        self.assertEqual(p["source"], "scores")
        self.assertGreater(p["matched"], 1000)
        self.assertGreater(p["pc"], 5000)
        self.assertTrue(0.85 <= p["stamina_factor"] <= 1.15)
        self.assertTrue(0 < p["confidence"] <= 1)
        self.assertTrue(p["weak_top"])
        self.assertIn("high_cost", p["components"])
        self.assertIn("endurance_group", p["components"])
        self.assertLess(self.profile106["stamina_factor"], p["stamina_factor"])

    def test_profile_defaults_conservatively_without_data(self):
        p = chain_v2.build_player_profile("", None, self.rows, self.stats, "standard")
        self.assertEqual(p["source"], "default")
        self.assertEqual(p["stamina_factor"], 0.90)
        self.assertEqual(p["confidence"], 0.0)

    def test_v2_floor14_has_hard_floor_and_smaller_low_match_configs(self):
        data = api_server._api_chains(_query(), uid="11753521")
        self.assertEqual(data["model"], "v2")
        self.assertEqual(data["chain_count"], 5)
        self.assertEqual(data["actual"]["chain_steps"], [10, 10, 10, 5, 3])
        self.assertEqual(data["actual"]["steps"], 10)
        self.assertEqual(data["actual"]["min_level"], 14.0)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertTrue(data["floor_honored"])
        self.assertIn("short_chains", data["actual"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9 for step in chain["path"]))
            for step in chain["path"]:
                self.assertIsNotNone(step["stamina_cost"])
                self.assertNotEqual(step.get("current_achievement") is not None
                                    and step["current_achievement"] >= 100.5, True)
            self.assertGreater(chain["average_hit"], 0.6)
        # top 3 configurations stay full; the two low-match configurations are
        # reduced rather than padded with low-hit/high-cost songs.
        self.assertEqual([c["steps"] for c in data["chains"][:3]], [10, 10, 10])
        self.assertTrue(all(c["steps"] < 10 for c in data["chains"][3:]))

    def test_v2_session_split_uses_stamina_factor(self):
        standard = api_server._api_chains(_query(), uid="10667199")
        heavy = api_server._api_chains(_query(stamina="heavy"), uid="10667199")
        self.assertEqual(standard["chains"][0]["session_count"], 2)
        self.assertEqual(heavy["chains"][0]["session_count"], 1)
        self.assertEqual(standard["today_stamina"], "standard")
        self.assertEqual(heavy["today_stamina"], "heavy")
        self.assertGreater(standard["chains"][0]["stamina_load"],
                           standard["chains"][0]["load_capacity"])

    def test_manual_stamina_changes_route_length(self):
        light = api_server._api_chains(_query(stamina="light"), uid="11753521")
        standard = api_server._api_chains(_query(), uid="11753521")
        self.assertEqual(light["chains"][0]["steps"], 8)
        self.assertEqual(standard["chains"][0]["steps"], 10)
        self.assertNotEqual(light["chains"][0]["path"], standard["chains"][0]["path"])
        self.assertIn("轻体力", light["reason"])
        self.assertEqual(light["stamina_profile"]["today"], "light")

    def test_near_target_floor15_keeps_scarce_peers(self):
        data = api_server._api_chains(_query(chart_id="11663-6", min_level=15.0), uid="11753521")
        self.assertEqual(data["actual"]["steps"], 3)
        self.assertEqual(data["actual"]["min_level"], 15.0)
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 15.0 - 1e-9 for step in chain["path"]))
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))

    def test_v2_probe_previews_model_and_short_chains(self):
        data = api_server._api_chains(_query(probe=True), uid="11753521")
        self.assertTrue(data["probe"])
        self.assertTrue(data["feasibility"]["feasible"])
        self.assertEqual(data["actual"]["chain_steps"], [10, 10, 10, 5, 3])
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))

    def test_v2_single_fallback_keeps_floor(self):
        with mock.patch.object(api_server, "_try_v2_multichain",
                               return_value=(None, ValueError("forced"))):
            data = api_server._api_chains(_query(), uid="11753521")
        self.assertEqual(data["model"], "v2")
        self.assertEqual(data["fallback"], "whole_path")
        self.assertEqual(data["chain_count"], 1)
        self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9
                            for step in data["chains"][0]["path"]))

    def test_legacy_model_remains_available(self):
        data = api_server._api_chains(_query(min_level=0.0, model="legacy"))
        self.assertEqual(data["model"], "legacy")
        self.assertEqual(data["actual"]["chain_steps"], [10] * 5)
        self.assertEqual(data["actual"]["min_level"], 7.8)
        self.assertNotIn("average_hit", data["chains"][0])


if __name__ == "__main__":
    unittest.main()
