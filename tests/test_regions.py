# -*- coding: utf-8 -*-
"""Region data, CN whitelist and per-chart filtering tests."""
import os
import random
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import ability, paths, player, regions
from web import api_server

DATA_READY = (paths.DATA_DIR / "features.jsonl").is_file()
SEGMENTS_READY = (paths.DATA_DIR / "segments.jsonl.gz").is_file()


def _chart_root_for(row):
    candidates = []
    env_root = os.environ.get("MAIMAI_LENS_CHARTS")
    if env_root:
        candidates.append(Path(env_root).expanduser())
    candidates.extend([Path(paths.CHART_ROOT), Path(paths.REPO_ROOT).parent / "舞萌"])
    for candidate in candidates:
        try:
            if (candidate / row["path"]).is_file():
                return candidate
        except (OSError, KeyError):
            continue
    return None


@unittest.skipUnless(DATA_READY, "local features data are required")
class RegionDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.data = regions.load_region_data()
        cls.chart_map = cls.data.get("charts") or {}
        cls.by_id = {}
        for row in cls.rows:
            cls.by_id.setdefault(str(row.get("chart_id")), row)

    def test_region_statistics_and_source(self):
        stats = self.data["stats"]
        self.assertEqual(stats["total"], 7095)
        self.assertEqual(stats["cn"], 5653)
        self.assertEqual(stats["cn_unique"], 5645)
        self.assertEqual(stats["region_jp"], 6238)
        self.assertEqual(stats["region_intl"], 6050)
        self.assertEqual(stats["region_us"], 5824)
        self.assertEqual(stats["unknown_old"], 758)
        self.assertEqual(stats["metadata_found"], 6337)
        self.assertEqual(stats["cn_rejected"], 55)
        self.assertEqual(stats["utage_cn_unverified"], 84)
        self.assertEqual(stats["songs_total"], 1732)
        self.assertEqual(stats["songs_with_cn"], 1322)
        self.assertEqual(stats["songs_without_cn"], 410)
        self.assertEqual(len(self.chart_map), 7087)
        sources = self.data["sources"]
        self.assertEqual(sources["metadata"]["songs"], 1646)
        self.assertEqual(sources["metadata"]["latest_version"], "MAGiCAL")
        self.assertEqual(sources["cn"]["songs"], 1324)
        self.assertEqual(sources["cn"]["source_version"], "Ver.CN1.60")
        self.assertEqual(sources["cn"]["source_updated"], "2026年12月17日")

    def test_every_chart_has_region_record_and_valid_regions(self):
        allowed = {"cn", "jp", "intl", "us"}
        for row in self.rows:
            chart_id = str(row["chart_id"])
            with self.subTest(chart_id=chart_id):
                self.assertIn(chart_id, self.chart_map)
                info = self.chart_map[chart_id]
                self.assertTrue(set(info["regions"]).issubset(allowed))
                if info["utage"]:
                    # CN DB has no Utage difficulty fields; conservative policy.
                    self.assertNotIn("cn", info["regions"])
        self.assertEqual(sum(1 for info in self.chart_map.values() if info["utage"]), 128)
        self.assertEqual(sum(1 for info in self.chart_map.values() if info["utage"] and not info["regions"]), 29)

    def test_known_examples(self):
        self.assertEqual(regions.chart_regions("11662-4"), ["cn", "jp", "intl", "us"])
        self.assertEqual(regions.chart_regions("11778-6"), ["cn", "jp", "intl", "us"])
        self.assertEqual(regions.chart_regions("10560-2"), ["jp"])
        self.assertEqual(self.by_id["10560-2"]["title"], "回レ！雪月花[DX]")
        self.assertEqual(regions.chart_regions("10021-2"), [])
        self.assertEqual(self.by_id["10021-2"]["title"], "コネクト[DX]")
        self.assertEqual(regions.chart_regions("100018-7"), ["jp", "intl"])
        self.assertEqual(regions.chart_regions("100772-7"), [])
        self.assertIn("cn", regions.chart_regions("11007-5"))
        self.assertNotIn("cn", regions.chart_regions("11007-6"))

    def test_every_cn_chart_resolves_in_cn_mode(self):
        cn_ids = [cid for cid, info in self.chart_map.items() if "cn" in info["regions"]]
        self.assertEqual(len(cn_ids), 5645)
        for chart_id in cn_ids:
            with self.subTest(chart_id=chart_id):
                target, _ = api_server._api_target_lookup({
                    "chart_id": [chart_id],
                    "region": ["cn"],
                })
                self.assertEqual(str(target["chart_id"]), chart_id)
                self.assertIn("cn", target["regions"])


@unittest.skipUnless(DATA_READY, "local features data are required")
class RegionFilteringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.by_id = {str(row.get("chart_id")): row for row in cls.rows}

    def _path_chart_ids(self, data):
        return [str(step["chart_id"]) for chain in data["chains"] for step in chain["path"]]

    def test_cn_chains_only_contain_cn_nodes_and_20_chain_sample(self):
        targets = ["11820-2", "834-3", "11662-4", "11778-6", "11662-5"]
        all_chains = []
        for chart_id in targets:
            data = api_server._api_chains({
                "chart_id": [chart_id], "region": ["cn"], "steps": ["10"],
            })
            self.assertEqual(data["region"], "cn")
            for chain in data["chains"]:
                for step in chain["path"]:
                    self.assertIn("cn", regions.chart_regions(step["chart_id"]))
                all_chains.append(chain)
        self.assertGreaterEqual(len(all_chains), 20)
        sample = random.Random(20261223).sample(all_chains, 20)
        self.assertEqual(len(sample), 20)
        for chain in sample:
            self.assertTrue(chain["path"])
            for step in chain["path"]:
                self.assertIn("cn", regions.chart_regions(step["chart_id"]))

    def test_cn_fallback_whole_path_only_uses_cn(self):
        with mock.patch.object(api_server, "_try_multichain",
                               return_value=(None, ValueError("forced"))):
            data = api_server._api_chains({
                "chart_id": ["11662-5"], "region": ["cn"], "steps": ["14"],
                "model": ["legacy"],
            })
        self.assertEqual(data["fallback"], "whole_path")
        self.assertEqual(data["chain_count"], 1)
        for step in data["chains"][0]["path"]:
            self.assertIn("cn", regions.chart_regions(step["chart_id"]))

    def test_cn_focus_steps_only_use_cn(self):
        for chart_id in ("11820-2", "834-3", "11662-4", "11778-6"):
            with self.subTest(chart_id=chart_id):
                data = api_server._api_focus({
                    "chart_id": [chart_id], "region": ["cn"],
                })
                self.assertTrue(data["target"]["regions"])
                for step in data["steps"]:
                    self.assertIn("cn", regions.chart_regions(step["chart_id"]))

    def test_jp_only_target_blocked_in_cn_and_works_in_jp(self):
        with self.assertRaises(regions.RegionUnavailable) as raised:
            api_server._api_chains({"chart_id": ["10560-2"]})
        self.assertIn("国服没有", str(raised.exception))
        self.assertIn("日服", str(raised.exception))
        for fn in (api_server._api_breakdown, api_server._api_focus):
            with self.subTest(fn=fn.__name__):
                with self.assertRaises(regions.RegionUnavailable):
                    fn({"chart_id": ["10560-2"]})

        data = api_server._api_chains({
            "chart_id": ["10560-2"], "region": ["jp"], "steps": ["10"],
        })
        self.assertEqual(data["target"]["difficulty_name"], "Basic")
        for step in data["chains"][0]["path"]:
            self.assertIn("jp", regions.chart_regions(step["chart_id"]))

        focus = api_server._api_focus({"chart_id": ["10560-2"], "region": ["jp"]})
        self.assertEqual(focus["target"]["chart_id"], "10560-2")

    def test_unknown_old_target_blocked_in_cn_but_available_in_all(self):
        with self.assertRaises(regions.RegionUnavailable) as raised:
            api_server._api_chains({"chart_id": ["10021-2"]})
        self.assertIn("没有区域记录", str(raised.exception))
        data = api_server._api_chains({
            "chart_id": ["10021-2"], "region": ["all"], "steps": ["10"],
        })
        self.assertEqual(data["target"]["chart_id"], "10021-2")
        self.assertEqual(data["target"]["regions"], [])

    def test_utage_is_not_cn_and_is_gated(self):
        with self.assertRaises(regions.RegionUnavailable):
            api_server._api_chains({"chart_id": ["100018-7"]})
        data = api_server._api_chains({
            "chart_id": ["100018-7"], "region": ["jp"], "steps": ["10"],
        })
        self.assertEqual(data["target"]["difficulty_name"], "宴")
        self.assertEqual(data["target"]["regions"], ["jp", "intl"])
        self.assertNotIn("cn", data["target"]["regions"])
        for step in data["chains"][0]["path"]:
            self.assertIn("jp", regions.chart_regions(step["chart_id"]))
        with self.assertRaises(regions.RegionUnavailable):
            api_server._api_focus({"chart_id": ["100018-7"]})

    def test_same_song_cn_master_cannot_use_non_cn_remaster(self):
        data = api_server._api_chains({
            "chart_id": ["11007-5"], "region": ["cn"], "steps": ["10"],
        })
        chart_ids = self._path_chart_ids(data)
        self.assertNotIn("11007-6", chart_ids)
        for chart_id in chart_ids:
            self.assertIn("cn", regions.chart_regions(chart_id))
        with self.assertRaises(regions.RegionUnavailable):
            api_server._api_target_lookup({
                "query": ["超常マイマイン"], "difficulty": ["Re:MASTER"],
            })
        with self.assertRaises(regions.RegionUnavailable):
            api_server._api_chains({"chart_id": ["11007-6"]})
        jp = api_server._api_chains({
            "chart_id": ["11007-6"], "region": ["jp"], "steps": ["10"],
        })
        self.assertEqual(jp["target"]["difficulty_name"], "Re:MASTER")

    def test_region_limited_chain_explains_and_allows_region_switch(self):
        data = api_server._api_chains({
            "chart_id": ["11663-6"], "region": ["cn"], "steps": ["14"],
            "min_level": ["15.0"], "lock_min_level": ["1"],
            "min_gap": ["0.6"], "max_gap": ["0.8"],
        })
        self.assertTrue(data.get("region_limited"))
        self.assertIn("当前仅使用国服谱面", data["reason"])
        self.assertLess(data["actual"]["steps"], 14)
        self.assertEqual(data["region"], "cn")
        self.assertTrue(data["suggested"])

    def test_ability_purple_chains_use_cn_rows(self):
        rec = {
            "title": "raputa[DX]", "difficulty_name": "Master",
            "chart_id": "11662-5", "song_id": "11662", "ach": 100.0,
            "pc": 1, "gain": 1.0, "next": 100.0, "bucket": "b35",
            "inb": False,
        }
        scoped = regions.filter_rows(self.rows, "cn")
        out = ability.purple_chains(
            {"api": {"GetUserMusicApi": []}}, scoped, [rec], evaluation={},
        )
        self.assertEqual(len(out["targets"]), 1)
        self.assertIn("cn", out["targets"][0]["regions"])
        for step in out["targets"][0]["steps"]:
            self.assertIn("cn", step["regions"])

    def test_b50_own_scores_are_not_region_filtered(self):
        raw = {
            "api": {
                "GetUserDataApi": {"userData": {
                    "userName": "tester", "playerRating": 15000,
                    "playerOldRating": 15000, "playerNewRating": 15000,
                }},
                "GetUserRatingApi": {"userRating": {
                    "ratingList": [{
                        "musicId": 10560, "level": 0, "achievement": 100.5,
                    }],
                    "newRatingList": [],
                }},
                "GetUserMusicApi": [],
            },
        }
        out = player.build_b50(raw, self.rows)
        self.assertEqual(len(out["b35"]), 1)
        self.assertEqual(out["b35"][0]["title"], "回レ！雪月花[DX]")
        self.assertEqual(out["b35"][0]["regions"], ["jp"])
        # This is an owned score view, deliberately not CN-filtered.
        self.assertIsNotNone(out["b35"][0]["dx_rating"])


@unittest.skipUnless(DATA_READY and SEGMENTS_READY,
                     "local features + segments data are required")
class RegionBreakdownTest(unittest.TestCase):
    def test_jp_target_breakdown_available_in_jp_mode(self):
        rows = api_server._rows()
        row = next(r for r in rows if str(r.get("chart_id")) == "10560-2")
        root = _chart_root_for(row)
        if not root:
            self.skipTest("chart files are not available")
        with mock.patch.object(paths, "CHART_ROOT", root):
            with self.assertRaises(regions.RegionUnavailable):
                api_server._api_breakdown({"chart_id": ["10560-2"]})
            data = api_server._api_breakdown({
                "chart_id": ["10560-2"], "region": ["jp"],
            })
        self.assertEqual(data["target"]["chart_id"], "10560-2")
        self.assertEqual(data["target"]["regions"], ["jp"])
        self.assertEqual(len(data["segments"]), 8)


if __name__ == "__main__":
    unittest.main()
