#!/usr/bin/env bash
# Grok research agent. See the "Grok research agent" section of the README.
# Typical no-credit path:
#   bash scripts/grok_research.sh --mode manual
#   bash scripts/grok_research.sh --ingest path/to/reply.md
# This script does not print the environment and does not accept a key as a flag.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
exec "$PY" -m propfirm_lab.grok_agent "$@"
