"""Repository paths. Override the root with NOVELGRAPH_ROOT."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("NOVELGRAPH_ROOT", Path(__file__).resolve().parents[2]))
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
GOLD_DIR = DATA_DIR / "gold"
OUT_DIR = DATA_DIR / "out"
CACHE_DIR = DATA_DIR / "cache"
BENCH_DIR = ROOT / "bench"
