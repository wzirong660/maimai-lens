import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_lens import arcade_sync, concurrency, player


def chart(song_id, difficulty, level, title, version):
    return {
        "song_id": str(song_id),
        "chart_id": "%s-%s" % (song_id, difficulty),
        "title": title,
        "difficulty": difficulty,
        "difficulty_name": {1: "Basic", 2: "Advanced", 3: "Expert", 4: "Master", 5: "Re:MASTER"}[difficulty],
        "level": "%.1f" % level,
        "level_num": level,
        "version": version,
    }


ROWS = [
    chart(1, 4, 14.0, "Alpha[DX]", "maimai DX PRiSM"),
    chart(2, 4, 14.5, "Beta[DX]", "maimai DX CiRCLE"),
    chart(3, 4, 13.0, "Gamma[DX]", "maimai DX PRiSM"),
]

RAW = {
    "user_id": 1,
    "fetched_at": "2026-01-01T00:00:00+00:00",
    "api": {
        "GetUserDataApi": {"userData": {
            "userName": "tester", "playerRating": 300, "playerOldRating": 300,
            "playerNewRating": 0, "highestRating": 300,
        }},
        "GetUserRatingApi": {"userRating": {
            "ratingList": [{"musicId": 1, "level": 3, "romVersion": 10000, "achievement": 990000}],
            "newRatingList": [],
        }},
        "GetUserMusicApi": [
            {"musicId": 1, "level": 3, "playCount": 12, "achievement": 990000,
             "comboStatus": 2, "syncStatus": 3, "deluxscoreMax": 1500, "scoreRank": 10},
        ],
    },
}


class RankTest(unittest.TestCase):
    def test_rate_index(self):
        self.assertEqual(arcade_sync.score_rank_index(100.5), 13)
        self.assertEqual(arcade_sync.score_rank_index(100.0), 12)
        self.assertEqual(arcade_sync.score_rank_index(99.4), 10)
        self.assertEqual(arcade_sync.score_rank_index(90.0), 6)
        self.assertEqual(arcade_sync.score_rank_index(49.9), 0)


class MergeTest(unittest.TestCase):
    def test_preserves_pc_and_adds_new_chart(self):
        work = json.loads(json.dumps(RAW))
        out = arcade_sync.merge_arcade_scores(work, ROWS, [
            {"musicId": 1, "level": 3, "achievement": 1005000, "dx_score": 1800},
            {"musicId": 2, "level": 3, "achievement": 990000, "dx_score": 900},
        ])
        self.assertEqual(out["updated"], 1)
        self.assertEqual(out["added"], 1)
        old = work["api"]["GetUserMusicApi"][0]
        self.assertEqual(old["achievement"], 1005000)
        self.assertEqual(old["playCount"], 12)
        self.assertEqual(old["comboStatus"], 2)
        self.assertEqual(old["scoreRank"], 13)
        new = work["api"]["GetUserMusicApi"][1]
        self.assertEqual(new["musicId"], 2)
        self.assertEqual(new["playCount"], 0)
        self.assertEqual(new["achievement"], 990000)

    def test_never_lowers_a_best_score(self):
        work = json.loads(json.dumps(RAW))
        out = arcade_sync.merge_arcade_scores(work, ROWS, [
            {"musicId": 1, "level": 3, "achievement": 950000, "dx_score": 10},
        ])
        self.assertEqual(out["updated"], 0)
        self.assertEqual(work["api"]["GetUserMusicApi"][0]["achievement"], 990000)


class RatingTest(unittest.TestCase):
    def test_rebuilds_b50_and_rating(self):
        work = json.loads(json.dumps(RAW))
        arcade_sync.merge_arcade_scores(work, ROWS, [
            {"musicId": 1, "level": 3, "achievement": 1005000, "dx_score": 1800},
            {"musicId": 2, "level": 3, "achievement": 990000, "dx_score": 900},
        ])
        rating = arcade_sync.rebuild_rating(work, ROWS)
        self.assertEqual(rating["rating"], 613)  # 315 + 298
        self.assertEqual(rating["rating_b35"], 315)
        self.assertEqual(rating["rating_b15"], 298)
        self.assertEqual(rating["b35"][0]["musicId"], 1)
        self.assertEqual(rating["b15"][0]["musicId"], 2)
        self.assertEqual(work["api"]["GetUserDataApi"]["userData"]["playerRating"], 613)

    def test_tie_break_uses_achievement(self):
        # 13.0 at 100.0% -> 273; 14.0 at 97.0% -> 271 (not a tie). Build two
        # charts with the same rating but different achievements.
        rows = [
            chart(10, 4, 13.5, "A[DX]", "maimai DX PRiSM"),
            chart(11, 4, 14.0, "B[DX]", "maimai DX PRiSM"),
        ]
        raw = {
            "user_id": 2, "api": {
                "GetUserDataApi": {"userData": {}},
                "GetUserRatingApi": {"userRating": {"ratingList": [], "newRatingList": []}},
                "GetUserMusicApi": [
                    {"musicId": 10, "level": 3, "achievement": 1007777},
                    {"musicId": 11, "level": 3, "achievement": 992999},
                ],
            },
        }
        rating = arcade_sync.rebuild_rating(raw, rows)
        # both are 303; official tie-break prefers the higher achievement
        self.assertEqual(rating["b35"][0]["musicId"], 10)


class CredentialTest(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = arcade_sync.save_credential("u1", "encrypted-id", tmp)
            self.assertTrue(path.exists())
            self.assertEqual(arcade_sync.load_credential("u1", tmp), "encrypted-id")
            self.assertTrue(arcade_sync.has_credential("u1", tmp))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class RefreshTest(unittest.TestCase):
    def test_refresh_updates_raw_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            player_dir = root / "players" / "1"
            player_dir.mkdir(parents=True)
            (player_dir / "raw.json").write_text(
                json.dumps(RAW, ensure_ascii=False), encoding="utf-8")
            arcade_sync.save_credential("1", "encrypted-id", tmp)

            async def fake_scores(credential):
                self.assertEqual(credential, "encrypted-id")
                return [
                    {"musicId": 1, "level": 3, "achievement": 1005000, "dx_score": 1800},
                    {"musicId": 2, "level": 3, "achievement": 990000, "dx_score": 900},
                ]

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "_fetch_scores", fake_scores):
                result = arcade_sync.refresh_player_sync("1", tmp, rows=ROWS)

            self.assertEqual(result["rating"], 613)
            raw = json.loads((player_dir / "raw.json").read_text(encoding="utf-8"))
            self.assertEqual(raw["data_meta"]["source"], "arcade_auto")
            self.assertTrue(raw["data_meta"]["pc_stale"])
            self.assertEqual(raw["data_meta"]["full_scan_at"], RAW["fetched_at"])
            self.assertEqual(raw["api"]["GetUserMusicApi"][0]["playCount"], 12)
            self.assertEqual(raw["api"]["GetUserMusicApi"][0]["achievement"], 1005000)

    def test_requires_credential(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(arcade_sync.ArcadeSyncError):
                arcade_sync.refresh_player_sync("nobody", tmp, rows=ROWS)


class QrSaveTest(unittest.TestCase):
    def test_full_scan_metadata_does_not_create_credential(self):
        from maimai_lens import qr_extract
        with tempfile.TemporaryDirectory() as tmp:
            result = {
                "user_id": 42,
                "fetched_at": "2026-01-02T03:04:05+00:00",
                "api": {"GetUserPortraitApi": {"userPortraitList": []}},
            }
            raw_path, portraits = qr_extract.save_raw(result, tmp)
            self.assertEqual(portraits, [])
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
            self.assertNotIn("_arcade_credential", raw)
            self.assertEqual(raw["data_meta"]["source"], "full_scan")
            self.assertFalse(raw["data_meta"]["pc_stale"])
            self.assertEqual(raw["data_meta"]["full_scan_at"], "2026-01-02T03:04:05+00:00")
            self.assertFalse(arcade_sync.credential_path("42", tmp).exists())

class RefreshAllTest(unittest.TestCase):
    def test_only_stale_players_are_refreshed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for uid, stamp in (("1", "2000-01-01T00:00:00+00:00"), ("2", "2999-01-01T00:00:00+00:00")):
                d = root / "players" / uid
                d.mkdir(parents=True)
                raw = json.loads(json.dumps(RAW))
                raw["user_id"] = int(uid)
                raw["data_meta"] = {"last_updated_at": stamp}
                (d / "raw.json").write_text(json.dumps(raw), encoding="utf-8")
                arcade_sync.save_credential(uid, "encrypted-id", tmp)
            seen = []
            def fake_refresh(uid, data_dir=None, rows=None):
                seen.append(uid)
                return {"rating": 0}
            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "refresh_player_sync", fake_refresh):
                results = arcade_sync.refresh_all(tmp, rows=ROWS, min_interval_seconds=3600)
            self.assertEqual(seen, ["1"])
            self.assertEqual([r["uid"] for r in results], ["1"])


class EnableCredentialTest(unittest.TestCase):
    QR = "SGWCMAID" + "Q" * 64

    def _raw_file(self, root, raw=None):
        player_dir = root / "players" / "1"
        player_dir.mkdir(parents=True)
        payload = json.loads(json.dumps(raw or RAW))
        (player_dir / "raw.json").write_text(json.dumps(payload), encoding="utf-8")
        return player_dir / "raw.json"

    def test_success_validates_then_saves_private_credential_without_qr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_file = self._raw_file(root)
            before = raw_file.read_bytes()

            async def fake_capture(_qr):
                return "encrypted-id"

            async def fake_scores(credential):
                self.assertEqual(credential, "encrypted-id")
                return [{"musicId": 1, "level": 3, "achievement": 1005000}]

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "capture_credential", fake_capture), \
                 mock.patch.object(arcade_sync, "_fetch_scores", fake_scores):
                result = asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            self.assertTrue(result["ok"])
            self.assertTrue(result["credential_saved"])
            self.assertEqual(result["validation"]["common_scores"], 1)
            self.assertTrue(result["validation"]["ok"])
            self.assertNotIn(self.QR, json.dumps(result, ensure_ascii=False))
            self.assertEqual(arcade_sync.load_credential("1", tmp), "encrypted-id")
            path = arcade_sync.credential_path("1", tmp)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(self.QR, path.read_text(encoding="utf-8"))
            self.assertEqual(raw_file.read_bytes(), before)

    def test_mismatch_rejects_without_saving_or_changing_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_file = self._raw_file(root)
            before = raw_file.read_bytes()
            arcade_sync.save_credential("1", "old-id", tmp)

            async def fake_capture(_qr):
                return "wrong-account-id"

            async def fake_scores(_credential):
                return [{"musicId": 2, "level": 3, "achievement": 950000}]

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "capture_credential", fake_capture), \
                 mock.patch.object(arcade_sync, "_fetch_scores", fake_scores):
                with self.assertRaises(arcade_sync.ArcadeSyncError) as raised:
                    asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            self.assertIn("不一致", str(raised.exception))
            self.assertIn("未保存凭据", str(raised.exception))
            self.assertEqual(raw_file.read_bytes(), before)
            self.assertEqual(arcade_sync.load_credential("1", tmp), "old-id")

    def test_capture_failure_does_not_touch_existing_credential(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._raw_file(root)
            arcade_sync.save_credential("1", "old-id", tmp)
            async def fail(_qr):
                raise arcade_sync.ArcadeSyncError("凭据捕获失败：AimeServerError")

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "capture_credential", fail):
                with self.assertRaises(arcade_sync.ArcadeSyncError) as raised:
                    asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            self.assertIn("AimeServerError", str(raised.exception))
            self.assertEqual(arcade_sync.load_credential("1", tmp), "old-id")

    def test_component_missing_and_empty_scores_fail_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._raw_file(root)
            with mock.patch.object(arcade_sync, "available", return_value=False):
                with self.assertRaises(arcade_sync.ArcadeSyncError):
                    asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            async def fake_capture(_qr):
                return "encrypted-id"
            async def no_scores(_credential):
                return []
            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "capture_credential", fake_capture), \
                 mock.patch.object(arcade_sync, "_fetch_scores", no_scores):
                with self.assertRaises(arcade_sync.ArcadeSyncError) as raised:
                    asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            self.assertIn("没有返回成绩", str(raised.exception))

    def test_extra_candidate_scores_are_allowed_for_same_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._raw_file(root)
            async def fake_capture(_qr):
                return "encrypted-id"
            async def fake_scores(_credential):
                return [
                    {"musicId": 1, "level": 3, "achievement": 1005000},
                    {"musicId": 2, "level": 3, "achievement": 990000},
                ]
            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "capture_credential", fake_capture), \
                 mock.patch.object(arcade_sync, "_fetch_scores", fake_scores):
                result = asyncio.run(arcade_sync.enable_credential("1", self.QR, tmp))
            self.assertTrue(result["validation"]["overlap_ratio"] == 1.0)
            self.assertTrue(result["credential_saved"])

    def test_sync_wrapper_respects_player_lock(self):
        uid = "enable-busy"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._raw_file(root, raw={**RAW, "user_id": 777})
            with concurrency.player_lock(uid):
                with self.assertRaises(concurrency.PlayerBusyError):
                    arcade_sync.enable_credential_sync(uid, self.QR, tmp, wait=False)


class RefreshFailureStateTest(unittest.TestCase):
    def test_failure_keeps_raw_and_records_state_then_success_clears(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            player_dir = root / "players" / "1"
            player_dir.mkdir(parents=True)
            raw_path = player_dir / "raw.json"
            raw_path.write_text(json.dumps(RAW, ensure_ascii=False), encoding="utf-8")
            original = raw_path.read_bytes()
            arcade_sync.save_credential("1", "encrypted-id", tmp)

            async def fail(_credential):
                raise RuntimeError("network")

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "_fetch_scores", fail):
                with self.assertRaises(arcade_sync.ArcadeSyncError) as raised:
                    arcade_sync.refresh_player_sync("1", tmp, rows=ROWS)
            self.assertIn("自动更新失效，请重新启用自动更新", str(raised.exception))
            self.assertEqual(raw_path.read_bytes(), original)
            state_path = arcade_sync.refresh_state_path("1", tmp)
            self.assertTrue(state_path.exists())
            self.assertEqual(state_path.stat().st_mode & 0o777, 0o600)
            state = arcade_sync.load_refresh_state("1", tmp)
            self.assertIn("RuntimeError", state.get("last_error", ""))
            self.assertTrue(arcade_sync.has_credential("1", tmp))

            async def ok(_credential):
                return [
                    {"musicId": 1, "level": 3, "achievement": 1005000, "dx_score": 1800},
                    {"musicId": 2, "level": 3, "achievement": 990000, "dx_score": 900},
                ]

            with mock.patch.object(arcade_sync, "available", return_value=True), \
                 mock.patch.object(arcade_sync, "_fetch_scores", ok):
                result = arcade_sync.refresh_player_sync("1", tmp, rows=ROWS)
            self.assertTrue(result["ok"])
            self.assertFalse(state_path.exists())
            self.assertEqual(
                json.loads(raw_path.read_text(encoding="utf-8"))["data_meta"]["source"],
                "arcade_auto",
            )


if __name__ == "__main__":
    unittest.main()
