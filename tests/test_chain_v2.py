# -*- coding: utf-8 -*-
"""Chain model V2: stamina, ability band, soft suggestion, lock, sessions and legacy."""
import unittest
from unittest import mock

from web import api_server
from maimai_lens import chain_v2, player


def _query(chart_id="11662-5", steps=10, min_level=0.0, lock=False, stamina=None,
           model=None, probe=False):
    qs = {
        "chart_id": [str(chart_id)],
        "steps": [str(steps)],
        "min_level": [str(min_level)],
        "min_gap": ["0.45"],
        "max_gap": ["1.10"],
    }
    if lock:
        qs["lock_min_level"] = ["1"]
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
        cls.target11, cls.scoped11, _ = api_server._api_scope(
            {"chart_id": ["311-5"], "region": ["cn"]})
        cls.profile117 = chain_v2.build_player_profile(
            "11753521", player.load_raw("11753521"), cls.rows, cls.stats, "standard")
        cls.profile106 = chain_v2.build_player_profile(
            "10667199", player.load_raw("10667199"), cls.rows, cls.stats, "standard")
        cls.profile139 = chain_v2.build_player_profile(
            "13991443", player.load_raw("13991443"), cls.rows, cls.stats, "standard")

    def test_short_sparse_chart_is_cheaper_than_long_dense(self):
        by_title = {r["title"]: r for r in self.rows}
        sparse = by_title["JACKY [Remix][SD]"]
        dense = by_title["Xaleid◆scopiX (2)[DX]"]
        self.assertLess(chain_v2.chart_stamina_cost(sparse), 0.75)
        self.assertGreater(chain_v2.chart_stamina_cost(dense), 1.40)

    def test_profile_uses_scores_pc_and_ability_anchors(self):
        p = self.profile117
        self.assertEqual(p["source"], "scores")
        self.assertGreater(p["matched"], 1000)
        self.assertGreater(p["pc"], 5000)
        self.assertTrue(0.85 <= p["stamina_factor"] <= 1.15)
        self.assertTrue(0 < p["confidence"] <= 1)
        self.assertTrue(p["weak_top"])
        self.assertIn("high_cost", p["components"])
        self.assertIn("endurance_group", p["components"])
        self.assertEqual(p["b50_min"], 13.2)
        self.assertEqual(p["stable_level"], 13.7)
        self.assertEqual(self.profile106["b50_min"], 13.1)
        self.assertEqual(self.profile106["stable_level"], 13.8)
        self.assertLess(self.profile106["stamina_factor"], p["stamina_factor"])

    def test_profile_defaults_conservatively_without_data(self):
        p = chain_v2.build_player_profile("", None, self.rows, self.stats, "standard")
        self.assertEqual(p["source"], "default")
        self.assertEqual(p["stamina_factor"], 0.90)
        self.assertEqual(p["confidence"], 0.0)

    def test_ability_band_uses_b50_lower_and_stable_level(self):
        band = chain_v2.ability_band(self.profile117, 14.9)
        self.assertEqual(band["comfort_low"], 13.2)
        self.assertEqual(band["comfort_high"], 14.0)
        self.assertEqual(band["target_level"], 14.9)
        self.assertEqual(band["stable_level"], 13.7)
        self.assertEqual(band["b50_min"], 13.2)
        self.assertEqual(band["pc"], 6929)
        self.assertEqual(band["source"], "player")
        self.assertEqual(chain_v2.ability_band(self.profile106, 14.9)["comfort_low"], 13.1)
        synthetic = {"stable_level": 9.0, "b50_min": 9.0}
        band11 = chain_v2.ability_band(synthetic, 11.0)
        self.assertEqual(band11["comfort_low"], 9.0)
        self.assertEqual(band11["comfort_high"], 10.0)

    def test_target11_ability9_uses_both_bands_and_target_last(self):
        p = dict(self.profile139)
        p.update({"stable_level": 9.0, "stable_level_any": 9.0,
                   "b50_min": 9.0, "b50_max": 9.0})
        out = chain_v2.build_multichain_v2(
            self.scoped11, self.target11, self.index, p, steps=10,
            min_level=0.0, today="standard", stats=self.stats,
            min_level_explicit=False, lock_min_level=False,
        )
        chain = out["chains"][0]
        self.assertEqual(chain["steps"], 10)
        self.assertEqual(chain["path"][-1]["level_num"], 11.0)
        self.assertGreaterEqual(chain["comfort_count"], 1)
        self.assertGreaterEqual(chain["challenge_count"], 1)
        self.assertEqual(chain["comfort_count"] + chain["challenge_count"], 10)
        comfort = [step["level_num"] for step in chain["path"][:-1]
                   if 9.0 - 1e-9 <= step["level_num"] <= 10.0 + 1e-9]
        challenge = [step["level_num"] for step in chain["path"][:-1]
                     if step["level_num"] > 10.0 + 1e-9]
        self.assertEqual(len(comfort), chain["comfort_count"])
        self.assertEqual(len(challenge), chain["challenge_count"] - 1)

    def test_default_target149_uses_adaptive_comfort_and_challenge(self):
        data = api_server._api_chains(_query(), uid="11753521")
        self.assertEqual(data["model"], "v2")
        self.assertEqual(data["min_level_mode"], "ability")
        self.assertEqual(data["floor_source"], "player_b50")
        self.assertEqual(data["actual"]["chain_steps"], [10] * 5)
        self.assertEqual(data["actual"]["min_level"], 13.2)
        top = data["chains"][0]
        self.assertGreaterEqual(top["comfort_count"], 1)
        self.assertGreaterEqual(top["challenge_count"], 1)
        self.assertEqual(top["comfort_count"] + top["challenge_count"], top["steps"])
        self.assertNotIn("9.1", str([s["level_num"] for s in top["path"]]))
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 13.2 - 1e-9 for step in chain["path"]))
            self.assertGreater(chain["average_hit"], 0.6)
            for step in chain["path"]:
                self.assertIsNotNone(step["stamina_cost"])
                self.assertFalse(step.get("current_achievement") is not None
                                 and step["current_achievement"] >= 100.5)
        self.assertTrue(data["floor_honored"])
        self.assertTrue(data["suggestion_honored"])

    def test_suggestion14_prefers_high_then_falls_back_to_ability_band(self):
        data = api_server._api_chains(_query(min_level=14.0), uid="11753521")
        self.assertEqual(data["min_level_mode"], "suggested")
        self.assertEqual(data["floor_source"], "suggested")
        self.assertEqual(data["requested"]["min_level"], 14.0)
        self.assertEqual(data["actual"]["min_level"], 13.2)
        self.assertTrue(any(item["field"] == "min_level" for item in data["relaxed"]))
        relax = next(item for item in data["relaxed"] if item["field"] == "min_level")
        self.assertEqual(relax["from"], 14.0)
        self.assertEqual(relax["to"], 13.2)
        self.assertFalse(data["suggestion_honored"])
        self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9
                            for chain in data["chains"][:3] for step in chain["path"]))
        self.assertTrue(all(step["level_num"] >= 13.2 - 1e-9
                            for chain in data["chains"] for step in chain["path"]))
        self.assertGreaterEqual(data["actual"]["min_level"], 13.2)
        self.assertNotIn("7.8", str(data["actual"]))
        self.assertIn("能力带", data["reason"])
        recommended = sorted(data["chains"], key=lambda c: (
            -float(c["average_similarity"]), len(c["path"])))[0]
        self.assertIn("推荐链 %d 首舒适带 + %d 首挑战带" % (
            recommended["comfort_count"], recommended["challenge_count"]), data["reason"])

    def test_locked14_is_hard_and_keeps_short_low_match_routes(self):
        data = api_server._api_chains(_query(min_level=14.0, lock=True), uid="11753521")
        self.assertEqual(data["min_level_mode"], "locked")
        self.assertEqual(data["floor_source"], "locked")
        self.assertEqual(data["actual"]["chain_steps"], [10, 10, 10, 5, 3])
        self.assertEqual(data["actual"]["min_level"], 14.0)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertTrue(data["suggestion_honored"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9 for step in chain["path"]))
        self.assertEqual([c["steps"] for c in data["chains"][:3]], [10, 10, 10])

    def test_suggestion15_high_insufficient_falls_back_not_to_9(self):
        data = api_server._api_chains(_query(chart_id="11663-6", min_level=15.0),
                                      uid="11753521")
        self.assertEqual(data["min_level_mode"], "suggested")
        self.assertEqual(data["actual"]["min_level"], 13.2)
        self.assertFalse(data["suggestion_honored"])
        relax = next(item for item in data["relaxed"] if item["field"] == "min_level")
        self.assertEqual(relax["from"], 15.0)
        self.assertEqual(relax["to"], 13.2)
        self.assertIn("能力带", data["reason"])
        self.assertGreaterEqual(data["actual"]["min_level"], 13.2)
        self.assertNotIn("7.8", str(data["actual"]))

    def test_locked15_is_hard_and_leaves_manual_ability_lower(self):
        data = api_server._api_chains(_query(chart_id="11663-6", min_level=15.0, lock=True),
                                      uid="11753521")
        self.assertEqual(data["min_level_mode"], "locked")
        self.assertEqual(data["actual"]["min_level"], 15.0)
        self.assertEqual(data["actual"]["steps"], 3)
        self.assertEqual(data["manual_lower_floor"], 13.2)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 15.0 - 1e-9 for step in chain["path"]))

    def test_manual_stamina_changes_length_and_session_capacity(self):
        light = api_server._api_chains(_query(stamina="light"), uid="11753521")
        standard = api_server._api_chains(_query(), uid="11753521")
        self.assertEqual(light["chains"][0]["steps"], 8)
        self.assertEqual(standard["chains"][0]["steps"], 10)
        self.assertNotEqual(light["chains"][0]["path"], standard["chains"][0]["path"])
        self.assertIn("轻体力", light["reason"])
        self.assertEqual(light["stamina_profile"]["today"], "light")
        lock_standard = api_server._api_chains(_query(min_level=14.0, lock=True), uid="10667199")
        lock_heavy = api_server._api_chains(_query(min_level=14.0, lock=True, stamina="heavy"),
                                           uid="10667199")
        self.assertEqual(lock_standard["chains"][0]["session_count"], 2)
        self.assertEqual(lock_heavy["chains"][0]["session_count"], 1)

    def test_new_player_without_scores_uses_relative_fallback_band(self):
        data = api_server._api_chains(_query(model=None))
        self.assertEqual(data["min_level_mode"], "ability")
        self.assertEqual(data["floor_source"], "ability_band")
        self.assertEqual(data["ability_band"]["source"], "fallback")
        self.assertEqual(data["ability_band"]["comfort_low"], 12.9)
        self.assertEqual(data["ability_band"]["comfort_high"], 14.0)
        self.assertGreaterEqual(data["actual"]["min_level"], 12.9)
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 12.9 - 1e-9 for step in chain["path"]))

    def test_v2_probe_previews_band_and_reports_feasible(self):
        data = api_server._api_chains(_query(min_level=14.0, probe=True), uid="11753521")
        self.assertTrue(data["probe"])
        self.assertTrue(data["feasibility"]["feasible"])
        self.assertEqual(data["actual"]["chain_steps"], [10] * 5)
        self.assertTrue(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertEqual(data["ability_band"]["comfort_low"], 13.2)

    def test_v2_single_fallback_keeps_locked_floor(self):
        with mock.patch.object(api_server, "_try_v2_multichain",
                               return_value=(None, ValueError("forced"))):
            data = api_server._api_chains(_query(min_level=14.0, lock=True), uid="11753521")
        self.assertEqual(data["model"], "v2")
        self.assertEqual(data["fallback"], "whole_path")
        self.assertEqual(data["chain_count"], 1)
        self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9
                            for step in data["chains"][0]["path"]))

    def test_legacy_model_remains_available(self):
        data = api_server._api_chains(_query(model="legacy"))
        self.assertEqual(data["model"], "legacy")
        self.assertEqual(data["actual"]["chain_steps"], [10] * 5)
        self.assertEqual(data["actual"]["min_level"], 7.8)
        self.assertNotIn("average_hit", data["chains"][0])


if __name__ == "__main__":
    unittest.main()
