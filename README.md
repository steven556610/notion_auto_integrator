# 📅 Notion Auto Integrator — 每日工作、專案進度分流與週報自動化手冊

本系統專為個人研發工作流打造，透過 **Notion REST API（背景自動排程）+ Notion MCP（互動整理）+ 地端 LM Studio (`meta/muse-glimmer-1.5`)**，把你每天在 `*_daily` 記下的零散工作，自動分流回各個專案頁面（方便日後交接與進度追蹤），並產出每日 Standup 與每週報告，同時透過 **LINE Messaging API / Email** 通知。

---

## 🧭 一圖看懂完整工作流

```mermaid
flowchart TD
    U["每天在 Notion 建立 YYYYMMDD_daily\n於頁內表格填寫 Name / Select / Status / Text / Feedback"]
    L["每日 05:00 macOS launchd 自動喚醒\nscript/run_daily_5am.sh"]
    DI["Step 1: script/daily_integrate.py\n(不依賴 LM Studio，走 Notion REST API)\n依 Select 標籤分流 Upsert 至各專案 Table"]
    DS["Step 2: script/daily_standup.py\n呼叫地端 LM Studio (meta/muse-glimmer-1.5)\n彙整昨日日誌 + 表格列 ──▶ YYYYMMDD_standup"]
    WK["每週手動 / OpenCode /weekly-report\nscript/workflow.py ──▶ YYYYMMDD_weekly\n(支援 >100 blocks 自動分批寫入)"]
    NTF["LINE Messaging API / Email 通知\n+ 提醒尚未綁定的新 Select 標籤"]

    U --> L
    L --> DI --> NTF
    L --> DS --> NTF
    U -. "每週彙整" .-> WK --> NTF
```

---

## 📝 每天要在 Notion 上建立哪些東西？（Daily Routine）

每天只需要在 Notion 的 **`schedule`** 資料庫做這 3 件事，其餘全部交給系統自動處理：

1. **建立當日日誌頁面**：
   - 在 `schedule` 新增一頁，標題依慣例命名為 **`YYYYMMDD_daily`**（例如 `20261223_daily`，標題必須含 `_daily` 才會被系統抓到）。
   - 填上該頁的 **`Date`** 屬性（例如 `2026-12-23`）。
2. **在頁面內建立／使用每日任務表格（Inline Database）**：
   - 建議欄位與 `20261222_daily` 保持一致：
     - **`Name`**：工作或實驗項目名稱
     - **`Select`**：選擇對應的專案／文獻主題標籤（決定明天 05:00 會自動搬到哪個專案頁！）
     - **`Status`**：`need to prepare` / `Not started` / `keep modify` / `In progress` / `Done`
     - **`Text`**：具體執行進度、檔案路徑、`paperreview.ai` token、實驗結果等
     - **`Feedback and comment`**：會議回饋、審稿意見或待修正備註
3. **（選配）新增新專案標籤**：
   - 如果今天開了新專案，直接在 `Select` 欄位新增一個標籤選項即可！明天 05:00 系統發現這個未綁定的新標籤時，不會報錯中斷其他專案，只會在 LINE 通知提醒你用一行指令把新標籤綁到對應的 Notion 專案頁。

> **補充**：若某天同時在 `*_daily` 頁面內寫了一般文字／待辦清單（`to_do`），系統也會一併讀取進 Standup 與週報（完全相容舊格式）。

---

## ⚙️ 後續會怎麼進行整合？

### 1. 每日 05:00 自動整合（`launchd` 背景排程）
macOS `launchd` (`com.notion_auto_integrate.daily`) 每天早上 05:00 會執行 [script/run_daily_5am.sh](script/run_daily_5am.sh)，依序完成兩件事：

1. **專案進度自動分流 (`script/daily_integrate.py`)**：
   - 抓取**昨天**的 `*_daily` 頁內表格所有任務列。
   - 依 `Select` 標籤對照 [config/project_routes.json](config/project_routes.json)，將每筆任務寫入對應專案頁面內的 Inline Table Database（預設**忠實搬運原文**，保留 token、路徑與連結；若需要 AI 潤飾可手動加 `--use-llm`）。
   - **冪等 Upsert 防重複**：每筆同步會記錄在本地 SQLite (`data/history.db` 的 `daily_sync_log` 表)。同一天重複執行不會重複建列；若你後來回頭修改了 `*_daily` 的 `Status` / `Text` / `Feedback`，重跑時會自動**更新**專案表裡對應的那一列。
   - **不依賴 LM Studio**：就算清晨 05:00 LM Studio 沒開，專案進度分流依然會完成並發送 LINE 彙報。
2. **每日 Standup 報告 (`script/daily_standup.py`)**：
   - 檢查地端 LM Studio (`http://127.0.0.1:1234/v1`、`meta/muse-glimmer-1.5`) 是否在線。
   - 讀取昨日 `*_daily` 的文字與表格內容，產出繁體中文敏捷 Standup 報告，寫回 `schedule` 為 `YYYYMMDD_standup` 並發送 LINE / Email 通知。

### 2. 每週整理（週報 / 月報 / 主題報告）
- 透過 `script/workflow.py` 或 OpenCode 的 **`/weekly-report`** Skill，彙整指定日期區間的 `*_daily` 頁面（含頁內表格內容），嚴格區分為【工作內容】與【Side Project】，產出 `YYYYMMDD_weekly` 並自動分批寫入 Notion（已修復過去超過 100 blocks 會被截斷的問題）。

---

## 🔌 目前的兩種整合方式對照（REST API vs Notion MCP）

本專案同時支援兩種整合管道，各司其職：

| 整合方式 | 使用技術與憑證 | 適用情境 | 優點 |
| :--- | :--- | :--- | :--- |
| **自動排程／批次腳本** | Notion REST API (`NOTION_API_KEY` — Integration `LLM_associate`) | 每日 05:00 `launchd` (`daily_integrate.py`、`daily_standup.py`)、`workflow.py`、Streamlit UI | Token 不過期、免開瀏覽器、確定性高、可直接寫 SQLite 與發 LINE/Email |
| **互動整理／跨庫查詢** | 官方遠端 **Notion MCP** (`https://mcp.notion.com/mcp`，已設定於 OpenCode 全域與本專案 `opencode.json`) | 在 OpenCode / Antigravity 中互動修改週報、建立新專案表、跨資料庫對照文獻與進度 | 免手動 Connect Integration、可直接讀寫 Inline Database Schema 與局部潤飾頁面 |

> **⚠️ 一次性必做權限設定（讓 05:00 自動排程有權限寫入所有專案頁）**：
> 在 Notion 開啟上層頁面 **[Work Times](https://app.notion.com/p/01cb2e276c984d19b06c090e98d02f09)** → 右上角 `...` → **Connections** → 勾選 **`LLM_associate`**。
> 只要授權這一次，底下所有專案頁與文獻頁（含未來新建的）都會自動繼承讀寫權限！

---

## 🗂 目前已綁定的 7 個專案／文獻主題分流表

設定檔位於 [config/project_routes.json](config/project_routes.json)：

| `*_daily` 的 `Select` 標籤 | 目標專案頁面 | 目標 Table Database |
| :--- | :--- | :--- |
| `2027_GTC_demo` | [2027_GTC_demo](https://app.notion.com/p/437a243219e5802b9742dabf395dfd3d) | `Daily Progress Log` |
| `AI-Scientist-v2 experiment` | [AI for science record & demo (AI-Scientist-v2)](https://app.notion.com/p/437a243219e580079c8ccd857976af97) | `Daily Progress Log` |
| `AI-Scientist-v3 experiment` | [AI-Scientist-v3 experiment](https://app.notion.com/p/438a243219e580d2b238d6c5601e222d) | 既有實驗追蹤表（已擴充 `Date`/`Details`/`Feedback`/`Source_Daily`） |
| `鴻海研究院` | [鴻海研究院_製作的報告與投影片](https://app.notion.com/p/43ea243219e5801bb716fe9ffdc454d7) | `Daily Progress Log` |
| `AI for Science` | [AI for science related literature](https://app.notion.com/p/437a243219e580e09ceadcbf5bce8d75) | `Daily Reading & Experiment Log`（可關聯上方文獻表） |
| `Model editing` | [Model editing literature](https://app.notion.com/p/43ea243219e58096b796cfa1f3f5f9f1) | `Daily Reading & Experiment Log`（可關聯上方文獻表） |
| `Model merging` | [Model merging literature](https://app.notion.com/p/43ea243219e580d4bbcfd9bfbd0e42a3) | `Daily Reading & Experiment Log`（可關聯上方文獻表） |

### 如何新增一個新專案（透過 `Select` 標籤彈性擴充）
1. 在 `*_daily` 的 `Select` 欄位新增你的新專案標籤（例如 `Cancer_Vaccine_2027`）。
2. 在 Notion `Work Times` 底下建立對應的新專案頁面，複製該頁面連結。
3. 執行一行指令（若該頁面還沒有 `Daily Progress Log` 表格，會**自動幫你建立**並寫入 `config/project_routes.json`）：
   ```bash
   conda run -n notion_integrator python script/daily_integrate.py \
     --add-project "Cancer_Vaccine_2027" "https://app.notion.com/p/<新專案頁面URL>"
   ```
   *(或在 OpenCode 中直接輸入 `/daily-integrate bind Cancer_Vaccine_2027 https://app.notion.com/p/...`)*

---

## 🚀 快速開始與常用指令

### 環境與設定
```bash
conda env create -f environment.yml
conda activate notion_integrator
cp .env.example .env   # 填入 NOTION_API_KEY、NOTION_DATABASE_ID、LINE/Email 憑證
```

### 常用指令
```bash
# 1. 每日專案進度分流 (daily_integrate)
conda run -n notion_integrator python script/daily_integrate.py --list-projects
conda run -n notion_integrator python script/daily_integrate.py --date 2026-12-22 --dry-run
conda run -n notion_integrator python script/daily_integrate.py --date 2026-12-22
conda run -n notion_integrator python script/daily_integrate.py --start 2026-12-20 --end 2026-12-22

# 2. 每日 Standup 報告
conda run -n notion_integrator python script/daily_standup.py --dry-run
conda run -n notion_integrator python script/daily_standup.py

# 3. 週報
conda run -n notion_integrator python script/workflow.py --days 7 --dry-run
conda run -n notion_integrator python script/workflow.py --days 7

# 4. Streamlit Web UI
./script/start_streamlit.sh

# 5. OpenCode 互動操作（支援 /daily-integrate、/weekly-report 與 Notion MCP）
opencode

# 6. macOS 每日 05:00 launchd 排程管理
./script/manage_launchd.sh install    # 安裝並啟用每日 05:00 排程
./script/manage_launchd.sh status     # 確認排程狀態
./script/manage_launchd.sh run-now    # 立即手動測試執行一次
./script/manage_launchd.sh uninstall  # 停用並移除排程

# 7. 單元測試
conda run -n notion_integrator python -m unittest discover -s tests -v
```
