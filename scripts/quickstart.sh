#!/usr/bin/env bash
# End-to-end smoke run on SYNTHETIC data (no downloads, no accounts). About 1-3 minutes, mostly one-off numba compilation.
# Everything is written under ./sample_run/ (git-ignored); your real data and results/ are untouched.
# The numbers are meaningless for markets - the point is that every stage runs and the zero-edge benchmark behaves.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
export PFL_DATA_DIR="$PWD/sample_run/data" PFL_RESULTS_DIR="$PWD/sample_run/results"
mkdir -p "$PFL_RESULTS_DIR"
"$PY" -m propfirm_lab.sample_data --start 2013 --end 2021
"$PY" -m propfirm_lab.fastpass.build_grid --symbols NQ
"$PY" -m propfirm_lab.fastpass.search    --symbols NQ --stride 4
"$PY" -m propfirm_lab.fastpass.edge_scan --symbols NQ
"$PY" -m propfirm_lab.fastpass.stage3    --symbols NQ --families drive donch orb_follow evt_cpi_nfp_fade
"$PY" -m propfirm_lab.fastpass.leaderboard
"$PY" -m propfirm_lab.fastpass.stage4
"$PY" scripts/make_charts.py --results "$PFL_RESULTS_DIR" --out sample_run/charts
echo; echo "Done. Look at sample_run/results/fastpass_leaderboard.csv and sample_run/charts/*.png"
