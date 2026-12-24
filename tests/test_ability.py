import unittest

from maimai_lens import ability
from maimai_lens import player


def chart(song_id, difficulty, level, title, version, tags, chart_id=None):
    return {
        "song_id": str(song_id),
        "chart_id": chart_id or ("%s-%d" % (song_id, difficulty)),
        "title": title,
        "difficulty": difficulty,
        "difficulty_name": {1: "Basic", 2: "Advanced", 3: "Expert", 4: "Master", 5: "Re:MASTER"}[difficulty],
        "level": "%.1f" % level,
        "level_num": level,
        "version": version,
        "fine_tags": tags,
        "vector": [0.5] * 45,
        "active_tags": list(tags),
        "top_fine_tags": list(tags),
        "coarse_class": "综合型",
        "notes_per_sec": 6.0,
        "peak_density_2s": 12,
        "bpm_max": 150,
        "bpm_changes": 0,
    }


ROWS = [
    chart(1, 4, 14.0, "Alpha[DX]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 0.8, "峰值密度": 0.4}),
    chart(2, 4, 13.5, "Beta[SD]", "maimai DX CiRCLE", {"变速": 0.9, "长滑": 0.6, "长条耐力": 0.5}),
    chart(3, 4, 13.0, "Gamma[DX]", "maimai DX PRiSM", {"单交互": 0.7, "蛇形滑": 0.5}),
]


class AbilitySummaryTest(unittest.TestCase):
    def test_tag_and_group_residuals(self):
        stats = {
            "1": [None, None, None, {"avg": 99.0}],
            "2": [None, None, None, {"avg": 99.5}],
            "3": [None, None, None, {"avg": 98.0}],
        }
        records = [
            {"song_id": "1", "difficulty": 4, "achievement": 98.0, "play_count": 1, "chart": ROWS[0]},
            {"song_id": "2", "difficulty": 4, "achievement": 100.0, "play_count": 1, "chart": ROWS[1]},
            {"song_id": "3", "difficulty": 4, "achievement": 99.0, "play_count": 1, "chart": ROWS[2]},
        ]
        summary = ability.ability_summary(records, stats, min_weight=0)
        tags = {item["tag"]: item["res"] for item in summary["tags"]}
        self.assertAlmostEqual(tags["变速"], (-1.0 * 1.0 + 0.5 * 0.9) / 1.9, places=3)
        self.assertAlmostEqual(tags["纵连"], -1.0, places=3)
        self.assertAlmostEqual(tags["长滑"], 0.5, places=3)
        self.assertEqual(summary["matched"], 3)
        self.assertIn("交互", summary["groups"])
        self.assertAlmostEqual(summary["groups"]["交互"], 1.0, places=3)
        self.assertAlmostEqual(summary["groups"]["节奏"], (-1.0 + 0.5 * 0.9) / 1.9, places=3)
        # 体能 is folded into 耐力, whose tags are the poster's stamina set.
        self.assertNotIn("体能", summary["groups"])
        self.assertAlmostEqual(summary["groups"]["耐力"], (0.4 * -1.0 + 0.5 * 0.5) / 0.9, places=3)

    def test_tag_residual_table_uses_relative_residual_and_samples(self):
        stats = {
            "1": [None, None, None, {"avg": 100.0}],
            "2": [None, None, None, {"avg": 90.0}],
        }
        records = [
            {"song_id": "1", "difficulty": 4, "achievement": 99.0, "play_count": 1,
             "chart": chart(1, 4, 14.0, "Alpha", "DX", {"变速": 1.0})},
            {"song_id": "2", "difficulty": 4, "achievement": 95.0, "play_count": 1,
             "chart": chart(2, 4, 14.0, "Beta", "DX", {"BPM突变": 1.0})},
        ]
        table = ability.tag_residual_table(records, stats, min_weight=0, min_samples=1)
        rows = {row["tag"]: row for row in table["rows"]}
        self.assertEqual(rows["变速"]["res"], -1.0)
        self.assertEqual(rows["变速"]["avg"], 99.0)
        self.assertEqual(rows["BPM突变"]["res"], 5.0)
        self.assertEqual(rows["BPM突变"]["avg"], 95.0)
        self.assertEqual(rows["BPM突变"]["count"], 1)
        # The lower raw average (BPM突变) is not the weak tag: it is above
        # its own chart reference.  This is the exact failure mode the
        # analysis page used to have.
        self.assertLess(rows["变速"]["res"], 0)
        self.assertGreater(rows["BPM突变"]["res"], 0)
        low = ability.tag_residual_table(records, stats, min_weight=0, min_samples=2)
        self.assertEqual(low["rows"], [])
        self.assertEqual(low["low_sample"], 2)

    def test_display_group_label_keeps_data_key(self):
        self.assertIn("手", ability.ABILITY_GROUPS)
        self.assertNotIn("手序", ability.ABILITY_GROUPS)
        self.assertEqual(ability.group_label("手"), "手序")
        self.assertEqual(ability.group_label("交互"), "交互")
        self.assertIn("耐力", ability.ABILITY_GROUPS)
        self.assertNotIn("体能", ability.ABILITY_GROUPS)

    def test_no_stats_entry_skipped(self):
        summary = ability.ability_summary(
            [{"song_id": "1", "difficulty": 4, "achievement": 99.0, "chart": ROWS[0]}],
            {},
        )
        self.assertEqual(summary["matched"], 0)
        self.assertEqual(summary["tags"], [])


class AbilityReportCoverageTest(unittest.TestCase):
    def _raw(self):
        return {
            "api": {
                "GetUserMusicApi": [
                    {"musicId": 1, "level": 3, "achievement": 995000, "playCount": 1},
                    {"musicId": 2, "level": 3, "achievement": 985000, "playCount": 1},
                    {"musicId": 3, "level": 3, "achievement": 999000, "playCount": 1},
                    {"musicId": 999, "level": 3, "achievement": 990000, "playCount": 1},
                ]
            }
        }

    def test_coverage_fields_separate_feature_and_stats(self):
        stats = {
            "1": [None, None, None, {"avg": 99.0}],
            "3": [None, None, None, {"avg": 99.0}],
            # Song 2 has a feature row but deliberately no population average.
        }
        report = ability.ability_report(self._raw(), ROWS, stats)
        self.assertEqual(report["total_scores"], 4)
        self.assertEqual(report["feature_matched"], 3)
        self.assertEqual(report["stat_matched"], 2)
        self.assertEqual(report["unmatched_chart"], 1)
        self.assertEqual(report["missing_chart_stats"], 1)
        self.assertEqual(report["below_min_ach"], 0)
        self.assertEqual(report["excluded_total"], 2)
        # Compatibility fields stay internally consistent.
        self.assertEqual(report["count"], 3)
        self.assertEqual(report["matched"], 2)
        # The B50 evaluation must not change because of coverage reporting.
        self.assertEqual(report["b50"], ability.b50_evaluation(player.build_b50(self._raw(), ROWS)))

    def test_below_min_ach_is_separate_from_missing_stats(self):
        stats = {
            "1": [None, None, None, {"avg": 99.0}],
            "3": [None, None, None, {"avg": 99.0}],
        }
        report = ability.ability_report(self._raw(), ROWS, stats, min_ach=99.8)
        self.assertEqual(report["stat_matched"], 1)
        self.assertEqual(report["below_min_ach"], 1)
        self.assertEqual(report["missing_chart_stats"], 1)
        self.assertEqual(report["unmatched_chart"], 1)
        self.assertEqual(report["excluded_total"], 3)
        self.assertEqual(report["matched"], report["stat_matched"])


class B50EvaluationTest(unittest.TestCase):
    def test_counts_and_rates(self):
        b50 = {
            "b35": [
                {"title": "A", "level_index": "Master", "level_value": 14.0,
                 "achievements": 100.5, "dx_rating": 315},
                {"title": "B", "level_index": "Master", "level_value": 13.5,
                 "achievements": 100.0, "dx_rating": 300},
            ],
            "b15": [
                {"title": "C", "level_index": "Master", "level_value": 14.5,
                 "achievements": 99.5, "dx_rating": 301},
            ],
        }
        out = ability.b50_evaluation(b50)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["rates"], {"SSS+": 1, "SSS": 1, "SS+": 1})
        self.assertAlmostEqual(out["avg_ds"], 14.0)
        self.assertEqual(out["high_144"], 1)
        self.assertEqual(out["high_145"], 1)
        self.assertAlmostEqual(out["b35_avg_rating"], 307.5)
        self.assertAlmostEqual(out["b15_avg_rating"], 301.0)


class RecommendationTest(unittest.TestCase):
    def test_gain_inside_and_outside_b50(self):
        rows = [
            chart(10, 4, 14.0, "In[DX]", "maimai DX PRiSM", {"变速": 1.0}),
            chart(11, 4, 14.0, "Out[DX]", "maimai DX PRiSM", {"变速": 1.0}),
            chart(12, 4, 14.0, "New[DX]", "maimai DX CiRCLE", {"变速": 1.0}),
            chart(13, 4, 13.0, "Floor[DX]", "maimai DX PRiSM", {"变速": 1.0}),
        ]
        raw = {
            "api": {
                "GetUserRatingApi": {"userRating": {
                    "ratingList": [
                        {"musicId": 10, "level": 3, "achievement": 1005000},
                        {"musicId": 13, "level": 3, "achievement": 995000},
                    ],
                    "newRatingList": [{"musicId": 12, "level": 3, "achievement": 1000000}],
                }},
                "GetUserMusicApi": [
                    {"musicId": 10, "level": 3, "achievement": 1001000, "playCount": 4},
                    {"musicId": 11, "level": 3, "achievement": 1001000, "playCount": 5},
                    {"musicId": 12, "level": 3, "achievement": 1001000, "playCount": 6},
                ],
            }
        }
        records = [
            {"song_id": 10, "difficulty": 4, "achievement": 100.1, "play_count": 4, "chart": rows[0]},
            {"song_id": 11, "difficulty": 4, "achievement": 100.1, "play_count": 5, "chart": rows[1]},
            {"song_id": 12, "difficulty": 4, "achievement": 100.1, "play_count": 6, "chart": rows[2]},
        ]
        recs = ability.rating_recommendations(raw, rows, records)
        by_title = {r["title"]: r for r in recs}
        expected_new = player.single_rating(100.5, 14.0)
        expected_cur = player.single_rating(100.1, 14.0)
        floor = player.single_rating(99.5, 13.0)
        in_row = by_title["In[DX]"]
        self.assertTrue(in_row["inb"])
        self.assertEqual(in_row["bucket"], "b35")
        self.assertEqual(in_row["cur"], expected_cur)
        self.assertEqual(in_row["new"], expected_new)
        self.assertEqual(in_row["gain"], expected_new - expected_cur)
        # Out is in neither official list and must beat the B35 floor.
        out_row = by_title["Out[DX]"]
        self.assertEqual(out_row["bucket"], "b35")
        self.assertFalse(out_row["inb"])
        self.assertEqual(out_row["gain"], expected_new - floor)
        self.assertEqual(by_title["New[DX]"]["bucket"], "b15")
        self.assertTrue(by_title["New[DX]"]["inb"])

    def test_b15_versions_from_list(self):
        rows = [chart(20, 4, 14.0, "X[DX]", "maimai DX CiRCLE PLUS", {"变速": 1.0})]
        raw = {"api": {"GetUserRatingApi": {"userRating": {
            "newRatingList": [{"musicId": 20, "level": 3, "achievement": 1000000}],
        }}}}
        versions = ability.current_b15_versions(raw, rows)
        self.assertIn("maimai DX CiRCLE PLUS", versions)
        self.assertIn("maimai DX CiRCLE", versions)


class PurpleChainTest(unittest.TestCase):
    def test_greedy_chain(self):
        rows = [
            chart(1, 4, 11.0, "Easy[DX]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 1.0}),
            chart(2, 4, 12.0, "Mid[DX]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 1.0}),
            chart(3, 4, 13.0, "Hard[DX]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 1.0}),
            chart(4, 4, 14.0, "Target[DX]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 1.0}),
            chart(5, 5, 13.0, "Utage[宴]", "maimai DX CiRCLE", {"变速": 1.0, "纵连": 1.0}),
        ]
        raw = {"api": {"GetUserMusicApi": [
            {"musicId": 3, "level": 3, "achievement": 990000, "playCount": 2},
            {"musicId": 4, "level": 3, "achievement": 1002000, "playCount": 1},
        ]}}
        recs = [{
            "title": "Target[DX]", "difficulty_name": "Master", "level_num": 14.0,
            "chart_id": "4-4", "song_id": "4", "ach": 100.2, "pc": 1,
            "gain": 13.0, "next": 100.5, "bucket": "b15", "inb": True,
        }]
        out = ability.purple_chains(raw, rows, recs, floor=11.0, max_drop=1.5, max_steps=5)
        self.assertEqual(out["floor"], 11.0)
        self.assertEqual(len(out["targets"]), 1)
        target = out["targets"][0]
        titles = [step["title"] for step in target["steps"]]
        self.assertEqual(titles[-1], "Target[DX]")
        self.assertEqual(titles[0], "Easy[DX]")
        self.assertNotIn("Utage[宴]", titles)
        self.assertEqual(target["steps"][-1]["ach"], 100.2)
        self.assertEqual(target["steps"][-1]["pc"], 1)
        self.assertTrue(target["steps"][-1]["is_target"])
        self.assertIsNone(target["steps"][0]["ach"])
        # Chain bottom is derived from the B50 average when no floor is given.
        eval_ = {"avg_ds": 12.04}
        self.assertEqual(ability.chain_floor_from_b50(eval_), 11.0)


if __name__ == "__main__":
    unittest.main()
