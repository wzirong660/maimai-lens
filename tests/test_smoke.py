import math
import unittest

from maimai_lens import b50
from maimai_lens.taxonomy import VECTOR_NAMES, VECTOR_WEIGHTS


class SmokeTest(unittest.TestCase):
    def test_vector_length(self):
        self.assertEqual(len(VECTOR_NAMES), 45)
        self.assertEqual(len(VECTOR_NAMES), len(VECTOR_WEIGHTS))

    def test_normalize_scores_formats(self):
        raw = [
            {"musicId": 9, "level": 2, "achievement": 862686, "playCount": 3},
            {"id": 9, "level_index": "EXPERT", "achievements": 86.2686, "play_count": 3},
        ]
        out = b50.normalize_scores(raw)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["difficulty"], 3)
        self.assertAlmostEqual(out[0]["achievement"], 86.2686, places=4)
        self.assertEqual(out[0]["play_count"], 3)
        self.assertEqual(out[1]["difficulty"], 3)

    def test_weak_tag_table(self):
        feats = [{"song_id": 1, "difficulty": 4, "level_num": 14.0, "title": "X",
                  "fine_tags": {"纵连": 1.0, "蛇形滑": 1.0}, "vector": [0.0] * 45}]
        recs = [{"song_id": 1, "difficulty": 4, "achievement": 99.0, "play_count": 5, "chart": feats[0]}]
        rows = dict((t, (a, w)) for t, a, w in b50.weak_tag_table(recs, min_weight=0))
        self.assertIn("纵连", rows)
        self.assertAlmostEqual(rows["纵连"][0], 99.0)


if __name__ == "__main__":
    unittest.main()
