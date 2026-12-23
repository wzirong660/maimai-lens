# -*- coding: utf-8 -*-
"""Regression tests for chart_id targets that are not Master.

The web endpoints used to default `difficulty` to Master even when `chart_id`
was supplied, so Re:MASTER targets such as 11778-6 failed target lookup before
the chain/segments/focus calculation even started.
"""
import os
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy  # noqa: F401
except ImportError:  # pragma: no cover - segment chains need the web extra
    numpy = None

from maimai_lens import chain, paths
from web import api_server

TARGET_ID = "11778-6"
MASTER_ID = "11662-5"
DATA_READY = (
    (paths.DATA_DIR / "features.jsonl").is_file()
    and (paths.DATA_DIR / "segments.jsonl.gz").is_file()
)
SEGMENTS_READY = (paths.DATA_DIR / "segments.jsonl.gz").is_file()


def _chart_root_for(row):
    candidates = []
    env_root = os.environ.get("MAIMAI_LENS_CHARTS")
    if env_root:
        candidates.append(Path(env_root).expanduser())
    candidates.extend([
        Path(paths.CHART_ROOT),
        Path(paths.REPO_ROOT) / ".." / "舞萌",
        Path(paths.REPO_ROOT).parent.parent / "舞萌",
    ])
    for candidate in candidates:
        try:
            if (candidate / row["path"]).is_file():
                return candidate
        except OSError:
            continue
    return None


@unittest.skipUnless(DATA_READY, "local features/segments data are required")
class ReMasterTargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.target = next((row for row in cls.rows if str(row.get("chart_id")) == TARGET_ID), None)
        if cls.target is None:
            raise unittest.SkipTest("target 11778-6 not present in local features")
        cls.chart_root = _chart_root_for(cls.target)

    def test_search_target_accepts_chart_id_without_query(self):
        target, _ = chain.search_target(self.rows, None, None, TARGET_ID)
        self.assertEqual(str(target["chart_id"]), TARGET_ID)
        self.assertEqual(target["difficulty_name"], "Re:MASTER")
        self.assertEqual(target["level_num"], 14.0)

    @unittest.skipUnless(SEGMENTS_READY, "segments.jsonl.gz is required")
    def test_chains_with_chart_id_only(self):
        result = api_server._api_chains({
            "chart_id": [TARGET_ID],
            "steps": ["10"],
            "min_level": ["0"],
            "min_gap": ["0.45"],
            "max_gap": ["1.1"],
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["target"]["chart_id"], TARGET_ID)
        self.assertEqual(result["target"]["difficulty_name"], "Re:MASTER")
        self.assertGreaterEqual(len(result["chains"]), 1)
        self.assertEqual(result["chains"][0]["path"][-1]["chart_id"], TARGET_ID)

    @unittest.skipUnless(SEGMENTS_READY, "segments.jsonl.gz is required")
    def test_master_chart_id_path_is_unchanged(self):
        result = api_server._api_chains({
            "chart_id": [MASTER_ID],
            "steps": ["5"],
            "min_level": ["0"],
            "min_gap": ["0.45"],
            "max_gap": ["1.1"],
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["target"]["difficulty_name"], "Master")
        self.assertEqual(len(result["chains"]), 5)

    def test_breakdown_with_chart_id_only(self):
        if not self.chart_root:
            self.skipTest("chart files are required for breakdown")
        with mock.patch.object(paths, "CHART_ROOT", self.chart_root):
            result = api_server._api_breakdown({"chart_id": [TARGET_ID]})
        self.assertTrue(result["ok"])
        self.assertEqual(result["target"]["chart_id"], TARGET_ID)
        self.assertEqual(result["target"]["difficulty_name"], "Re:MASTER")
        self.assertEqual(len(result["segments"]), 8)

    def test_focus_with_chart_id_only(self):
        result = api_server._api_focus({
            "chart_id": [TARGET_ID],
            "focus_tags": ["双交互,跨手"],
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["target"]["chart_id"], TARGET_ID)
        self.assertEqual(result["target"]["difficulty_name"], "Re:MASTER")
        self.assertGreaterEqual(len(result["steps"]), 2)
        self.assertEqual(result["steps"][-1]["chart_id"], TARGET_ID)

    def test_breakdown_query_mismatch_error_is_player_facing(self):
        with self.assertRaises(ValueError) as raised:
            api_server._api_breakdown({
                "query": ["raputa"],
                "difficulty": ["Re:MASTER"],
            })
        message = str(raised.exception)
        self.assertNotIn("no matching chart", message)
        self.assertNotIn("query=", message)
        self.assertIn("Re:MASTER", message)

    def test_focus_query_mismatch_error_is_player_facing(self):
        with self.assertRaises(ValueError) as raised:
            api_server._api_focus({
                "query": ["raputa"],
                "difficulty": ["Re:MASTER"],
            })
        message = str(raised.exception)
        self.assertNotIn("no matching chart", message)
        self.assertNotIn("query=", message)
        self.assertIn("Re:MASTER", message)

    def test_chains_query_mismatch_error_is_player_facing(self):
        with self.assertRaises(ValueError) as raised:
            api_server._api_chains({
                "query": ["raputa"],
                "difficulty": ["Re:MASTER"],
                "steps": ["5"],
            })
        message = str(raised.exception)
        self.assertNotIn("no matching chart", message)
        self.assertNotIn("query=", message)
        self.assertIn("Re:MASTER", message)

    def test_chart_id_wins_over_stale_difficulty_for_all_endpoints(self):
        target, _ = api_server._api_target_lookup({
            "chart_id": [TARGET_ID],
            "difficulty": ["Master"],
        })
        self.assertEqual(target["difficulty_name"], "Re:MASTER")
        chains = api_server._api_chains({
            "chart_id": [TARGET_ID],
            "difficulty": ["Master"],
            "steps": ["5"],
        })
        self.assertEqual(chains["target"]["difficulty_name"], "Re:MASTER")
        focus = api_server._api_focus({
            "chart_id": [TARGET_ID],
            "difficulty": ["Master"],
        })
        self.assertEqual(focus["target"]["difficulty_name"], "Re:MASTER")
        if self.chart_root:
            with mock.patch.object(paths, "CHART_ROOT", self.chart_root):
                breakdown = api_server._api_breakdown({
                    "chart_id": [TARGET_ID],
                    "difficulty": ["Master"],
                })
            self.assertEqual(breakdown["target"]["difficulty_name"], "Re:MASTER")
            self.assertEqual(len(breakdown["segments"]), 8)


if __name__ == "__main__":
    unittest.main()
