# -*- coding: utf-8 -*-
"""Backup and restore the small local player/session data set.

Only files needed to recover bindings and B50/auto-update state are included:
``players/`` (raw, portraits, credentials, auto-refresh state, pending markers),
``sessions.json`` and optional ``national_ranks.json``.  The archive is local
and private (mode 600); it is NOT encrypted, so treat it like raw.json.

The server should be stopped for a consistent restore.  Restore is an overlay:
archived files replace same-named files, but newer player directories not in
the archive are left untouched.  A pre-restore snapshot of current data is
created by default before writing anything.
"""
from __future__ import annotations

import os
import shutil
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from .paths import DATA_DIR

BACKUP_DIRNAME = "backups"
TOP_LEVEL_ALLOWED = ("players", "sessions.json", "national_ranks.json")


class BackupError(RuntimeError):
    """Raised when a backup/restore operation cannot be completed safely."""


def _root(data_dir=None) -> Path:
    return Path(data_dir).expanduser() if data_dir is not None else Path(DATA_DIR)


def default_backup_path(data_dir=None, prefix: str = "maimai-lens-backup") -> Path:
    root = _root(data_dir)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return root / BACKUP_DIRNAME / ("%s-%s.tar.gz" % (prefix, stamp))


def create_backup(data_dir=None, out=None, prefix: str = "maimai-lens-backup") -> Path:
    """Create a private tar.gz snapshot and return its path."""
    root = _root(data_dir)
    if not (root / "players").is_dir() and not (root / "sessions.json").is_file():
        raise BackupError("没有可备份的玩家数据：%s" % root)
    target = Path(out).expanduser() if out is not None else default_backup_path(root, prefix)
    target_resolved = target.resolve()
    for name in TOP_LEVEL_ALLOWED:
        source = (root / name).resolve()
        if target_resolved == source or source in target_resolved.parents:
            raise BackupError("备份文件不能放在被备份的数据目录内：%s" % target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    try:
        with tarfile.open(tmp, "w:gz") as archive:
            for name in TOP_LEVEL_ALLOWED:
                source = root / name
                if source.exists():
                    archive.add(source, arcname=name)
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        os.replace(tmp, target)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return target


def _validate_member(member: tarfile.TarInfo) -> None:
    name = member.name.replace("\\", "/")
    if not name or name.startswith("/") or name.startswith("../") or "/../" in name or name == "..":
        raise BackupError("备份包含不安全路径：%s" % member.name)
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if not parts or parts[0] not in TOP_LEVEL_ALLOWED:
        raise BackupError("备份包含不支持的条目：%s" % member.name)
    if member.issym() or member.islnk() or member.isdev():
        raise BackupError("备份包含链接/设备条目：%s" % member.name)


def _archive_entries(archive_path: Path) -> list[str]:
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            entries = []
            for member in archive.getmembers():
                _validate_member(member)
                entries.append(member.name)
            return entries
    except BackupError:
        raise
    except (OSError, tarfile.TarError) as exc:
        raise BackupError("无法读取备份：%s" % exc) from exc


def restore_backup(archive_path, data_dir=None, *, yes: bool = False,
                   pre_backup: bool = True, dry_run: bool = False) -> dict:
    """Overlay an archive onto data_dir.  Requires ``yes=True`` unless dry_run.

    Returns a small summary.  A snapshot of the current data is made first
    (unless disabled) so an accidental restore can be undone.
    """
    archive_path = Path(archive_path).expanduser()
    root = _root(data_dir)
    entries = _archive_entries(archive_path)
    if not yes and not dry_run:
        raise BackupError("恢复会覆盖当前玩家/会话文件；确认后请传 --yes 或显式 yes=True")
    if not entries:
        raise BackupError("备份是空的")
    if dry_run:
        return {
            "archive": str(archive_path),
            "data_dir": str(root),
            "entries": sorted(set(entries)),
            "files": sum(1 for e in entries if not e.endswith("/")),
        }

    pre_backup_path = None
    if pre_backup:
        try:
            pre_backup_path = create_backup(root, prefix="maimai-lens-pre-restore")
        except BackupError:
            # Restoring into a fresh/near-empty data dir has nothing to save.
            pre_backup_path = None

    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="maimai-lens-restore-") as temp_name:
        temp = Path(temp_name)
        try:
            with tarfile.open(archive_path, "r:gz") as archive:
                archive.extractall(temp, filter="data")
        except (OSError, tarfile.TarError) as exc:
            raise BackupError("解压备份失败：%s" % exc) from exc
        # Overlay only validated top-level entries.  Existing unrelated player
        # directories are intentionally preserved.
        for name in TOP_LEVEL_ALLOWED:
            source = temp / name
            if not source.exists():
                continue
            destination = root / name
            if source.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                for src in source.rglob("*"):
                    if not src.is_file():
                        continue
                    rel = src.relative_to(source)
                    dst = destination / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    if name == "players" and dst.name in (
                        "raw.json", "arcade_credential.json",
                        "auto_refresh_state.json", "pending_logout.json",
                    ):
                        try:
                            dst.chmod(0o600)
                        except OSError:
                            pass
            else:
                if destination.parent == root or destination.is_file():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination)
                    try:
                        destination.chmod(0o600)
                    except OSError:
                        pass
    return {
        "archive": str(archive_path),
        "data_dir": str(root),
        "pre_backup": str(pre_backup_path) if pre_backup_path else None,
        "entries": sorted(set(entries)),
        "files": sum(1 for e in entries if not e.endswith("/")),
    }
