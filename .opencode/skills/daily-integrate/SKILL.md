---
name: Daily Integrate
description: 將每日 *_daily 頁面表格中的任務依 Select 標籤分流同步（Upsert）至各對應專案頁面的 Inline Table Database，並支援隨時透過新增 Select 標籤彈性綁定新專案頁面。
---

# skill: daily-integrate

將 `*_daily` 頁面內嵌表格的工作進度自動整理回各專案頁面內的 Table View Database，讓後續報告與專案交接一目了然。

## 執行環境與設定

- 工作目錄：`/Users/suweilin/projects/notion_auto_integrator`
- Python 環境：`conda run -n notion_integrator python ...`
- 路由設定檔：`config/project_routes.json`（記錄 `Select 標籤 → 目標專案 Page + Inline Database ID`）
- 冪等追蹤：`data/history.db` 的 `daily_sync_log` 資料表（同筆任務重跑不會重複建立，內容修改會自動更新）。
- 預設為忠實原文同步（不經 LLM，保留 token、路徑等精確資訊）；需要潤飾時加上 `--use-llm`。
- 已併入每日早上 05:00 `launchd` 自動排程（`script/run_daily_5am.sh`）。

## 常用操作

### 1. 查看目前專案分流設定
```bash
conda run -n notion_integrator python script/daily_integrate.py --list-projects
```

### 2. 預覽或執行指定日期（預設為昨天）
```bash
# 先試跑確認分流
conda run -n notion_integrator python script/daily_integrate.py --date YYYY-MM-DD --dry-run

# 正式寫入並發送 LINE 通知
conda run -n notion_integrator python script/daily_integrate.py --date YYYY-MM-DD

# 區間補同步
conda run -n notion_integrator python script/daily_integrate.py --start 2026-12-20 --end 2026-12-22
```

### 3. 新增一個 Select 標籤並綁定到新專案頁面（彈性擴充）
```bash
conda run -n notion_integrator python script/daily_integrate.py \
  --add-project "<Select標籤名稱>" "<目標Notion頁面URL>"
```
若該專案頁面還沒有 `Daily Progress Log` 表格，腳本會自動在頁面底下建立一張標準 Table Database 並寫入 `config/project_routes.json`。
> 若該頁面尚未連接 Internal Integration，也可先用 OpenCode 的 **Notion MCP**（`notion-create-database` + `notion-fetch`）在頁面建立 Inline Table，再將 `target_database_id` 與 `target_data_source_id` 寫入 `config/project_routes.json`。

## 安全與規範
- 絕對不要印出 `.env` 內的任何金鑰或 Token。
- 回報時列出各專案新增／更新／略過筆數、目標連結，以及是否有未綁定的新 `Select` 標籤。
