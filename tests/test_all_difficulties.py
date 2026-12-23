# -*- coding: utf-8 -*-
"""Systematic target resolution and full-difficulty endpoint coverage.

The API/CLI must never apply the query-only default difficulty=Master when a
chart_id is supplied.  Every feature record is checked through the API lookup
helper; every supported difficulty then gets chain / breakdown / focus
coverage with the original user acceptance targets.
"""
import inspect
import os
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

try:
    import numpy  # noqa: F401
except ImportError:  # pragma: no cover - chain endpoints need the web extra
    numpy = None

from maimai_lens import paths
from web import api_server

DATA_READY = (paths.DATA_DIR / "features.jsonl").is_file()
SEGMENTS_READY = (paths.DATA_DIR / "segments.jsonl.gz").is_file()
TARGETS = {
    "Basic": "11820-2",
    "Advanced": "834-3",
    "Expert": "11662-4",
    "Master": "11662-5",
    "Re:MASTER": "11778-6",
    "宴": "100018-7",
}
EXPECTED_DIFFICULTY_COUNTS = {
    "Basic": 1699,
    "Advanced": 1699,
    "Expert": 1699,
    "Master": 1699,
    "Re:MASTER": 171,
    "宴": 128,
}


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
        except (OSError, KeyError):
            continue
    return None


@unittest.skipUnless(DATA_READY, "local features data are required")
class AllChartTargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.by_id = {}
        for row in cls.rows:
            cls.by_id.setdefault(str(row.get("chart_id")), row)

    def test_difficulty_distribution(self):
        counts = Counter(row.get("difficulty_name") for row in self.rows)
        self.assertEqual(dict(counts), EXPECTED_DIFFICULTY_COUNTS)
        self.assertEqual(len(self.rows), 7095)
        self.assertEqual(len(self.by_id), 7087)

    def test_every_feature_chart_id_resolves_without_default_master(self):
        resolved = 0
        for row in self.rows:
            with self.subTest(chart_id=row.get("chart_id")):
                target, candidates = api_server._api_target_lookup({
                    "chart_id": [row["chart_id"]],
                    "region": ["all"],
                })
                self.assertEqual(str(target["chart_id"]), str(row["chart_id"]))
                self.assertEqual(target["difficulty_name"], row["difficulty_name"])
                self.assertIn(target["chart_id"], [c["chart_id"] for c in candidates])
                resolved += 1
        self.assertEqual(resolved, 7095)

    def test_every_difficulty_chart_id_ignores_stale_master_difficulty(self):
        for expected, chart_id in TARGETS.items():
            with self.subTest(difficulty=expected, chart_id=chart_id):
                target, _ = api_server._api_target_lookup({
                    "chart_id": [chart_id],
                    "difficulty": ["Master"],
                    "region": ["all"],
                })
                self.assertEqual(target["difficulty_name"], expected)

    def test_cli_and_api_entries_use_the_shared_resolver(self):
        from maimai_lens import chain, greedy, segment, weak_chain
        for fn in (chain.main, greedy.main, segment.main, weak_chain.main):
            source = inspect.getsource(fn)
            with self.subTest(entry=fn.__module__):
                self.assertTrue("resolve_target(" in source or "resolve_target_or_exit(" in source)
                self.assertNotIn("search_target(", source)
        api_source = inspect.getsource(api_server._api_target_lookup)
        self.assertIn("regions.resolve_target(", api_source)
        self.assertNotIn("search_target(", api_source)

    def test_query_only_still_uses_difficulty_filter(self):
        master, _ = api_server._api_target_lookup({"query": ["raputa"]})
        self.assertEqual(master["difficulty_name"], "Master")
        expert, _ = api_server._api_target_lookup({
            "query": ["raputa"],
            "difficulty": ["Expert"],
        })
        self.assertEqual(expert["difficulty_name"], "Expert")
        self.assertEqual(str(expert["chart_id"]), "11662-4")


ENDPOINT_REGION = {"宴": "jp"}


@unittest.skipUnless(DATA_READY and SEGMENTS_READY,
                     "local features + segments data are required")
class AllDifficultyEndpointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.by_id = {str(row.get("chart_id")): row for row in cls.rows}
        cls.targets = {name: cls.by_id[chart_id] for name, chart_id in TARGETS.items()}

    def test_chains_breakdown_focus_for_each_difficulty(self):
        for expected, chart_id in TARGETS.items():
            row = self.targets[expected]
            with self.subTest(difficulty=expected, chart_id=chart_id):
                region = ENDPOINT_REGION.get(expected, "cn")
                chains = api_server._api_chains({
                    "chart_id": [chart_id],
                    "steps": ["10"],
                    "region": [region],
                })
                self.assertTrue(chains["ok"])
                self.assertEqual(chains["target"]["chart_id"], chart_id)
                self.assertEqual(chains["target"]["difficulty_name"], expected)
                self.assertGreaterEqual(chains["chain_count"], 1)
                self.assertEqual(chains["chains"][0]["path"][-1]["chart_id"], chart_id)
                if expected == "Master" and chart_id == "11662-5":
                    self.assertEqual(chains["chain_count"], 5)
                    self.assertIsNone(chains["fallback"])

                focus = api_server._api_focus({
                    "chart_id": [chart_id],
                    "region": [region],
                })
                self.assertTrue(focus["ok"])
                self.assertEqual(focus["target"]["chart_id"], chart_id)
                self.assertEqual(focus["target"]["difficulty_name"], expected)
                self.assertGreaterEqual(len(focus["steps"]), 2)
                self.assertEqual(focus["steps"][-1]["chart_id"], chart_id)

                chart_root = _chart_root_for(row)
                if not chart_root:
                    continue
                with mock.patch.object(paths, "CHART_ROOT", chart_root):
                    breakdown = api_server._api_breakdown({
                        "chart_id": [chart_id],
                        "region": [region],
                    })
                self.assertTrue(breakdown["ok"])
                self.assertEqual(breakdown["target"]["chart_id"], chart_id)
                self.assertEqual(breakdown["target"]["difficulty_name"], expected)
                self.assertEqual(len(breakdown["segments"]), 8)


if __name__ == "__main__":
    unittest.main()
