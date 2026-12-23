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
    return qs


class ChainRelaxTest(unittest.TestCase):
    def test_strict_request_auto_relaxes_and_reaches_requested_length(self):
        data = api_server._api_chains(_query("11662-5", 14, 13.0, 0.6, 0.8))
        self.assertEqual(data["chain_count"], 5)
        self.assertEqual([chain["steps"] for chain in data["chains"]], [14] * 5)
        self.assertEqual(data["requested"]["steps"], 14)
        self.assertEqual(data["actual"]["steps"], 14)
        self.assertTrue(any(item["field"] == "min_level" for item in data["relaxed"]))
        self.assertNotIn("no feasible", data["reason"])
        self.assertIn("13.0", data["reason"])
        self.assertIsNone(data["fallback"])
        self.assertEqual(data["suggested"]["min_level"], 0.0)

    def test_short_request_reports_shortfall_and_suggestion_retry_succeeds(self):
        data = api_server._api_chains(_query("11662-5", 12, 12.0, 0.5, 1.0))
        self.assertEqual([chain["steps"] for chain in data["chains"]], [9] * 5)
        self.assertEqual(data["requested"]["steps"], 12)
        self.assertEqual(data["actual"]["steps"], 9)
        self.assertTrue(any(item["field"] == "steps" for item in data["relaxed"]))
        self.assertIn("条件太严", data["reason"])
        self.assertIn("9 首", data["reason"])
        suggested = data["suggested"]
        self.assertEqual(suggested["steps"], 12)
        self.assertEqual(suggested["min_level"], 0.0)
        retried = api_server._api_chains(_query(
            "11662-5", suggested["steps"], suggested["min_level"],
            suggested["min_gap"], suggested["max_gap"],
        ))
        self.assertEqual([chain["steps"] for chain in retried["chains"]], [12] * 5)
        self.assertNotIn("条件太严", retried["reason"])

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
        infeasible = api_server._api_chains(
            _query("11662-5", 14, 13.0, 0.6, 0.8, probe=True))
        self.assertTrue(infeasible["probe"])
        self.assertFalse(infeasible["feasibility"]["feasible"])
        self.assertEqual(infeasible["feasibility"]["steps"], 0)
        self.assertIn("起点 13.0 偏高", infeasible["reason"])
        short = api_server._api_chains(
            _query("11662-5", 12, 12.0, 0.5, 1.0, probe=True))
        self.assertTrue(short["feasibility"]["feasible"])
        self.assertEqual(short["feasibility"]["steps"], 9)
        self.assertIn("最多只能排到 9 首", short["reason"])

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
                if data["actual"]["steps"] < steps:
                    self.assertIn("steps", fields)
                    self.assertIn("条件太严", data["reason"])
                if data["fallback"] == "whole_path":
                    self.assertIn("整谱单链", data["reason"])
                self.assertTrue(data["suggested"])
                self.assertTrue(data["recommended"])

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
