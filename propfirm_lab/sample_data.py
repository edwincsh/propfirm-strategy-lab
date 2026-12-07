"""Synthetic 5-minute NQ / GC bars so the whole pipeline can be exercised without downloading any market data.

This is a seeded random walk with a realistic intraday volatility shape (busy at 08:30 and 09:30 ET, quiet overnight and
at lunch) and volume profile, on the real CME-style session clock (Sunday 18:00 -> Friday 17:00 ET, daily break 17:00-18:00,
DST-aware). It has NO edge by construction: results on it are only meaningful as a plumbing check - pass rates should sit
close to the zero-edge benchmark. It is NOT market data and says nothing about NQ or gold.

    python -m propfirm_lab.sample_data [--start 2013] [--end 2021] [--seed 7]      # writes <data>/clean/{NQ,GC}_5m.parquet
"""
from __future__ import annotations
import argparse
import numpy as np
import pandas as pd
from .paths import CLEAN_DIR, ensure

SPEC = {"NQ": dict(p0=4000.0, tick=0.25, daily_vol=0.0125), "GC": dict(p0=1250.0, tick=0.10, daily_vol=0.0085)}


def _session_index(start: int, end: int) -> pd.DatetimeIndex:
    idx = pd.date_range(f"{start}-01-01", f"{end}-12-31 23:55", freq="5min", tz="America/New_York")
    wd, hr = idx.weekday, idx.hour                       # Mon=0 .. Sun=6
    keep = (hr != 17) & (wd != 5) & ~((wd == 4) & (hr >= 17)) & ~((wd == 6) & (hr < 18))
    return idx[keep]


def _vol_profile(idx: pd.DatetimeIndex) -> np.ndarray:
    h = idx.hour + idx.minute / 60.0
    prof = np.full(len(idx), 0.6)                        # overnight
    prof[(h >= 3) & (h < 8.5)] = 0.8                     # London
    prof[(h >= 8.5) & (h < 9.5)] = 1.8                   # 08:30 data window
    prof[(h >= 9.5) & (h < 10.5)] = 2.6                  # US open
    prof[(h >= 10.5) & (h < 14)] = 1.1
    prof[(h >= 14) & (h < 16)] = 1.3
    prof[(h >= 16) & (h < 17)] = 0.7
    return prof


def make_symbol(sym: str, start: int, end: int, seed: int) -> pd.DataFrame:
    s = SPEC[sym]; rng = np.random.default_rng(seed + (0 if sym == "NQ" else 1000))
    idx = _session_index(start, end); n = len(idx)
    prof = _vol_profile(idx)
    day = (idx + pd.Timedelta(hours=6)).normalize()
    uday, inv = np.unique(day.values, return_inverse=True)
    dvol = np.exp(rng.normal(0, 0.35, len(uday)))        # vol clustering across days (i.i.d. here, so no exploitable persistence)
    sigma = s["daily_vol"] * dvol[inv] * prof / np.sqrt((prof ** 2).sum() / len(uday))
    r = rng.standard_normal(n) * sigma
    close = s["p0"] * np.exp(np.cumsum(r))
    open_ = np.concatenate([[s["p0"]], close[:-1]])
    wiggle = np.abs(rng.standard_normal(n)) * sigma * close * 0.6
    high = np.maximum(open_, close) + wiggle
    low = np.minimum(open_, close) - wiggle
    t = s["tick"]
    rnd = lambda a: np.round(a / t) * t
    o, h, l, c = rnd(open_), rnd(high), rnd(low), rnd(close)
    h = np.maximum.reduce([h, o, c]); l = np.minimum.reduce([l, o, c])
    vol = np.round(np.exp(rng.normal(5.5, 0.6, n)) * prof * 3).clip(min=1)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": vol}, index=idx)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", type=int, default=2013); ap.add_argument("--end", type=int, default=2021)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    ensure(CLEAN_DIR)
    for sym in ("NQ", "GC"):
        df = make_symbol(sym, a.start, a.end, a.seed)
        df.to_parquet(CLEAN_DIR / f"{sym}_5m.parquet")
        print(sym, len(df), df.index.min(), "->", df.index.max(), "(synthetic)")

if __name__ == "__main__":
    main()
