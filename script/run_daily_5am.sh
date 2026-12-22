#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="/opt/miniconda3/envs/notion_integrator/bin/python"
LOG_DIR="$PROJECT_DIR/logs"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

echo "============================================================"
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting daily 05:00 standup job"

# 讀取 .env 中的 LOCAL_LLM_BASE_URL（若未設定則使用預設值）
LOCAL_LLM_BASE_URL="http://127.0.0.1:1234/v1"
if [[ -f "$PROJECT_DIR/.env" ]]; then
  ENV_URL="$(grep -E '^LOCAL_LLM_BASE_URL=' "$PROJECT_DIR/.env" | tail -n 1 | cut -d '=' -f2- | tr -d '[:space:]' || true)"
  if [[ -n "$ENV_URL" ]]; then
    LOCAL_LLM_BASE_URL="${ENV_URL%/}"
  fi
fi

# 檢查地端 LM Studio 是否已啟動
if ! curl -fsS --max-time 5 "${LOCAL_LLM_BASE_URL}/models" >/dev/null 2>&1; then
  echo "[ERROR] Cannot reach local LLM server at ${LOCAL_LLM_BASE_URL}. Please ensure LM Studio Local Server is running."
  exit 1
fi

if [[ -x "$PYTHON_BIN" ]]; then
  "$PYTHON_BIN" "$PROJECT_DIR/script/daily_standup.py" "$@"
else
  conda run --no-capture-output -n notion_integrator python "$PROJECT_DIR/script/daily_standup.py" "$@"
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Daily standup job finished"
