#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="/opt/miniconda3/envs/notion_integrator/bin/python"
LOG_DIR="$PROJECT_DIR/logs"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

run_py() {
  if [[ -x "$PYTHON_BIN" ]]; then
    "$PYTHON_BIN" "$@"
  else
    conda run --no-capture-output -n notion_integrator python "$@"
  fi
}

echo "============================================================"
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting daily 05:00 automation job"

# Step 1: 同步昨日 *_daily 表格進度至各專案 Inline Table Database（不依賴 LM Studio）
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Running daily_integrate.py ..."
if ! run_py "$PROJECT_DIR/script/daily_integrate.py" "$@"; then
  echo "[WARN] daily_integrate.py exited with non-zero status; continuing to daily_standup.py."
fi

# Step 2: 檢查地端 LM Studio 並產生每日 Standup 報告
LOCAL_LLM_BASE_URL="http://127.0.0.1:1234/v1"
if [[ -f "$PROJECT_DIR/.env" ]]; then
  ENV_URL="$(grep -E '^LOCAL_LLM_BASE_URL=' "$PROJECT_DIR/.env" | tail -n 1 | cut -d '=' -f2- | tr -d '[:space:]' || true)"
  if [[ -n "$ENV_URL" ]]; then
    LOCAL_LLM_BASE_URL="${ENV_URL%/}"
  fi
fi

if ! curl -fsS --max-time 5 "${LOCAL_LLM_BASE_URL}/models" >/dev/null 2>&1; then
  echo "[ERROR] Cannot reach local LLM server at ${LOCAL_LLM_BASE_URL}. Please ensure LM Studio Local Server is running."
  exit 1
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Running daily_standup.py ..."
run_py "$PROJECT_DIR/script/daily_standup.py" "$@"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Daily 05:00 automation job finished"
