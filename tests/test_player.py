import unittest

from maimai_lens import player


ROWS = [
    {"song_id": "10001", "difficulty": 4, "title": "Test Song[DX]", "level": "14.0",
     "level_num": 14.0, "difficulty_name": "Master",
     "level_index": 3, "vector": [], "fine_tags": {}},
    {"song_id": "10002", "difficulty": 5, "title": "Expert Song", "level": "13.7",
     "level_num": 13.7, "difficulty_name": "Re:MASTER", "level_index": 4,
     "vector": [], "fine_tags": {}},
]

RAW = {
    "user_id": 1,
    "api": {
        "GetUserDataApi": {"userData": {
            "userName": "tester", "playerRating": 1000, "playerOldRating": 600,
            "playerNewRating": 400, "courseRank": 3, "playCount": 10,
        }},
        "GetUserRatingApi": {"userRating": {
            "ratingList": [
                {"musicId": 10001, "level": 3, "achievement": 1005000, "romVersion": 1},
            ],
            "newRatingList": [
                {"musicId": 10002, "level": 4, "achievement": 995000, "romVersion": 1},
            ],
        }},
        "GetUserMusicApi": [
            {"musicId": 10001, "level": 3, "playCount": 7, "achievement": 1005000,
             "comboStatus": 3, "syncStatus": 5, "deluxscoreMax": 2500, "scoreRank": 13},
            {"musicId": 10002, "level": 4, "playCount": 3, "achievement": 995000,
             "comboStatus": 0, "syncStatus": 0, "deluxscoreMax": 2000, "scoreRank": 11},
        ],
    },
}


class PlayerTest(unittest.TestCase):
    def test_rating_bounds(self):
        self.assertEqual(player.single_rating(100.5, 14.0), 315)
        self.assertEqual(player.single_rating(99.5, 13.0), 272)

    def test_b50_entries(self):
        out = player.build_b50(RAW, ROWS)
        self.assertEqual(out["rating"], 1000)
        self.assertEqual(out["rating_b35"], 600)
        self.assertEqual(len(out["b35"]), 1)
        self.assertEqual(len(out["b15"]), 1)
        master = out["b35"][0]
        self.assertEqual(master["title"], "Test Song[DX]")
        self.assertEqual(master["level_index"], "Master")
        self.assertEqual(master["type"], "DX")
        self.assertEqual(master["dx_rating"], 315)
        self.assertEqual(master["rate"], "SSS+")
        self.assertEqual(master["fc"], "AP")
        self.assertEqual(master["fs"], "SYNC")
        self.assertEqual(master["play_count"], 7)
        remaster = out["b15"][0]
        self.assertEqual(remaster["title"], "Expert Song")
        self.assertEqual(remaster["type"], "STANDARD")
        self.assertEqual(remaster["level_index"], "Re:Master")
        self.assertEqual(remaster["dx_rating"], player.single_rating(99.5, 13.7))

    def test_profile_scores(self):
        prof = player.build_profile(RAW, ROWS)
        self.assertEqual(prof["score_count"], 2)
        self.assertEqual(prof["total_pc"], 10)
        self.assertEqual(prof["user"]["name"], "tester")


if __name__ == "__main__":
    unittest.main()
