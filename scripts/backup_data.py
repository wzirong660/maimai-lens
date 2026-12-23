#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create a private backup of players/, sessions.json and national_ranks.json."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from maimai_lens import backup, paths  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=paths.DATA_DIR)
    parser.add_argument("--out", type=Path, default=None,
                        help="archive path (default data/backups/maimai-lens-backup-*.tar.gz)")
    args = parser.parse_args()
    target = backup.create_backup(args.data_dir, args.out)
    mode = target.stat().st_mode & 0o777
    print("backup:", target)
    print("mode:", oct(mode))
    print("note: archive is private but NOT encrypted; protect it like raw.json")


if __name__ == "__main__":
    main()
