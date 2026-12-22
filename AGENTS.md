# notion_auto_integrate — OpenCode 操作手冊

本專案用於從 Notion 資料庫讀取每日工作/生活日誌，透過地端 OpenAI-compatible LLM Server 生成週報、月報、主題報告與每日 Standup 報告，並寫回 Notion 與本地 SQLite 歷史資料庫。

## 執行環境與地端 LLM

- **作業系統**：macOS（MacBook）
- **Conda 環境**：`notion_integrator`（Python 3.10）
  - 執行指令請統一透過 `conda run -n notion_integrator <command>`，或直接使用 `/opt/miniconda3/envs/notion_integrator/bin/python`。
- **地端 LLM 伺服器**：LM Studio OpenAI-compatible API（本專案已移除 Gemini API 與本地 GGUF/`llama-cpp-python` 依賴）
  - Endpoint：`http://127.0.0.1:1234/v1`（可由 `.env` 的 `LOCAL_LLM_BASE_URL` 覆寫）
  - 預設模型：`meta/muse-glimmer-1.5`（可由 `.env` 的 `LOCAL_LLM_MODEL` 覆寫）
- **OpenCode 設定**：本目錄已配置專案級 `opencode.json`，預設使用 `lmstudio/meta/muse-glimmer-1.5` 並已接入官方遠端 **Notion MCP**（`https://mcp.notion.com/mcp`）。

## 專案結構

- `app.py`：Streamlit Web UI（自動列出 LM Studio 可用模型）。
- `utils/llm_processor.py`：純地端 OpenAI-compatible API 推論核心。
- `utils/notion_api.py`：Notion 資料庫分頁查詢、讀取 `*_daily` 頁內 `child_database` 表格列、建立摘要頁面（支援超過 100 blocks 自動分批附加）與專案表 Upsert。
- `utils/db_manager.py`：SQLite 歷史報告與專案同步追蹤資料庫（`data/history.db`，含 `reports` 與 `daily_sync_log`）。
- `utils/notifier.py`：LINE Messaging API / Email 通知。
- `config/project_routes.json`：`*_daily` 的 `Select` 標籤與各專案 Table Database 的分流對應表。
- `script/workflow.py`：週報生成腳本（支援 `--days`、`--start`、`--end`、`--model`、`--dry-run`）。
- `script/daily_standup.py`：每日 Standup 報告腳本（支援 `--date`、`--model`、`--dry-run`）。
- `script/daily_integrate.py`：每日專案進度分流腳本（依 `Select` 標籤 Upsert 至各專案 Inline Table Database，支援 `--add-project` 彈性擴充新專案）。
- `.opencode/skills/daily-integrate/` & `.opencode/commands/daily-integrate.md`：OpenCode `/daily-integrate` Skill 與 Slash Command。
- `script/start_streamlit.sh`：macOS 一鍵啟動 Streamlit UI。
- `script/run_daily_5am.sh`：供 macOS `launchd` 每日早上 05:00 呼叫的執行腳本（依序執行 `daily_integrate.py` 與 `daily_standup.py`，日誌輸出至 `logs/`）。
- `script/com.notion_auto_integrate.daily.plist` & `script/manage_launchd.sh`：macOS `launchd` 排程定義與管理工具。

## 常用操作指令

- **產出週報（試跑，不推 Notion）**：
  ```bash
  conda run -n notion_integrator python script/workflow.py --dry-run
  ```
- **產出指定天數或日期區間週報（正式推送至 Notion）**：
  ```bash
  conda run -n notion_integrator python script/workflow.py --days 7
  conda run -n notion_integrator python script/workflow.py --start 2026-12-14 --end 2026-12-20
  ```
- **每日專案進度分流 (`daily_integrate`)**：
  ```bash
  conda run -n notion_integrator python script/daily_integrate.py --list-projects
  conda run -n notion_integrator python script/daily_integrate.py --date 2026-12-22 --dry-run
  conda run -n notion_integrator python script/daily_integrate.py --date 2026-12-22
  # 綁定新 Select 標籤到新專案頁面（自動建立 Table Database）
  conda run -n notion_integrator python script/daily_integrate.py --add-project "<新標籤>" "<Notion頁面URL>"
  ```
- **產出每日 Standup 報告**：
  ```bash
  conda run -n notion_integrator python script/daily_standup.py --dry-run
  conda run -n notion_integrator python script/daily_standup.py
  ```
- **啟動 Streamlit Web UI**：
  ```bash
  ./script/start_streamlit.sh
  ```
- **管理 macOS 每日 05:00 `launchd` 排程**：
  ```bash
  ./script/manage_launchd.sh status     # 查看排程狀態
  ./script/manage_launchd.sh install    # 安裝/重新載入每日 05:00 排程
  ./script/manage_launchd.sh run-now    # 立即手動觸發一次測試
  ./script/manage_launchd.sh uninstall  # 移除排程
  ```

## 安全與規範

1. **禁止外洩機密**：絕對不要在輸出、日誌或 Git commit 中印出 `.env` 內的 `NOTION_API_KEY`、`NOTION_DATABASE_ID`、`LINE_CHANNEL_ACCESS_TOKEN`、`LINE_USER_ID`、`SENDER_PASSWORD`。
2. **先 Dry-Run 再正式推送**：在測試 prompt 調整或日期篩選時，優先加上 `--dry-run` 確認輸出無誤後再寫入 Notion。
3. **回應語言**：生成的報告與回覆預設使用繁體中文 Markdown。
