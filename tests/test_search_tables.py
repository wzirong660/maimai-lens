# -*- coding: utf-8 -*-
import unittest

from maimai_lens import b50, chartsearch, player, progress, regions, review


class SearchTablesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = b50.load_features()
        regions.annotate_rows(cls.rows)
        cls.catalog = chartsearch.load_catalog(cls.rows)
        cls.raws = {uid: player.load_raw(uid, "data") for uid in ("11753521", "10667199")}
        cls.progress = {}
        for uid, raw in cls.raws.items():
            cls.progress[uid] = progress.build(cls.rows, raw, catalog=cls.catalog)

    def test_search_counts_and_unknown_gaps(self):
        self.assertEqual(len(self.catalog), 7088)
        self.assertEqual(sum(1 for r in self.catalog if r["kind"] == "missing"), 1)
        self.assertEqual(chartsearch.search(self.catalog)["total"], 5646)
        self.assertEqual(chartsearch.search(self.catalog, artist="igel")["total"], 1)
        self.assertEqual(chartsearch.search(self.catalog, artist="Kai")["total"], 8)
        self.assertEqual(chartsearch.search(self.catalog, charter="譜面-100号")["total"], 89)
        self.assertEqual(chartsearch.search(self.catalog, version="maimai DX PLUS")["total"], 205)
        self.assertEqual(chartsearch.search(self.catalog, category="POPSアニメ")["total"], 471)
        self.assertEqual(chartsearch.search(self.catalog, bpm_min="180", bpm_max="200")["total"], 1693)
        self.assertEqual(chartsearch.search(self.catalog, level_min="14", level_max="14.5")["total"], 206)
        missing = chartsearch.search(self.catalog, q="魔法仕掛け")
        self.assertEqual(missing["total"], 1)
        self.assertEqual(missing["missing"], 1)
        row = missing["items"][0]
        self.assertTrue(row["missing_features"])
        self.assertEqual(row["artist"], "igel")
        self.assertIsNone(row["bpm"])
        self.assertIsNone(row["level_num"])
        self.assertEqual(row["level_labels"], ["5", "8", "12", "14+"])
        # A missing BPM never matches a numeric BPM predicate.
        self.assertEqual(chartsearch.search(self.catalog, q="魔法仕掛け", bpm_min="1")["total"], 0)
        self.assertEqual(chartsearch.search(self.catalog, q="魔法仕掛け", level_min="1")["total"], 0)
        self.assertEqual(chartsearch.search(self.catalog, q="魔法仕掛け", difficulty="Master")["total"], 0)

    def test_completion_coverage_and_fc_consistency(self):
        s117, rows117 = self.progress["11753521"]
        s106, rows106 = self.progress["10667199"]
        self.assertEqual(s117["coverage"]["cn_library"], 5645)
        self.assertEqual(s117["coverage"]["cn_rows"], 5653)
        self.assertEqual(s117["coverage"]["duplicate_chart_ids_ignored"], 8)
        self.assertEqual(s117["coverage"]["raw_scores"], 1613)
        self.assertEqual(s117["coverage"]["complete"], 1552)
        self.assertEqual(s117["coverage"]["incomplete"], 23)
        self.assertEqual(s117["coverage"]["unplayed"], 4070)
        self.assertEqual(s117["coverage"]["utage"], 19)
        self.assertEqual(s117["coverage"]["missing_features"], 1)
        self.assertEqual(s117["coverage"]["other_region"], 16)
        self.assertEqual(s117["coverage"]["unknown_region"], 2)
        self.assertEqual(s106["coverage"]["raw_scores"], 2277)
        self.assertEqual(s106["coverage"]["complete"], 2159)
        self.assertEqual(s106["coverage"]["incomplete"], 11)
        self.assertEqual(s106["coverage"]["unplayed"], 3475)
        self.assertEqual(s106["coverage"]["utage"], 25)
        self.assertEqual(s106["coverage"]["missing_features"], 2)
        self.assertEqual(s106["coverage"]["other_region"], 37)
        self.assertEqual(s106["coverage"]["unknown_region"], 43)
        self.assertEqual(s117["coverage"]["cn_matched"], 1575)
        self.assertEqual(s106["coverage"]["cn_matched"], 2170)
        self.assertEqual(s117["coverage"]["stats_missing"], 79)
        self.assertEqual(s106["coverage"]["stats_missing"], 79)
        self.assertEqual(s117["fc"]["all"], {"FC": 257, "FC+": 123, "AP": 50, "AP+": 11})
        self.assertEqual(s106["fc"]["all"], {"FC": 593, "FC+": 448, "AP": 119, "AP+": 41})
        self.assertEqual(s117["sync"]["all"], {"FS": 9, "FS+": 31, "FDX": 3, "FDX+": 1, "SYNC": 827})
        self.assertEqual(s106["sync"]["all"], {"FS": 49, "FS+": 188, "FDX": 45, "FDX+": 2, "SYNC": 987})
        # The exact same population as review's FC/FS/AP panel.
        for uid in ("11753521", "10667199"):
            rev = review.build_review(self.raws[uid], self.rows, uid=uid, data_dir="data")
            self.assertEqual(rev["combo_distribution"], progress.combo_distribution(
                [s for s in progress.scores.build_scores(self.raws[uid], self.rows)]))
            self.assertEqual(rev["sync_distribution"], progress.sync_distribution(
                [s for s in progress.scores.build_scores(self.raws[uid], self.rows)]))
        self.assertEqual(s117["fc"]["by_status"]["unplayed"]["complete"], 0)
        self.assertEqual(s117["fc"]["by_status"]["unplayed"]["total"], 4070)
        self.assertEqual(s117["fc"]["by_difficulty"]["Master"]["total"], 1382)
        self.assertIn("14", s117["fc"]["by_level"])

    def test_completion_and_constant_tables(self):
        for uid, raw in self.raws.items():
            complete = progress.table(self.rows, raw, status="complete", page_size=5, catalog=self.catalog)
            unplayed = progress.table(self.rows, raw, status="unplayed", page_size=5, catalog=self.catalog)
            all_rows = progress.table(self.rows, raw, status="all", page_size=5, catalog=self.catalog)
            incomplete = progress.table(self.rows, raw, status="incomplete", page_size=5, catalog=self.catalog)
            self.assertEqual(complete["total"], self.progress[uid][0]["coverage"]["complete"])
            self.assertEqual(incomplete["total"], self.progress[uid][0]["coverage"]["incomplete"])
            self.assertEqual(unplayed["total"], self.progress[uid][0]["coverage"]["unplayed"])
            self.assertEqual(all_rows["total"], 5645)
            self.assertTrue(all(r["status"] == "complete" for r in complete["items"]))
            self.assertTrue(all(r["status"] == "unplayed" for r in unplayed["items"]))
            self.assertTrue(all(r["chart_id"] != "12025" for r in all_rows["items"]))
        exact_fc = progress.table(self.rows, self.raws["11753521"], combo="FC", page_size=5,
                                  catalog=self.catalog)
        # 255 CN FC (all-score FC total is 257, including two outside CN).
        self.assertEqual(exact_fc["total"], 255)
        ap = progress.table(self.rows, self.raws["11753521"], status="complete",
                            combo="AP", page_size=5, catalog=self.catalog)
        self.assertEqual(ap["total"], 50)
        sssplus = progress.table(self.rows, self.raws["11753521"], rank="SSS+", page_size=1,
                                 catalog=self.catalog)
        self.assertEqual(sssplus["total"], self.progress["11753521"][0]["ranks"]["sss_plus"]["cn"])


if __name__ == "__main__":
    unittest.main()
