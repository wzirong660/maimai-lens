# -*- coding: utf-8 -*-
"""Tests for the PC review / all-scores feature, history, and HTTP API."""
import http.client
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcade_sync, b50, history, qr_extract, review, scores, player


def feature(song_id, difficulty, name, title, level, level_num, chart_id=None):
    return {
        "song_id": str(song_id),
        "chart_id": chart_id or ("%s-%s" % (song_id, difficulty)),
        "title": title,
        "difficulty": difficulty,
        "difficulty_name": name,
        "level": level,
        "level_num": level_num,
        "version": "test",
    }


ROWS = [
    feature(1, 4, "Master", "Alpha[DX]", "14.0", 14.0, "1-4"),
    feature(2, 4, "Master", "Beta[DX]", "13.0", 13.0, "2-4"),
    feature(100018, 6, "宴", "[協]Love You[宴]", "13", 13.0, "100018-7"),
]

RAW = {
    "user_id": 1,
    "fetched_at": "2026-12-24T00:00:00+00:00",
    "data_meta": {
        "full_scan_at": "2026-12-24T00:00:00+00:00",
        "last_updated_at": "2026-12-24T00:00:00+00:00",
        "source": "full_scan",
        "pc_stale": False,
    },
    "api": {
        "GetUserDataApi": {"userData": {
            "userName": "tester", "playerRating": 15000, "highestRating": 15100,
            "playerOldRating": 10000, "playerNewRating": 5000,
            "courseRank": 10, "classRank": 0, "playCount": 10,
            "totalSync": 100, "totalDeluxscore": 5000,
            "totalAchievement": 1005000,
            "totalBasicAchievement": 0, "totalAdvancedAchievement": 0,
            "totalExpertAchievement": 0, "totalMasterAchievement": 1005000,
            "totalReMasterAchievement": 0,
            "firstPlayDate": "2024-01-01 00:00:00",
            "lastPlayDate": "2026-12-23 22:00:00",
        }},
        "GetUserMusicApi": [
            {"musicId": 1, "level": 3, "playCount": 4, "achievement": 1005000,
             "comboStatus": 3, "syncStatus": 5, "deluxscoreMax": 2000, "scoreRank": 13},
            {"musicId": 100018, "level": 10, "playCount": 5, "achievement": 2000000,
             "comboStatus": 1, "syncStatus": 2, "deluxscoreMax": 3000, "scoreRank": 13},
            {"musicId": 12025, "level": 3, "playCount": 2, "achievement": 990000,
             "comboStatus": 0, "syncStatus": 0, "deluxscoreMax": 1000, "scoreRank": 10},
        ],
        "GetUserActivityApi": {"userActivity": {
            "playList": [
                {"kind": 1, "id": 44, "sortNumber": 1797685097, "param1": 1, "param2": 3, "param3": 144, "param4": 0},
                {"kind": 1, "id": 80, "sortNumber": 1797689693, "param1": 600052, "param2": 0, "param3": 0, "param4": 0},
                {"kind": 1, "id": 10, "sortNumber": 1797689744, "param1": 0, "param2": 0, "param3": 0, "param4": 0},
                {"kind": 1, "id": 25, "sortNumber": 1797769392, "param1": 12025, "param2": 3, "param3": 137, "param4": 0},
            ],
            "musicList": [],
        }},
        "GetUserCourseApi": {"userCourseList": [
            {"courseId": 251004, "isLastClear": True, "bestAchievement": 3720209,
             "bestAchievementDate": "2023-11-05 21:12:43", "playCount": 1,
             "lastPlayDate": "2023-11-05 21:12:43", "bestDeluxscore": 3459},
            {"courseId": 251101, "isLastClear": False, "bestAchievement": 4009971,
             "bestAchievementDate": "2024-04-13 16:38:21", "playCount": 1,
             "lastPlayDate": "2024-04-13 16:38:21", "bestDeluxscore": 5111},
        ]},
        "GetUserFavoriteItemApi": {"1": {"userFavoriteItemList": [{"orderId": 1, "id": 1}]}, "2": {"userFavoriteItemList": [{"orderId": 1, "id": 99}]}},
        "GetUserRecommendRateMusicApi": {"userRecommendRateMusicIdList": [
            {"musicId": 2, "level": 3, "averageAchievement": 1005000},
        ]},
    },
}


class SnapshotTest(unittest.TestCase):
    def test_full_bind_and_refresh_append_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = json.loads(json.dumps(RAW))
            raw_path, _ = qr_extract.save_raw(result, tmp)
            self.assertTrue(raw_path.exists())
            self.assertEqual(len(history.load_history(1, tmp)), 1)
            first = history.load_history(1, tmp)[0]
            self.assertEqual(first["total_pc"], 11)
            self.assertEqual(first["score_count"], 3)
            self.assertEqual(first["source"], "full_scan")
            self.assertEqual(history.history_path(1, tmp).stat().st_mode & 0o777, 0o600)

            arcade_sync.save_credential(1, "credential", tmp)
            async_scores = mock.AsyncMock(return_value=[
                {"musicId": 1, "level": 3, "achievement": 1006000, "dx_score": 2100},
            ])
            with mock.patch.object(arcade_sync, "available", return_value=True), \
                    mock.patch.object(arcade_sync, "_fetch_scores", async_scores):
                out = arcade_sync.refresh_player_sync(1, tmp, rows=ROWS)
            self.assertTrue(out["ok"])
            entries = history.load_history(1, tmp)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[1]["source"], "arcade_auto")

    def test_no_history_until_a_bind_or_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(history.load_history(1, tmp), [])

    def test_review_history_lists_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            history.record_snapshot(1, RAW, tmp)
            out = review.build_review(RAW, ROWS, uid=1, data_dir=tmp)
            self.assertEqual(out["history_count"], 1)
            self.assertEqual(out["history"][0]["rating"], 15000)


class ScoreViewTest(unittest.TestCase):
    def test_all_scores_include_utage_and_keep_missing_explicit(self):
        entries = scores.build_scores(RAW, ROWS)
        self.assertEqual(len(entries), 3)
        self.assertEqual(sum(1 for row in entries if row["is_utage"]), 1)
        utage = [row for row in entries if row["is_utage"]][0]
        self.assertEqual(utage["title"], "[協]Love You[宴]")
        self.assertIsNone(utage["rating"])
        missing = [row for row in entries if not row["featured"]][0]
        self.assertEqual(missing["title"], "魔法仕掛けのファンタジア")
        self.assertIsNone(missing["chart_id"])
        self.assertEqual(scores.totals(entries)["total_pc"], 11)

    def test_review_filters_activity_and_maps_courses(self):
        out = review.build_review(RAW, ROWS, uid=1)
        self.assertEqual(out["summary"]["score_count"], 3)
        self.assertEqual(out["summary"]["course_rank_name"], "十段")
        self.assertEqual(out["summary"]["total_pc"], 11)
        self.assertEqual([a["title"] for a in out["activities"]], ["魔法仕掛けのファンタジア", "Alpha[DX]"])
        self.assertEqual(out["activity_meta"]["source_count"], 4)
        self.assertEqual(out["activity_meta"]["filtered_count"], 2)
        self.assertEqual(out["activity_meta"]["returned_count"], 2)
        self.assertEqual(out["activities"][0]["time_text"], "2026-12-20 20:23:12")
        self.assertEqual(out["courses"][0]["course_name"], "课程记录 #251101")
        self.assertEqual(out["courses"][1]["course_name"], "四段")
        self.assertEqual(out["favorite_meta"], {"song_count": 1, "item_count": 1})
        self.assertEqual(out["recommendations"][0]["title"], "Beta[DX]")
        self.assertEqual(out["top_played"][0]["title"], "[協]Love You[宴]")
        self.assertEqual(out["activity_meta"]["note"].count("不是每一局成绩"), 1)


class ReviewHttpTest(unittest.TestCase):
    UID = "777"
    SID = "test-review-sid"

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "web" / "api_server.py"
        spec = importlib.util.spec_from_file_location("lens_api_server_review_tests", path)
        cls.api_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.api_server)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        player_dir = self.root / "players" / self.UID
        player_dir.mkdir(parents=True)
        raw = json.loads(json.dumps(RAW))
        raw["user_id"] = int(self.UID)
        (player_dir / "raw.json").write_text(json.dumps(raw), encoding="utf-8")
        (self.root / "sessions.json").write_text(
            json.dumps({self.SID: {"uid": self.UID}}), encoding="utf-8")
        self.patches = [
            mock.patch.object(self.api_server, "DATA_DIR", self.root),
            mock.patch.object(self.api_server, "PLAYERS_DIR", self.root / "players"),
            mock.patch.object(self.api_server, "SESSIONS_PATH", self.root / "sessions.json"),
            mock.patch.object(self.api_server, "INVITE_CODE", ""),
            mock.patch.object(self.api_server, "_rows", lambda: ROWS),
            mock.patch.object(self.api_server, "RATE_LIMIT_ENABLED", True),
        ]
        for patch in self.patches:
            patch.start()
        self.api_server.reset_rate_limits()
        self.server = self.api_server.LensHTTPServer(("127.0.0.1", 0), self.api_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        for patch in reversed(self.patches):
            patch.stop()
        self.api_server.reset_rate_limits()
        self.tmp.cleanup()

    def _get(self, path, cookie=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {}
        if cookie:
            headers["Cookie"] = "ml_sid=" + self.SID
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw or b"{}")
        finally:
            conn.close()

    def test_requires_session(self):
        status, body = self._get("/api/scores", cookie=False)
        self.assertEqual(status, 404, body)
        status, body = self._get("/api/review", cookie=False)
        self.assertEqual(status, 404, body)

    def test_scores_and_review_use_only_session_uid(self):
        status, body = self._get("/api/scores?uid=999")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["user_id"], self.UID)
        self.assertEqual(body["score_count"], 3)
        self.assertEqual(body["total_pc"], 11)
        status, review_body = self._get("/api/review?uid=999")
        self.assertEqual(status, 200, review_body)
        self.assertEqual(review_body["user_id"], self.UID)
        self.assertEqual(review_body["summary"]["course_rank_name"], "十段")
        self.assertEqual(review_body["activities"][0]["title"], "魔法仕掛けのファンタジア")
        self.assertEqual(review_body["activities"][1]["title"], "Alpha[DX]")


if __name__ == "__main__":
    unittest.main()
