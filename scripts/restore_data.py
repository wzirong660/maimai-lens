#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Restore a backup created by scripts/backup_data.py (overlay of player files).

Stop the local server before restoring.  A pre-restore snapshot is created by
default; pass --no-pre-backup to skip it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from maimai_lens import backup, paths  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--data-dir", type=Path, default=paths.DATA_DIR)
    parser.add_argument("--yes", action="store_true", help="confirm overwrite/overlay")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-pre-backup", action="store_true")
    args = parser.parse_args()
    if not args.yes and not args.dry_run:
        raise SystemExit("恢复会覆盖当前玩家/会话文件；请先停止服务，确认后加 --yes（或先 --dry-run）")
    result = backup.restore_backup(
        args.archive, args.data_dir, yes=args.yes,
        pre_backup=not args.no_pre_backup, dry_run=args.dry_run,
    )
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if not args.dry_run:
        print("restore complete; restart the local server after checking the snapshot")


if __name__ == "__main__":
    main()
