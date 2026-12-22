---
description: Sync *_daily inline tasks into project Table Databases or bind a new Select tag to a project page
---

請執行 `daily-integrate` skill 處理使用者的每日專案進度彙整請求：

輸入參數：`$ARGUMENTS`

請依參數判斷要執行的操作（工作目錄：`/Users/suweilin/projects/notion_auto_integrator`，使用 `conda run -n notion_integrator python`）：
1. 若輸入為 `list`：執行 `script/daily_integrate.py --list-projects`。
2. 若輸入為 `bind <標籤名> <Notion頁面URL>`：
   - 執行 `script/daily_integrate.py --add-project "<標籤名>" "<Notion頁面URL>"`。
   - 若因尚未 Connect Integration 失敗，可改用 Notion MCP（`notion-create-database`）在目標頁建立標準 `Daily Progress Log` inline database 並更新 `config/project_routes.json`。
3. 若輸入為空白或日期（如 `2026-12-22` 或 `--start ... --end ...`）：
   - 先用 `--dry-run` 確認分流（若使用者明確要求直接同步則可直接執行正式指令），完成後回報各專案新增／更新／略過筆數與未綁定標籤提醒。
