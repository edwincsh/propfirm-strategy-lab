"""Where things live. Everything can be redirected with environment variables, so the same code runs on the
real data set, on the synthetic sample (see scripts/quickstart.sh) and inside the tests.

PFL_DATA_DIR     root of the (git-ignored) data folder. Default: <repo>/data
                   raw/    third-party downloads (see data/README.md)
                   clean/  5-minute bars + derived caches written by prep_data / build_grid
                   work/   intermediate pickles written by the search stages
PFL_RESULTS_DIR  where result files are written. Default: <repo>/results
PFL_MP_START     optional multiprocessing start method (fork / spawn / forkserver)
"""
from __future__ import annotations
import multiprocessing as mp
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("PFL_DATA_DIR", REPO_ROOT / "data")).resolve()
RAW_DIR = DATA_DIR / "raw"
CLEAN_DIR = DATA_DIR / "clean"
WORK_DIR = Path(os.environ.get("PFL_WORK_DIR", DATA_DIR / "work")).resolve()
RESULTS_DIR = Path(os.environ.get("PFL_RESULTS_DIR", REPO_ROOT / "results")).resolve()
EVENTS_DIR = REPO_ROOT / "data" / "events"      # CPI / NFP release dates ship with the repo (tiny)


def ensure(*dirs: Path) -> None:
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)


def make_pool(workers: int | None = None, initializer=None, initargs=()):
    """A multiprocessing Pool using the start method from PFL_MP_START (default: platform default)."""
    ctx = mp.get_context(os.environ.get("PFL_MP_START") or None)
    return ctx.Pool(workers or max(1, (os.cpu_count() or 2) - 1), initializer=initializer, initargs=initargs)
