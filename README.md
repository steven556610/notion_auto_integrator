# 📅 Notion Auto Integrator (macOS + Local LLM + OpenCode)

這是一個專為個人日誌打造的自動化摘要與報告系統：透過 Notion API 擷取你的每日紀錄（`Date_daily`），**完全使用地端 OpenAI-compatible LLM（LM Studio）** 進行隱私安全的繁體中文總結，並自動寫回 Notion、記錄到本地 SQLite 資料庫，以及透過 LINE Messaging API / Email 發送通知。

---

## ✨ 主要特色

- **純地端 LLM API 推論**：直接呼叫 LM Studio Local Server（預設 `http://127.0.0.1:1234/v1`、`meta/muse-glimmer-1.5`），無需雲端 API Key、無需編譯 `llama-cpp-python` 或重複下載 GGUF。
- **OpenCode 原生整合**：專案目錄內建專案級 `opencode.json`（指定 `lmstudio/meta/muse-glimmer-1.5`）與 `AGENTS.md`，可直接在終端機用自然語言操作與維護。
- **多元報告模式**：支援 **每日 Standup 報告**、**週報**、**月報** 與 **自訂主題報告**，並提供 `--dry-run` 試跑模式。
- **macOS 原生每日 05:00 自動排程**：使用 `launchd` LaunchAgent 取代舊版 Windows `.bat`，每天早上 05:00 自動產出 Standup 報告並記錄執行日誌。

---

## 🚀 快速開始

### 1. 建立 Conda 環境

```bash
conda env create -f environment.yml
conda activate notion_integrator
```

### 2. 設定 `.env`

複製 `.env.example` 為 `.env` 並填入你的 Notion 憑證：

```ini
NOTION_API_KEY=ntn_你的_Integration_Token
NOTION_DATABASE_ID=你的_Database_ID

LOCAL_LLM_BASE_URL=http://127.0.0.1:1234/v1
LOCAL_LLM_MODEL=meta/muse-glimmer-1.5
LOCAL_LLM_API_KEY=lm-studio
```

### 3. 啟動與使用方式

- **透過 OpenCode 自然語言操作**：
  ```bash
  opencode
  ```
- **啟動 Streamlit Web UI**：
  ```bash
  ./script/start_streamlit.sh
  ```
- **手動執行命令列腳本**：
  ```bash
  # 週報（先試跑不寫入 Notion）
  conda run -n notion_integrator python script/workflow.py --dry-run
  # 週報（正式推送）
  conda run -n notion_integrator python script/workflow.py --days 7

  # 每日 Standup（預設抓昨天日誌）
  conda run -n notion_integrator python script/daily_standup.py --dry-run
  conda run -n notion_integrator python script/daily_standup.py
  ```

### 4. macOS 每日早上 05:00 自動排程 (`launchd`)

本專案使用 macOS `launchd` 排程每日 05:00 執行 `script/run_daily_5am.sh`（產出每日 Standup 報告，日誌輸出於 `logs/`）：

```bash
./script/manage_launchd.sh install    # 安裝並啟用每日 05:00 排程
./script/manage_launchd.sh status     # 確認排程狀態
./script/manage_launchd.sh run-now    # 立即測試觸發一次
./script/manage_launchd.sh uninstall  # 停用並移除排程
```

> **提示**：排程執行時請確保 LM Studio Local Server（`http://127.0.0.1:1234`）已啟動且模型已載入；若 MacBook 在 05:00 處於睡眠狀態，`launchd` 會在喚醒後自動補跑。

---

## 🗂 目錄結構

```
notion_auto_integrate/
├── AGENTS.md                                      # OpenCode 專案操作手冊
├── opencode.json                                  # 專案級 OpenCode 設定 (meta/muse-glimmer-1.5)
├── app.py                                         # Streamlit Web UI
├── environment.yml                                # Conda 環境依賴
├── .env.example                                   # 環境變數範本
├── utils/
│   ├── llm_processor.py                           # 地端 OpenAI-compatible LLM 客戶端
│   ├── notion_api.py                              # Notion API 讀寫（支援分頁）
│   ├── db_manager.py                              # SQLite 歷史報告資料庫
│   └── notifier.py                                # LINE Messaging API / Email 通知
└── script/
    ├── workflow.py                                # 週報生成腳本
    ├── daily_standup.py                           # 每日 Standup 生成腳本
    ├── standup_scheduler.py                       # 前景排程腳本（預設 05:00）
    ├── start_streamlit.sh                         # macOS Streamlit 啟動腳本
    ├── run_daily_5am.sh                           # macOS 每日 05:00 排程執行腳本
    ├── com.notion_auto_integrate.daily.plist      # macOS launchd 設定檔
    └── manage_launchd.sh                          # launchd 安裝/查詢/移除工具
```
