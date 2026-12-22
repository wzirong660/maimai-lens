#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the segment-vector index used by the multi-chain path page.

Requires the simai chart files referenced by ``features.jsonl`` (set
``MAIMAI_LENS_CHARTS`` to their root if it is not the repository root).  The
output contains chart features only and no player data.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from maimai_lens import chain, multichain  # noqa: E402
from maimai_lens.paths import DATA_DIR  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Build segment index for multi-chain paths")
    parser.add_argument("--out", default=str(DATA_DIR / multichain.SEGMENT_INDEX_NAME))
    parser.add_argument("--segments", type=int, default=multichain.NSEG)
    args = parser.parse_args()
    rows = chain.load_rows()
    print("segmenting %d chart rows..." % len(rows), flush=True)
    stats = multichain.build_segment_index(rows, Path(args.out), nseg=args.segments)
    print("wrote %s: %d charts, %d skipped" % (args.out, stats["charts"], stats["skipped"]))
    for err in stats.get("errors", []):
        print("  %s: %s" % (err["chart_id"], err["error"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
