"""Default data locations.

Everything is overridable through environment variables so that the repository
itself never has to contain game data or personal scores:

    MAIMAI_LENS_DATA     directory with features.jsonl / charts.json / aliases.json / pc_records.json
    MAIMAI_LENS_CHARTS   root used to resolve the ``path`` field of features.jsonl
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MAIMAI_LENS_DATA", REPO_ROOT / "data")).expanduser()
CHART_ROOT = Path(os.environ.get("MAIMAI_LENS_CHARTS", REPO_ROOT)).expanduser()

FEATURES_PATH = DATA_DIR / "features.jsonl"
REGIONS_JSON = DATA_DIR / "regions.json"
CHARTS_JSON = DATA_DIR / "charts.json"
ALIASES_JSON = DATA_DIR / "aliases.json"
PC_RECORDS = DATA_DIR / "pc_records.json"
NORMALIZATION_JSON = DATA_DIR / "normalization.json"
