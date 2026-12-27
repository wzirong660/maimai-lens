import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:  # segment chains need the web extra
    np = None

from maimai_lens import multichain


def _row(chart_id, song_id, title, level, difficulty=4):
    return {
        "chart_id": chart_id,
        "song_id": str(song_id),
        "title": title,
        "difficulty": difficulty,
        "difficulty_name": "Master" if difficulty == 4 else "Expert",
        "level": "%.1f" % level,
        "level_num": level,
        "duration": 120.0,
        "coarse_class": "测试型",
        "notes_per_sec": 5.0,
        "peak_density_2s": 20,
        "bpm_max": 180.0,
    }


@unittest.skipIf(np is None, "segment chains need the web extra (numpy)")
class MultiChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx_stairs = multichain.TAG_NAMES.index("上楼梯")
        cls.idx_trill = multichain.TAG_NAMES.index("双交互")
        cls.rows = [
            _row("t-4", 999, "Target[DX]", 14.0),
            _row("a-11", 101, "Stairs 11", 11.0),
            _row("a-12", 102, "Stairs 12", 12.0),
            _row("a-13", 103, "Stairs 13", 13.0),
            _row("b-11", 201, "Trill 11", 11.0),
            _row("b-12", 202, "Trill 12", 12.0),
            _row("b-13", 203, "Trill 13", 13.0),
        ]
        chart_ids = [row["chart_id"] for row in cls.rows]
        vectors = np.zeros((len(chart_ids), 8, len(multichain.TAG_NAMES)), dtype=np.float32)
        nps = np.full((len(chart_ids), 8), 6.0, dtype=np.float32)
        peak = np.full((len(chart_ids), 8), 20.0, dtype=np.float32)
        # target: first four sections are stairs, last four are trills
        vectors[0, :4, cls.idx_stairs] = 1.0
        vectors[0, 4:, cls.idx_trill] = 1.0
        # candidate charts contain one configuration in all sections
        for i in range(1, 4):
            vectors[i, :, cls.idx_stairs] = 1.0
        for i in range(4, 7):
            vectors[i, :, cls.idx_trill] = 1.0
        # deliberately make the highest-level stairs candidate slow overall;
        # the old whole-chart intensity guard would have excluded it.
        for i in (1, 2, 3):
            cls.rows[i]["notes_per_sec"] = 2.0
        cls.index = multichain.SegmentIndex(chart_ids, vectors, nps, peak, 8)

    def test_two_config_chains_both_end_at_target(self):
        target = self.rows[0]
        result = multichain.build_multichain(
            self.rows, target, self.index,
            steps=4, min_level=0, min_gap=0.45, max_gap=1.10,
        )
        self.assertEqual(result["chain_count"], 2)
        self.assertEqual(len(result["chains"]), 2)
        labels = {chain["label"] for chain in result["chains"]}
        self.assertEqual(labels, {"上楼梯", "双交互"})
        for chain in result["chains"]:
            self.assertEqual(chain["steps"], 4)
            self.assertEqual(chain["path"][-1]["chart_id"], "t-4")
            self.assertTrue(chain["path"][-1]["is_target"])
            self.assertEqual(len(chain["path"]), 4)
            self.assertTrue(all(step["match_segment"] for step in chain["path"][:-1]))
            # each chain only uses candidates of its own configuration
            titles = [step["title"] for step in chain["path"][:-1]]
            if chain["label"] == "上楼梯":
                self.assertTrue(all(title.startswith("Stairs") for title in titles))
            else:
                self.assertTrue(all(title.startswith("Trill") for title in titles))

    def test_segment_index_gzip_roundtrip(self):
        fake_segments = [
            (
                float(i), float(i + 1),
                {
                    "fine_tags": {"上楼梯": 1.0},
                    "notes_per_sec": 7.5,
                    "peak_density_2s": 25,
                },
            )
            for i in range(8)
        ]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "segments.jsonl.gz"
            with mock.patch.object(multichain.segment_mod, "segment_target", return_value=fake_segments):
                stats = multichain.build_segment_index([{"chart_id": "only-1"}], out, nseg=8)
            self.assertEqual(stats["charts"], 1)
            index = multichain.load_segment_index(out)
            self.assertIn("only-1", index.chart_pos)
            self.assertEqual(index.vectors.shape, (1, 8, len(multichain.TAG_NAMES)))

    def test_segment_index_best_match_returns_target_segment(self):
        target = self.rows[0]
        pos = self.index.chart_pos["t-4"]
        stairs = self.index.vectors[pos][0]
        sims, segs = self.index.best_matches(stairs)
        self.assertAlmostEqual(float(sims[0]), 1.0, places=4)
        self.assertEqual(int(segs[0]), 0)
        self.assertAlmostEqual(float(sims[1]), 1.0, places=4)


if __name__ == "__main__":
    unittest.main()
