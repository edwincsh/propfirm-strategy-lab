"""Build clean 5-minute bars (America/New_York) for NQ and GC from raw 1-minute data.

Default sources, in priority order (a later source only fills dates after the earlier one ends). All three are third-party,
NOT redistributed in this repo - see data/README.md for links, licence notes and `scripts/fetch_data.sh`:
  1. TamaraKGreen/nq-futures-stats-research (GitHub): 1-min NQ 2010-06 -> 2026-11-24, GC 2013-07 -> 2026-07-31
       expects  <data>/raw/nqrepo/research/data/futures_1min_15y.parquet  (built by that repo's build_15y.py)
  2. Hugging Face syncster-data/historical-market-data futures/1m: GC to 2026-10-08
       expects  <data>/raw/hf_GC.parquet
  3. yfinance NQ=F / GC=F 5-minute bars (only the last ~60 days exist at any time, so this tail is not reproducible later)
       expects  <data>/raw/{NQ,GC}_5m.csv   (optional)

Bring your own data instead:  python -m propfirm_lab.prep_data --csv NQ=path/to/nq_1min.csv --csv GC=path/to/gc_1min.csv
CSV columns: ts,open,high,low,close,volume  (ts parseable by pandas; naive timestamps are treated as UTC).
Output: <data>/clean/{SYM}_5m.parquet
"""
from __future__ import annotations
import argparse
import pandas as pd
from .paths import CLEAN_DIR, RAW_DIR, ensure

OHLCV = ["open", "high", "low", "close", "volume"]

def to5(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_index()
    return df.resample("5min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()

def from_csv(path: str) -> pd.DataFrame:
    d = pd.read_csv(path)
    d.columns = [c.lower() for c in d.columns]
    ts = pd.to_datetime(d["ts"], utc=True).dt.tz_convert("America/New_York")
    return to5(d.assign(ts=ts).set_index("ts")[OHLCV])

def from_defaults(sym: str) -> pd.DataFrame:
    base = pd.read_parquet(RAW_DIR / "nqrepo/research/data/futures_1min_15y.parquet")
    b = base[base.symbol == sym.lower()].set_index("ts")[OHLCV]
    parts = [to5(b)]
    end = parts[0].index.max()
    hf = RAW_DIR / "hf_GC.parquet"
    if sym == "GC" and hf.exists():
        h = pd.read_parquet(hf)
        h["ts"] = pd.to_datetime(h.ts).dt.tz_convert("America/New_York")
        h = to5(h.set_index("ts")[OHLCV][lambda x: x.index > end])
        parts.append(h); end = h.index.max()
    yf = RAW_DIR / f"{sym}_5m.csv"
    if yf.exists():
        y = pd.read_csv(yf, index_col=0, parse_dates=True)
        y.columns = [c.lower() for c in y.columns]
        y.index = pd.to_datetime(y.index, utc=True).tz_convert("America/New_York")
        y = y[OHLCV]
        y = y[y.index > end + pd.Timedelta(hours=6)]  # start on a fresh session
        parts.append(y)
    df = pd.concat(parts)
    print(sym, "sources:", [len(p) for p in parts])
    return df

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", action="append", default=[], metavar="SYM=PATH", help="use your own 1-minute CSV for SYM instead of the default sources")
    a = ap.parse_args()
    own = dict(x.split("=", 1) for x in a.csv)
    ensure(CLEAN_DIR)
    for sym in ["NQ", "GC"]:
        if sym not in own and not own and not (RAW_DIR / "nqrepo").exists():
            raise SystemExit("No raw data found. See data/README.md (or run scripts/fetch_data.sh), or pass --csv SYM=PATH.")
        if sym in own:
            df = from_csv(own[sym])
        elif own:
            continue
        else:
            df = from_defaults(sym)
        df = df[~df.index.duplicated()].sort_index()
        df.to_parquet(CLEAN_DIR / f"{sym}_5m.parquet")
        print(sym, len(df), df.index.min(), "->", df.index.max())

if __name__ == "__main__":
    main()
