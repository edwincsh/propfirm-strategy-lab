# Data

**This repository contains no market data.** Raw price files are large, third-party, and (as far as I could verify) not
licensed for redistribution, so you fetch them yourself. Everything under `data/raw/` and `data/clean/` is git-ignored.

Only two tiny, factual calendars are committed: `data/events/` (see below).

## What the study used

| # | Source | What | Licence / terms (checked 7 Dec 2026) | Used for |
|---|---|---|---|---|
| 1 | [`TamaraKGreen/nq-futures-stats-research`](https://github.com/TamaraKGreen/nq-futures-stats-research) (GitHub) - `DATA.md`, `research/scripts/build_15y.py` | 1-minute OHLCV, NQ 2010-06 to 2026-11, GC 2013-07 to 2026-07 | **No licence file** (GitHub API reports none), so all rights are reserved by default. Its README says: *"Market data may be subject to the original data vendors' terms; check before redistributing it further."* | the bulk of the history |
| 2 | [`syncster-data/historical-market-data`](https://huggingface.co/datasets/syncster-data/historical-market-data) (Hugging Face) - file `data/futures/1m/GC.parquet` | 1-minute gold futures to 2026-10 | Dataset card says `license: other` and gives no terms in the card. Read the card yourself before use. | extending GC by about two months |
| 3 | Yahoo Finance via the [`yfinance`](https://github.com/ranaroussi/yfinance) package (`NQ=F`, `GC=F`) | the most recent ~60 days of 5-minute bars | Yahoo's terms: personal use only; `yfinance` is not affiliated with Yahoo. | the last few weeks (not reproducible later - Yahoo only serves ~60 days) |

**Please treat all three as "for your own research only, do not re-upload".** If you need a commercially licensed
source, [Databento](https://databento.com), your broker's historical export, or CME DataMine are the usual routes; this
repo accepts any 1-minute OHLCV CSV (see "Bring your own data").

Known data caveats (they affect every number in the README):

- NQ is an **unadjusted front-month** series that switches contract in roll weeks; `build_grid.py` detects the biggest
  evening jump in roll weeks and back-adjusts additively (58 rolls adjusted on the study run). Levels carried across days
  (prior-day high/low, overnight range) depend on that fix. GC needed none.
- GC has holes in 2014-2019 (vendor gaps).
- The yfinance tail differs slightly in construction from the vendor 1-minute bars.
- Bars are 5-minute; **intrabar order is unknown** (the engine assumes the adverse extreme comes first).
- FOMC dates (`propfirm_lab/fastpass/fomc.py`) were typed from the Fed's meeting calendars.

## Fetch it

```bash
# one command, about 600 MB, a few minutes (needs git, curl, Python):
bash scripts/fetch_data.sh
```

It does, in order: clones source 1 into `data/raw/nqrepo` and runs its `build_15y.py`; downloads `GC.parquet` from source 2
into `data/raw/hf_GC.parquet`; pulls the yfinance tail into `data/raw/{NQ,GC}_5m.csv`; then runs
`python -m propfirm_lab.prep_data`, which resamples to 5-minute bars in `America/New_York` and writes
`data/clean/{NQ,GC}_5m.parquet`.

Without internet or without wanting those sources: use the **synthetic sample** (`bash scripts/quickstart.sh`) to check that
everything runs - it is a random walk with no edge and says nothing about real markets.

## Bring your own data

```bash
python -m propfirm_lab.prep_data --csv NQ=path/to/nq_1min.csv --csv GC=path/to/gc_1min.csv
```

CSV columns: `ts,open,high,low,close,volume` (any timestamp pandas can parse; naive timestamps are read as UTC; any bar
size up to 5 minutes). Output is the same `data/clean/*_5m.parquet`.

## Committed calendars (`data/events/`)

| File | What | Source |
|---|---|---|
| `cpi_alfred.txt` | Release dates of the Consumer Price Index | ALFRED (Federal Reserve Bank of St. Louis) release-date export, <https://alfred.stlouisfed.org> |
| `nfp_alfred.txt` | Release dates of the Employment Situation (jobs report) | same |

These are lists of publication dates (facts), kept with the header lines the export came with. The files say "This data
may be copyrighted. Please refer to the Terms of Use: <https://fred.stlouisfed.org/legal#fred-terms-faq>"; the underlying
releases are BLS publications. Re-export them from ALFRED if you want to refresh or verify them.
