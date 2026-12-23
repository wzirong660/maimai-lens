#!/usr/bin/env python3
"""Fail if a tracked file looks like personal player data or a live QR code."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PRIVATE_DIRS = ("data/", "web/data/", "web/covers/")
ALLOWED = {"data/.gitkeep", "data/README.md", "data.example/README.md"}
PUBLIC_DATA_PREFIXES = ("data/arcades/",)
PRIVATE_NAMES = {"b50_credentials.json", "arcade_credential.json", "pc_records.json", "chart_stats.json", "aliases.json"}
PRIVATE_SUFFIXES = {".jsonl", ".qr", ".pem", ".key"}
QR_RE = re.compile(r"SGWCMAID[0-9A-F]{30,}")
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")


def tracked() -> list[str]:
    return subprocess.check_output(["git", "ls-files"], text=True).splitlines()


def is_private(path: str) -> bool:
    if path in ALLOWED or path.startswith("data.example/") or path.startswith("tests/fixtures/"):
        return False
    if path.startswith(PUBLIC_DATA_PREFIXES):
        return False
    if path.startswith(PRIVATE_DIRS) and path not in ("data/.gitkeep", "data/README.md"):
        return True
    p = Path(path)
    if p.name in PRIVATE_NAMES or p.suffix.lower() in PRIVATE_SUFFIXES:
        return True
    if p.name.startswith("portrait") or p.name.startswith("player_raw"):
        return True
    return False


def main() -> int:
    problems: list[str] = []
    for path in tracked():
        if is_private(path):
            problems.append(f"tracked private-looking file: {path}")
            continue
        p = Path(path)
        if p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if QR_RE.search(text):
            problems.append(f"possible SGWCMAID QR code in {path}")
        if PRIVATE_KEY_RE.search(text):
            problems.append(f"private key in {path}")
    if problems:
        print("Private-data audit failed:", file=sys.stderr)
        for x in problems:
            print(f"  {x}", file=sys.stderr)
        return 1
    print(f"Private-data audit passed: {len(tracked())} tracked files checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
