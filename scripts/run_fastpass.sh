#!/usr/bin/env bash
# Stage-2 "fast-pass" search: 3,216 candidate variants x sizing screens, selection on <=2017 only, frozen and tested 2018+.
# About 1-2 minutes on 8 cores (plus one-off numba compilation). Needs data/clean/{NQ,GC}_5m.parquet.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
ARGS=("$@")                      # e.g. --symbols NQ
"$PY" -m propfirm_lab.fastpass.build_grid  "${ARGS[@]}"   # 5-min grid, event dates, NQ roll back-adjust
"$PY" -m propfirm_lab.fastpass.search      "${ARGS[@]}"   # stage 1: every variant x 16 sizing screens
"$PY" -m propfirm_lab.fastpass.edge_scan   "${ARGS[@]}"   # is there any edge at all? -> results/edge_scan_summary.csv
"$PY" -m propfirm_lab.fastpass.stage3      "${ARGS[@]}"   # stage 3: per-family variant + sizing chosen on <=2017, frozen, tested 2018+
"$PY" -m propfirm_lab.fastpass.leaderboard                # -> results/fastpass_leaderboard.csv
"$PY" -m propfirm_lab.fastpass.portfolio                  # several legs on one account
"$PY" -m propfirm_lab.fastpass.stage4                     # -> results/fastpass_final.json (+ daily P&L, days-to-pass)
"$PY" scripts/make_charts.py                              # -> docs/img/*.png
