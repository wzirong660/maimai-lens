# -*- coding: utf-8 -*-
"""Chain relaxation, shortfall metadata, probes and single-chain fallback."""
import itertools
import unittest
from unittest import mock

from web import api_server


def _query(chart_id, steps, min_level=0.0, min_gap=0.45, max_gap=1.10, probe=False, region=None):
    qs = {
        "chart_id": [str(chart_id)],
        "steps": [str(steps)],
        "min_level": [str(min_level)],
        "min_gap": [str(min_gap)],
        "max_gap": [str(max_gap)],
    }
    if probe:
        qs["probe"] = ["1"]
    if region:
        qs["region"] = [region]
    # These are the legacy-model regression tests; V2 has its own test file.
    qs.setdefault("model", ["legacy"])
    return qs


class ChainRelaxTest(unittest.TestCase):
    def test_strict_request_auto_relaxes_gap_not_floor(self):
        data = api_server._api_chains(_query("11662-5", 14, 13.0, 0.6, 0.8))
        self.assertEqual(data["chain_count"], 5)
        self.assertEqual([chain["steps"] for chain in data["chains"]], [14] * 5)
        self.assertEqual(data["requested"]["steps"], 14)
        self.assertEqual(data["actual"]["steps"], 14)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertTrue(any(item["field"] == "min_gap" for item in data["relaxed"]))
        self.assertNotIn("no feasible", data["reason"])
        self.assertIn("同档", data["reason"])
        self.assertIsNone(data["fallback"])
        self.assertEqual(data["suggested"]["min_level"], 13.0)
        self.assertTrue(data["floor_honored"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 13.0 - 1e-9 for step in chain["path"]))

    def test_same_level_relaxation_reaches_requested_length_under_floor(self):
        data = api_server._api_chains(_query("11662-5", 12, 12.0, 0.5, 1.0))
        self.assertEqual([chain["steps"] for chain in data["chains"]], [12] * 5)
        self.assertEqual(data["actual"]["steps"], 12)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertTrue(any(item["field"] == "min_gap" for item in data["relaxed"]))
        self.assertIn("同档", data["reason"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 12.0 - 1e-9 for step in chain["path"]))

    def test_high_floor_shortfall_keeps_floor_and_offers_manual_lower(self):
        # 15.0 has only three normal charts (one target + two peers).
        data = api_server._api_chains(_query("11663-6", 10, 15.0))
        self.assertEqual(data["actual"]["steps"], 3)
        self.assertEqual(data["actual"]["min_level"], 15.0)
        self.assertEqual(data["requested"]["min_level"], 15.0)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertTrue(any(item["field"] == "steps" for item in data["relaxed"]))
        self.assertIn("条件太严", data["reason"])
        self.assertIn("起点 15.0 保持不变", data["reason"])
        self.assertEqual(data["suggested"]["min_level"], 15.0)
        self.assertEqual(data["suggested"]["steps"], 3)
        self.assertEqual(data["manual_lower_floor"], 14.5)
        self.assertNotIn("从", data["reason"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 15.0 - 1e-9 for step in chain["path"]))

    def test_explicit_14_on_raputa_stays_in_high_pool(self):
        data = api_server._api_chains(_query("11662-5", 10, 14.0))
        self.assertEqual([chain["steps"] for chain in data["chains"]], [10] * 5)
        self.assertEqual(data["requested"]["min_level"], 14.0)
        self.assertEqual(data["actual"]["min_level"], 14.0)
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertEqual(data["suggested"]["min_level"], 14.0)
        self.assertIsNone(data["manual_lower_floor"])
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9 for step in chain["path"]))

    def test_default_floor_uses_player_b50_band(self):
        with mock.patch.object(api_server, "_chain_default_min_level", return_value=13.2) as lookup:
            data = api_server._api_chains(_query("11662-5", 10, 0.0), uid="777")
        lookup.assert_called_once()
        self.assertEqual(data["requested"]["min_level"], 13.2)
        self.assertEqual(data["floor_source"], "player_b50")
        self.assertFalse(data["min_level_explicit"])
        self.assertGreaterEqual(data["actual"]["min_level"], 13.2)
        for chain in data["chains"]:
            self.assertTrue(all(step["level_num"] >= 13.2 - 1e-9 for step in chain["path"]))

    def test_explicit_floor_beats_default_floor(self):
        with mock.patch.object(api_server, "_chain_default_min_level", return_value=13.2) as lookup:
            data = api_server._api_chains(_query("11662-5", 10, 14.0), uid="777")
        lookup.assert_not_called()
        self.assertEqual(data["requested"]["min_level"], 14.0)
        self.assertEqual(data["floor_source"], "explicit")
        self.assertTrue(data["min_level_explicit"])

    def test_recommended_settings_restore_ten_steps(self):
        recommended = api_server.CHAIN_RECOMMENDED
        data = api_server._api_chains(_query(
            "11662-5", recommended["steps"], recommended["min_level"],
            recommended["min_gap"], recommended["max_gap"],
        ))
        self.assertEqual([chain["steps"] for chain in data["chains"]], [10] * 5)
        self.assertEqual(data["requested"]["steps"], 10)
        self.assertEqual(data["relaxed"], [])
        self.assertIn("排满 10 首", data["reason"])

    def test_probe_reports_current_feasibility_without_auto_relax(self):
        feasible = api_server._api_chains(
            _query("11662-5", 14, 13.0, 0.6, 0.8, probe=True))
        self.assertTrue(feasible["probe"])
        self.assertTrue(feasible["feasibility"]["feasible"])
        self.assertEqual(feasible["feasibility"]["steps"], 14)
        self.assertFalse(any(item["field"] == "min_level" for item in feasible["relaxed"]))
        short = api_server._api_chains(
            _query("11663-6", 10, 15.0, probe=True))
        self.assertTrue(short["feasibility"]["feasible"])
        self.assertEqual(short["feasibility"]["steps"], 3)
        self.assertIn("只能排到 3 首", short["reason"])
        self.assertIn("起点 15.0 保持不变", short["reason"])
        self.assertEqual(short["manual_lower_floor"], 14.5)

    def test_parameter_matrix_has_generic_relaxation_metadata(self):
        for steps, min_level, (min_gap, max_gap) in itertools.product(
                (2, 8, 12, 14), (0.0, 13.0), ((0.45, 1.10), (0.6, 0.8))):
            with self.subTest(steps=steps, min_level=min_level,
                              min_gap=min_gap, max_gap=max_gap):
                data = api_server._api_chains(_query(
                    "11662-5", steps, min_level, min_gap, max_gap))
                self.assertTrue(data["ok"])
                self.assertEqual(data["requested"], {
                    "steps": steps, "min_level": min_level,
                    "min_gap": min_gap, "max_gap": max_gap,
                })
                self.assertGreaterEqual(data["chain_count"], 1)
                self.assertLessEqual(data["actual"]["steps"], steps)
                self.assertIn(data["fallback"], (None, "whole_path"))
                self.assertNotIn("no matching", data["reason"])
                self.assertNotIn("no feasible", data["reason"])
                fields = {item["field"] for item in data["relaxed"]}
                self.assertNotIn("min_level", fields)
                self.assertGreaterEqual(data["actual"]["min_level"], min_level - 0.005)
                if data["actual"]["steps"] < steps:
                    self.assertIn("steps", fields)
                    self.assertIn("条件太严", data["reason"])
                if data["fallback"] == "whole_path":
                    self.assertIn("整谱单链", data["reason"])
                self.assertTrue(data["suggested"])
                self.assertTrue(data["recommended"])

    def test_min_level_above_target_is_rejected(self):
        with self.assertRaises(ValueError) as raised:
            api_server._api_chains(_query("11820-2", 10, 13.0))
        self.assertIn("起点定数不能高于目标定数", str(raised.exception))

    def test_invalid_parameter_matrix_is_readable_chinese(self):
        cases = [
            {"chart_id": ["11662-5"], "steps": ["1"]},
            {"chart_id": ["11662-5"], "steps": ["15"]},
            {"chart_id": ["11662-5"], "min_gap": ["0"]},
            {"chart_id": ["11662-5"], "min_gap": ["0.8"], "max_gap": ["0.5"]},
            {"chart_id": ["11662-5"], "min_level": ["-1"]},
        ]
        for qs in cases:
            with self.subTest(qs=qs):
                with self.assertRaises(ValueError) as raised:
                    api_server._api_chains(qs)
                message = str(raised.exception)
                self.assertNotIn("no feasible", message)
                self.assertNotIn("no matching", message)
                self.assertTrue(any("\u4e00" <= ch <= "\u9fff" for ch in message))

    def test_whole_path_fallback_respects_high_floor(self):
        with mock.patch.object(api_server, "_try_multichain",
                               return_value=(None, ValueError("forced"))):
            data = api_server._api_chains(_query("11662-5", 10, 14.0))
        self.assertEqual(data["fallback"], "whole_path")
        self.assertEqual(data["chain_count"], 1)
        chain = data["chains"][0]
        self.assertEqual(chain["steps"], 10)
        self.assertTrue(all(step["level_num"] >= 14.0 - 1e-9 for step in chain["path"]))
        self.assertFalse(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertEqual(data["requested"]["min_level"], 14.0)

    def test_whole_path_fallback_metadata_and_target(self):
        with mock.patch.object(api_server, "_try_multichain",
                               return_value=(None, ValueError("forced"))):
            data = api_server._api_chains(_query("11662-5", 14))
        self.assertEqual(data["fallback"], "whole_path")
        self.assertEqual(data["chain_count"], 1)
        chain = data["chains"][0]
        self.assertEqual(chain["label"], "整谱单链")
        self.assertEqual(chain["steps"], 14)
        self.assertEqual(len(chain["path"]), 14)
        self.assertTrue(chain["path"][-1]["is_target"])
        self.assertEqual(data["requested"]["steps"], 14)
        self.assertEqual(data["actual"]["steps"], 14)
        self.assertIn("整谱单链", data["reason"])

    def test_real_low_level_target_without_single_path_has_readable_error(self):
        # Basic 1.0 has no lower-level candidate, so even the whole-chart
        # fallback cannot produce a ladder.
        with self.assertRaises(ValueError) as raised:
            api_server._api_chains(_query("11035-2", 10, region="all"))
        message = str(raised.exception)
        self.assertIn("多链和整谱单链都没排出来", message)
        self.assertNotIn("no feasible", message)

    def test_no_single_path_error_is_readable_chinese(self):
        with mock.patch.object(api_server, "_try_multichain",
                               return_value=(None, ValueError("forced"))), \
             mock.patch("maimai_lens.chain.find_path",
                        side_effect=SystemExit("no feasible training path found")):
            with self.assertRaises(ValueError) as raised:
                api_server._api_chains(_query("11662-5", 14))
        message = str(raised.exception)
        self.assertIn("多链和整谱单链都没排出来", message)
        self.assertNotIn("no feasible", message)
        self.assertNotIn("no matching", message)


if __name__ == "__main__":
    unittest.main()
