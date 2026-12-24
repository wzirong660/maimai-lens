# -*- coding: utf-8 -*-
import copy
import json
import random
import unittest
from pathlib import Path

from maimai_lens import b50, player, recommend

ROOT = Path(__file__).resolve().parent.parent


class RecommendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = b50.load_features()
        cls.stats = json.loads((ROOT / "data" / "chart_stats.json").read_text(encoding="utf-8"))["charts"]
        cls.raw117 = player.load_raw("11753521", ROOT / "data")
        cls.raw106 = player.load_raw("10667199", ROOT / "data")

    def sample(self, uid, count=20, seed=20261224):
        raw = self.raw117 if uid == "11753521" else self.raw106
        rng = random.Random(seed)
        results = [recommend.recommend(raw, self.rows, self.stats, rng=rng) for _ in range(count)]
        return results, [r["recommendation"] for r in results if r.get("recommendation")]

    def test_20_samples_117_and_106(self):
        for uid, floors in (("11753521", (303, 297)), ("10667199", (303, 294))):
            results, recs = self.sample(uid)
            self.assertEqual(len(recs), 20, uid)
            self.assertEqual(results[0]["pool"]["floors"]["b35"], floors[0])
            self.assertEqual(results[0]["pool"]["floors"]["b15"], floors[1])
            self.assertGreater(results[0]["pool"]["eligible"], 0)
            self.assertGreater(results[0]["pool"]["cn_charts"], 5000)
            self.assertGreater(results[0]["pool"]["played"], 500)
            self.assertGreater(results[0]["pool"]["unplayed"], 100)
            modes = {rec["mode"] for rec in recs}
            self.assertIn("b50", modes)
            self.assertIn("played_out", modes)
            self.assertIn("unplayed", modes)
            self.assertGreater(len({rec["chart_id"] for rec in recs}), 1)
            for rec in recs:
                if rec["mode"] == "unplayed":
                    self.assertTrue(rec["estimated"])
                    self.assertLess(rec["predicted_ach"], 100.5)
                    self.assertGreater(rec["target_rating"], rec["floor"])
                    self.assertGreaterEqual(rec["predicted_rating"], rec["target_rating"])
                    self.assertIn("预估", rec["reason"])
                    self.assertIsNone(rec["current_ach"])
                else:
                    self.assertLess(rec["current_ach"], 100.5)
                    self.assertFalse(rec["estimated"])
                    self.assertGreater(rec["target_rating"], rec["current_rating"])
                if rec["mode"] == "b50":
                    self.assertGreater(rec["target_rating"], rec["current_rating"])
                else:
                    self.assertGreater(rec["target_rating"], rec["floor"])
                self.assertTrue(rec["strong_hits"])
                self.assertIn(rec["bucket"], ("b35", "b15"))
                self.assertTrue(0.0 <= rec["priority"] <= 1.0)
                if rec["mode"] != "b50":
                    self.assertIn("末位", rec["reason"])
            definition = results[0]["definition"]
            self.assertIn("全 CN", definition)
            self.assertIn("B35 末位", definition)
            self.assertIn("B15 末位", definition)
            self.assertIn("≥100.5%", definition)

    def test_117_strong_tags_include_requested_examples(self):
        _, recs = self.sample("11753521")
        tags = [hit["tag"] for rec in recs for hit in rec["strong_hits"]]
        for expected in ("BPM突变", "触摸+滑", "32分"):
            self.assertIn(expected, tags)

    def test_same_seed_is_reproducible(self):
        _, first = self.sample("11753521", count=5, seed=99)
        _, second = self.sample("11753521", count=5, seed=99)
        self.assertEqual([r["chart_id"] for r in first], [r["chart_id"] for r in second])

    def test_empty_when_all_b50_maxed_and_pool_cropped(self):
        raw = copy.deepcopy(self.raw117)
        profile = player.build_b50(raw, self.rows)
        b50_ids = {str(e["chart_id"]) for e in profile["b35"] + profile["b15"] if e.get("chart_id")}
        rating = raw["api"]["GetUserRatingApi"]["userRating"]
        for entry in (rating.get("ratingList") or []) + (rating.get("newRatingList") or []):
            entry["achievement"] = 1005000
        for score in raw["api"]["GetUserMusicApi"]:
            score["achievement"] = 1005000
        cropped = [row for row in self.rows if str(row.get("chart_id")) in b50_ids]
        out = recommend.recommend(raw, cropped, self.stats)
        self.assertTrue(out.get("empty"))
        self.assertIsNone(out.get("recommendation"))
        self.assertEqual(out["pool"]["eligible"], 0)
        self.assertIn("当前没有同时满足强项 + 吃分", out["message"])

    def test_no_b50_is_an_explicit_error(self):
        raw = copy.deepcopy(self.raw117)
        rating = raw["api"]["GetUserRatingApi"]["userRating"]
        rating["ratingList"] = []
        rating["newRatingList"] = []
        with self.assertRaises(recommend.RecommendError) as ctx:
            recommend.recommend(raw, self.rows, self.stats)
        self.assertEqual(ctx.exception.code, "no_b50")


if __name__ == "__main__":
    unittest.main()
