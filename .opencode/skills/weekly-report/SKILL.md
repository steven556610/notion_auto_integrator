---
name: Weekly Report
description: 讀取 Notion 每日日誌（*_daily），用本機 LM Studio 的 Muse Glimmer 1.5 生成週報，寫回指定日期的 Notion 頁面、存入本地 history.db 並發送 LINE/Email 通知。適用於整理單週或多週（批次）週報。
---

# skill: weekly-report

把 Notion 資料庫中的每日日誌整理成週報：**讀取 → 地端 LLM 生成 → 寫回 Notion（指定存檔日期）→ 本地 DB 存檔 → LINE/Email 通知**。

## 前置條件（先檢查，不通過就停下並回報，不要硬跑）

1. `.env` 已填好且未提交 git：`NOTION_API_KEY`、`NOTION_DATABASE_ID`、LINE / SMTP 憑證（見專案根目錄 `AGENTS.md`）。**絕對不要在輸出、日誌或 commit 中印出任何金鑰值。**
2. LM Studio Local Server 已啟動且模型已載入：`http://127.0.0.1:1234/v1`，`meta/muse-glimmer-1.5`（loaded context 262144）。驗證：`curl -s http://127.0.0.1:1234/v1/models`
3. `api.notion.com` 可連通（先用不帶 token 的請求確認拿到 HTTP 回應，如 401 即代表網路通）。若逾時，先請使用者切換/檢查網路，不要直接把錯誤誤判為憑證問題。
4. Python 環境：所有指令一律 `conda run -n notion_integrator python …`，工作目錄為專案根目錄。

## 關鍵規則（已驗證的坑）

- **存檔日期 ≠ 資料區間結束日**：`script/workflow.py` 的標題與 Date 都由 `--end` 推導。當使用者指定「整理 A~B、存到 C」且 C ≠ B 時，**不要用 `workflow.py`**，改用本 skill 的批次腳本（見下）。
- 頁面命名慣例：`YYYYMMDD_weekly`，其中日期為**存檔日**；內容區間寫在摘要內。標題不含 `_daily`，因此不會被之後的 `fetch_daily_pages()` 誤抓。
- `fetch_daily_pages(start, end)` 的結束日**含當天**，只撿 `Date` 屬性落在區間、且標題含 `_daily`（不分大小寫）的頁面，並以 blocks API 讀正文（保留 `[x]/[ ]` checkbox）。
- Muse Glimmer 是推理型模型：`.env` 的 `LOCAL_LLM_MAX_TOKENS=32768`、`LOCAL_LLM_TIMEOUT=1800` 已依實測設定。**不要調回 4096/300s**——推理 token 會把內容截斷甚至變空、並逾時。若摘要為空，先確認 `finish_reason` 是否為 `length`，不要把空頁寫回 Notion。
- **先 dry-run 再正式推送**：新區間或 prompt 調整時先 `--dry-run` 確認輸出非空、繁中 Markdown 完整，再去掉 dry-run。
- 已存在的存檔日頁面（同標題）要**跳過**，避免重複建立；寫入後需回讀驗證（見「驗證」）。
- `create_summary_page()` 最多寫 100 個 paragraph blocks（依 `\n\n` 切段、每段 2000 字切塊）；摘要超長時會被截斷，生成後檢查字數與結尾是否完整。

## 執行方式

### A. 單一週報（存檔日 = 資料結束日）

```bash
conda run -n notion_integrator python script/workflow.py --start YYYY-MM-DD --end YYYY-MM-DD --dry-run
conda run -n notion_integrator python script/workflow.py --start YYYY-MM-DD --end YYYY-MM-DD
```

### B. 指定存檔日 / 多週批次（本 skill 的主要用途）

使用隨附腳本，規格格式為 `資料開始:資料結束:存檔日期`，可重複傳 `--spec`：

```bash
conda run -n notion_integrator python .opencode/skills/weekly-report/scripts/run_weekly_batch.py \
  --dry-run \
  --spec 2026-11-30:2026-12-04:2026-12-05 \
  --spec 2026-12-07:2026-12-11:2026-12-12 \
  --spec 2026-12-14:2026-12-18:2026-12-19

# dry-run 確認無誤後，去掉 --dry-run 正式執行
conda run -n notion_integrator python .opencode/skills/weekly-report/scripts/run_weekly_batch.py \
  --spec 2026-11-30:2026-12-04:2026-12-05 \
  --spec 2026-12-07:2026-12-11:2026-12-12 \
  --spec 2026-12-14:2026-12-18:2026-12-19
```

腳本行為：等待 `api.notion.com` 可連通（預設每 30 秒重試、最多 60 分鐘，`--wait-minutes` 可調）→ 跳過已存在的存檔頁 → `fetch_daily_pages()` → `LLMProcessor.generate_summary(..., task_type="Weekly")` → 空摘要不寫入 → `create_summary_page(title, summary, end_date_str=存檔日期)` → `save_report()`（DB 記錄資料來源區間）→ `send_notifications()`。長跑任務用 `nohup … > logs/weekly_batch_<日期>.log 2>&1 &` 背景執行，結束後讀日誌回報。

## 驗證（寫入後必做）

1. 用 Notion API 以 page id 讀回 `GET /v1/pages/{id}`：標題正確、父層為目標資料庫；再以 blocks API 讀正文確認內容非空。
2. 以標題 `contains` 查詢資料庫確認頁面可被搜尋到（Notion 有 eventual consistency，剛建立時可能短暫查不到，重試幾次即可）。
3. 確認本地 `data/history.db` 有新增對應記錄；確認 LINE/Email 通知發送成功（日誌輸出 `sent successfully`）。

## 回報格式

以表格回報每一週：資料區間、抓到的日誌天數、摘要字數、存檔標題與 Notion 連結、狀態（OK / skipped-existing / fail-*）。失敗時附上錯誤類型與下一步建議，不要只說「失敗」。
