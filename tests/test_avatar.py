# -*- coding: utf-8 -*-
import json
import tempfile
import unittest
from pathlib import Path

from maimai_lens import avatar


class AvatarPrivacyTest(unittest.TestCase):
    def test_scrub_and_remove_real_portrait(self):
        with tempfile.TemporaryDirectory() as td:
            player_dir = Path(td) / "players" / "11753521"
            player_dir.mkdir(parents=True)
            raw = {
                "api": {
                    "GetUserPreviewApi": {"iconId": 555703},
                    "GetUserPortraitApi": {"userPortraitList": [{"divData": "REALPHOTO"}]},
                },
                "payload_used": {"GetUserPortraitApi": "plain"},
                "errors": {"GetUserPortraitApi": "x"},
            }
            (player_dir / "portrait.jpg").write_bytes(b"real-photo")
            (player_dir / "portrait_1.jpg").write_bytes(b"real-photo-2")
            self.assertEqual(avatar.icon_id_from_raw(raw), "555703")
            avatar.scrub_raw(raw)
            self.assertNotIn("GetUserPortraitApi", raw["api"])
            self.assertNotIn("GetUserPortraitApi", raw["payload_used"])
            self.assertNotIn("GetUserPortraitApi", raw["errors"])
            self.assertEqual(avatar.remove_portraits(player_dir), 2)
            self.assertEqual(list(player_dir.glob("portrait*")), [])
            self.assertIsNone(avatar.avatar_path("11753521", td))

    def test_game_icon_is_used_and_not_portrait(self):
        with tempfile.TemporaryDirectory() as td:
            player_dir = Path(td) / "players" / "11753521"
            player_dir.mkdir(parents=True)
            (player_dir / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
            (player_dir / "portrait.jpg").write_bytes(b"real-photo")
            avatar.remove_portraits(player_dir)
            self.assertEqual(avatar.avatar_path("11753521", td), player_dir / "icon.png")
            self.assertFalse((player_dir / "portrait.jpg").exists())


if __name__ == "__main__":
    unittest.main()
