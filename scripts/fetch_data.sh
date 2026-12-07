#!/usr/bin/env bash
# Download the third-party raw data into data/raw/ and build data/clean/*.parquet.  READ data/README.md FIRST:
# none of this data is redistributed by this repo, none of it carries an open licence, and you are responsible for
# complying with each source's terms. Total download is roughly 600 MB.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
RAW="${PFL_DATA_DIR:-data}/raw"
mkdir -p "$RAW"

# 1) 1-minute NQ 2010-> and GC 2013-> (third-party GitHub repo, no licence file; its README says vendor terms may apply)
if [ ! -d "$RAW/nqrepo" ]; then
  git clone --depth 1 https://github.com/TamaraKGreen/nq-futures-stats-research.git "$RAW/nqrepo"
fi
"$PY" -m pip install -q "pyarrow>=14" "pandas>=2.0"
(cd "$RAW/nqrepo" && "$PY" research/scripts/build_15y.py)       # writes research/data/futures_1min_15y.parquet (~190 MB)

# 2) optional: newer 1-minute gold from a Hugging Face dataset (licence: "other" - see its dataset card)
if [ ! -f "$RAW/hf_GC.parquet" ]; then
  curl -L --fail -o "$RAW/hf_GC.parquet" \
    "https://huggingface.co/datasets/syncster-data/historical-market-data/resolve/main/data/futures/1m/GC.parquet"
fi

# 3) optional: last ~60 days from Yahoo Finance (personal use only)
"$PY" -m pip install -q yfinance
"$PY" scripts/fetch_yfinance_tail.py || echo "yfinance tail skipped"

"$PY" -m propfirm_lab.prep_data
