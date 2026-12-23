# -*- coding: utf-8 -*-
import json
import subprocess
import unittest
from pathlib import Path

from maimai_lens import audio

ROOT = Path(__file__).resolve().parent.parent


class AudioPreviewTest(unittest.TestCase):
    def test_cue_id_examples(self):
        self.assertEqual(audio.cue_id_for_row({"song_id": "11662"}), 1662)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11778}), 1778)
        self.assertEqual(audio.cue_id_for_row({"song_id": "11835"}), 1835)
        self.assertEqual(audio.cue_id_for_row({"song_id": 10000}), None)
        self.assertEqual(audio.cue_id_for_row({"song_id": ""}), None)
        self.assertEqual(audio.cue_id_for_row(None), None)
        self.assertEqual(audio.cue_id_for_row({"song_id": 12025, "missing_features": True}), None)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "cueId": 42, "missing_features": True}), None)

    def test_explicit_cue_id_wins(self):
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "cueId": 42}), 42)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "cue_id": "43"}), 43)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "cueid": 44}), 44)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "song": {"cueId": 45}}), 45)
        self.assertEqual(audio.cue_id_for_row({"song_id": 11662, "cueId": 0}), 1662)

    def test_audio_url_is_public_lxns_only(self):
        self.assertEqual(audio.audio_url(1662),
                         "https://assets2.lxns.net/maimai/music/1662.mp3")
        self.assertEqual(audio.audio_url("1835"),
                         "https://assets2.lxns.net/maimai/music/1835.mp3")
        self.assertIsNone(audio.audio_url(0))
        self.assertIsNone(audio.audio_url(-1))
        self.assertIsNone(audio.audio_url("x"))

    def test_charts_have_cue_ids_and_12025_is_not_a_feature_chart(self):
        charts = json.loads((ROOT / "web" / "data" / "charts.json").read_text(encoding="utf-8"))
        by_id = {row["chart_id"]: row for row in charts}
        self.assertEqual(by_id["11662-5"]["cue_id"], 1662)
        self.assertEqual(by_id["11835-4"]["cue_id"], 1835)
        self.assertTrue(all(isinstance(row.get("cue_id"), int) and row["cue_id"] > 0 for row in charts))
        self.assertFalse(any(str(row.get("song_id")) == "12025" for row in charts))

    def test_no_audio_files_are_shipped(self):
        extensions = (".mp3", ".ogg", ".m4a", ".wav", ".flac", ".aac")
        hits = []
        for path in ROOT.rglob("*"):
            if ".git" in path.parts or not path.is_file():
                continue
            if path.suffix.lower() in extensions:
                hits.append(str(path.relative_to(ROOT)))
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
