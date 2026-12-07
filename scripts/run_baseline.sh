#!/usr/bin/env bash
# Stage-1 "baseline" study: nine hand-written intraday hypotheses, anchored walk-forward, evaluation pass-rate simulation
# and a zero-edge benchmark. About 2 minutes on a laptop. Needs data/clean/{NQ,GC}_5m.parquet (see data/README.md).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
for m in s1_orb s2_orb_fade s3_overnight_break s4_asia_london s5_vwap_mr s6_first_hour_trend s7_gc_sessions s8_nq_portfolio s9_first_hour_robustness; do
  echo "== $m"; "$PY" -m propfirm_lab.strategies.$m
done
"$PY" scripts/summarize_baseline.py
