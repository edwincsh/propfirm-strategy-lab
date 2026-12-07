"""Download the last ~60 days of 5-minute NQ=F / GC=F bars from Yahoo Finance (via the yfinance package) into <data>/raw/.
Only used to extend the history to 'today'; Yahoo only serves ~60 days of 5-minute data, so this tail cannot be reproduced later.
Yahoo's terms allow personal use only - see data/README.md."""
import sys
from pathlib import Path
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from propfirm_lab.paths import RAW_DIR, ensure

ensure(RAW_DIR)
for sym, ticker in (("NQ", "NQ=F"), ("GC", "GC=F")):
    d = yf.download(ticker, interval="5m", period="60d", prepost=True, progress=False, auto_adjust=False)
    d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]      # flatten (Price, Ticker) columns
    d.index.name = "Datetime"
    d.to_csv(RAW_DIR / f"{sym}_5m.csv")
    print(sym, len(d), d.index.min(), "->", d.index.max())
