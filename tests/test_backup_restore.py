# -*- coding: utf-8 -*-
"""Backup/restore for raw, sessions and auto-refresh credentials."""
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from maimai_lens import backup


class BackupRestoreTest(unittest.TestCase):
    def _data(self, root):
        players = root / "players" / "123"
        players.mkdir(parents=True)
        (players / "raw.json").write_text('{"user_id":"123"}', encoding="utf-8")
        (players / "raw.json").chmod(0o600)
        (players / "arcade_credential.json").write_text("encrypted", encoding="utf-8")
        (players / "arcade_credential.json").chmod(0o600)
        (root / "sessions.json").write_text(json.dumps({"sid": {"uid": "123"}}), encoding="utf-8")
        (root / "sessions.json").chmod(0o600)
        (root / "national_ranks.json").write_text(json.dumps({"123": 15.2}), encoding="utf-8")

    def test_backup_is_private_and_contains_core_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            self._data(root)
            out = Path(tmp) / "out" / "snapshot.tar.gz"
            path = backup.create_backup(root, out)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with tarfile.open(path, "r:gz") as archive:
                names = set(archive.getnames())
            self.assertIn("players/123/raw.json", names)
            self.assertIn("players/123/arcade_credential.json", names)
            self.assertIn("sessions.json", names)
            self.assertIn("national_ranks.json", names)

    def test_restore_overlays_raw_session_and_credential_into_empty_data_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            self._data(source)
            archive = Path(tmp) / "snapshot.tar.gz"
            backup.create_backup(source, archive)
            target = Path(tmp) / "restored"
            result = backup.restore_backup(archive, target, yes=True)
            self.assertIsNone(result["pre_backup"])
            self.assertEqual((target / "players" / "123" / "raw.json").read_text(), '{"user_id":"123"}')
            self.assertEqual((target / "players" / "123" / "arcade_credential.json").read_text(), "encrypted")
            self.assertEqual((target / "sessions.json").read_text(), json.dumps({"sid": {"uid": "123"}}))
            self.assertEqual((target / "players" / "123" / "raw.json").stat().st_mode & 0o777, 0o600)
            self.assertEqual((target / "sessions.json").stat().st_mode & 0o777, 0o600)

    def test_requires_confirmation_and_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            self._data(root)
            archive = Path(tmp) / "snapshot.tar.gz"
            backup.create_backup(root, archive)
            with self.assertRaises(backup.BackupError):
                backup.restore_backup(archive, root)
            malicious = Path(tmp) / "evil.tar.gz"
            with tarfile.open(malicious, "w:gz") as tar:
                payload = b"x"
                import io
                info = tarfile.TarInfo("../escape")
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            with self.assertRaises(backup.BackupError):
                backup.restore_backup(malicious, root, yes=True)

    def test_backup_refuses_to_write_inside_players(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            self._data(root)
            with self.assertRaises(backup.BackupError):
                backup.create_backup(root, root / "players" / "oops.tar.gz")


if __name__ == "__main__":
    unittest.main()
