#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="/opt/miniconda3/envs/notion_integrator/bin/python"

cd "$PROJECT_DIR"
echo "[*] Starting Notion Integrator Streamlit Web UI (macOS)..."

if [[ -x "$PYTHON_BIN" ]]; then
  exec "$PYTHON_BIN" -m streamlit run app.py "$@"
else
  exec conda run --no-capture-output -n notion_integrator streamlit run app.py "$@"
fi
