#!/usr/bin/env python3
"""Sync *_daily inline task rows into their corresponding project Notion Table Databases."""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from utils.db_manager import get_synced_task, init_db, record_synced_task
from utils.llm_processor import LLMProcessor
from utils.notifier import send_line_notify
from utils.notion_api import (
    create_inline_progress_database,
    extract_notion_id,
    fetch_daily_task_rows,
    find_child_databases,
    upsert_project_task,
)

ROUTES_PATH = os.path.join(PROJECT_ROOT, "config", "project_routes.json")


def load_routes(routes_path=None):
    path = routes_path or ROUTES_PATH
    if not os.path.exists(path):
        return {"projects": {}}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_routes(data, routes_path=None):
    path = routes_path or ROUTES_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def resolve_project_route(tag, routes_data):
    """Match a Select tag against configured projects (exact key, then aliases, case-insensitive)."""
    if not tag or not tag.strip():
        return None, None
    needle = tag.strip().lower()
    projects = routes_data.get("projects") or {}

    for key, cfg in projects.items():
        if key.strip().lower() == needle:
            return key, cfg

    for key, cfg in projects.items():
        aliases = [a.strip().lower() for a in (cfg.get("aliases") or [])]
        if needle in aliases:
            return key, cfg

    return None, None


def compute_task_hash(task, use_llm=False):
    payload = json.dumps(
        {
            "name": task.get("name", ""),
            "date": task.get("date", ""),
            "project_tag": task.get("project_tag", ""),
            "status": task.get("status", ""),
            "text": task.get("text", ""),
            "feedback": task.get("feedback", ""),
            "row_body": task.get("row_body", ""),
            "use_llm": bool(use_llm),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def polish_task_with_llm(task, model_name=None):
    """Optionally polish a daily task's progress text for handover clarity using local LM Studio."""
    processor = LLMProcessor(model_name=model_name)
    processor.check_connection()

    prompt = (
        "請將以下單筆每日工作紀錄整理成精簡、利於專案交接與週報回顧的繁體中文條列重點（保留所有關鍵數據、路徑、連結與 token，不要編造內容）：\n\n"
        f"- 日期：{task.get('date')}\n"
        f"- 專案：{task.get('project_tag')}\n"
        f"- 任務：{task.get('name')}\n"
        f"- 狀態：{task.get('status')}\n"
        f"- 內容：{task.get('text')}\n"
        f"- 回饋：{task.get('feedback')}\n"
    )
    if task.get("row_body"):
        prompt += f"- 子筆記：{task['row_body']}\n"

    import requests

    resp = requests.post(
        f"{processor.base_url}/chat/completions",
        headers={"Authorization": f"Bearer {processor.api_key}", "Content-Type": "application/json"},
        json={
            "model": processor.model_name,
            "messages": [
                {"role": "system", "content": "你是精準的研發專案助理，請用繁體中文精簡整理進度重點。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": processor.max_tokens,
        },
        timeout=processor.timeout,
    )
    resp.raise_for_status()
    content = ((resp.json().get("choices") or [{}])[0].get("message") or {}).get("content", "")
    # Strip <think> blocks if emitted by reasoning models
    import re

    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE).strip()
    return content or task.get("text", "")


def add_project_route(tag_name, page_url_or_id, db_title="Daily Progress Log", use_existing_db=False, routes_path=None):
    """Bind a new Select tag to a Notion project page, creating an inline progress database if needed."""
    page_id = extract_notion_id(page_url_or_id)
    target_db_id = None
    actual_title = db_title

    existing_dbs = find_child_databases(page_id)
    if use_existing_db and existing_dbs:
        target_db_id = existing_dbs[0]["id"]
        actual_title = existing_dbs[0].get("title") or db_title
        print(f"[*] Using existing inline database: {actual_title} ({target_db_id})")
    else:
        matched = next((d for d in existing_dbs if (d.get("title") or "").strip().lower() == db_title.lower()), None)
        if matched:
            target_db_id = matched["id"]
            actual_title = matched.get("title") or db_title
            print(f"[*] Found existing inline database '{actual_title}' ({target_db_id})")
        else:
            created = create_inline_progress_database(page_id, title=db_title)
            target_db_id = created["id"]
            print(f"[*] Created inline database '{db_title}' ({target_db_id}) inside page {page_id}")

    routes = load_routes(routes_path)
    routes.setdefault("projects", {})[tag_name] = {
        "project_name": tag_name,
        "project_page_id": page_id,
        "project_page_url": f"https://app.notion.com/p/{page_id}",
        "target_database_id": target_db_id.replace("-", ""),
        "database_title": actual_title,
        "aliases": [tag_name],
    }
    save_routes(routes, routes_path)
    print(f"[*] Bound Select tag '{tag_name}' -> database {target_db_id} in {routes_path or ROUTES_PATH}")
    return routes["projects"][tag_name]


def run_daily_integrate(
    start_date_str,
    end_date_str,
    *,
    use_llm=False,
    model_name=None,
    dry_run=False,
    force=False,
    notify=True,
    routes_path=None,
    db_path=None,
):
    init_db(db_path=db_path)
    routes = load_routes(routes_path)

    print(f"[*] Fetching *_daily task rows for {start_date_str} .. {end_date_str} ...")
    tasks = fetch_daily_task_rows(start_date_str, end_date_str)
    if not tasks:
        print(f"[!] No *_daily task table rows found in {start_date_str} .. {end_date_str}.")
        return {"total": 0, "created": 0, "updated": 0, "skipped": 0, "unbound": [], "errors": []}

    summary = {
        "total": len(tasks),
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "unbound": [],
        "errors": [],
        "synced_items": [],
    }

    for task in tasks:
        tag = task.get("project_tag", "").strip()
        route_key, route_cfg = resolve_project_route(tag, routes)
        if not route_cfg:
            summary["unbound"].append({"date": task["date"], "name": task["name"], "tag": tag or "(空白)"})
            print(f"[Warn] Unbound tag '{tag or '(empty)'}' for task '{task['name']}' ({task['date']})")
            continue

        target_db_id = route_cfg["target_database_id"]
        task_hash = compute_task_hash(task, use_llm=use_llm)
        prev = get_synced_task(task["row_id"], target_db_id, db_path=db_path)

        if prev and prev.get("content_hash") == task_hash and not force:
            summary["skipped"] += 1
            print(f"[=] Skip unchanged: [{route_key}] {task['date']} | {task['name']}")
            continue

        action_label = "UPDATE" if prev else "CREATE"
        if dry_run:
            print(f"[DRY-RUN] {action_label} -> [{route_key}] ({route_cfg['project_name']})")
            print(f"          Date={task['date']} | Status={task['status']} | Task={task['name']}")
            if task.get("text"):
                print(f"          Details={task['text'][:120]}")
            summary["updated" if prev else "created"] += 1
            continue

        polished = None
        if use_llm:
            try:
                polished = polish_task_with_llm(task, model_name=model_name)
            except Exception as exc:
                print(f"[Warn] LLM polish failed for '{task['name']}', using original text: {exc}")

        try:
            res = upsert_project_task(
                target_db_id,
                task,
                existing_target_page_id=prev["target_page_id"] if prev else None,
                polished_details=polished,
            )
            record_synced_task(
                source_row_id=task["row_id"],
                target_db_id=target_db_id,
                target_page_id=res["page_id"],
                target_page_url=res.get("url", ""),
                project_tag=route_key,
                task_date=task["date"],
                task_name=task["name"],
                content_hash=task_hash,
                db_path=db_path,
            )
            if res["action"] == "updated":
                summary["updated"] += 1
            else:
                summary["created"] += 1
            summary["synced_items"].append(
                {
                    "project": route_key,
                    "task": task["name"],
                    "date": task["date"],
                    "action": res["action"],
                    "url": res.get("url", ""),
                }
            )
            print(f"[*] {res['action'].upper()}: [{route_key}] {task['date']} | {task['name']} -> {res.get('url', '')}")
        except Exception as exc:
            summary["errors"].append({"project": route_key, "task": task["name"], "error": str(exc)})
            print(f"[ERROR] Failed syncing [{route_key}] {task['name']}: {exc}")

    print(
        f"\n[*] daily_integrate summary ({start_date_str}..{end_date_str}): "
        f"total={summary['total']}, created={summary['created']}, updated={summary['updated']}, "
        f"skipped={summary['skipped']}, unbound={len(summary['unbound'])}, errors={len(summary['errors'])}"
    )

    if not dry_run and notify and (summary["created"] or summary["updated"] or summary["unbound"] or summary["errors"]):
        lines = [
            f"📋 Daily Integrate 專案同步報告 ({start_date_str}"
            + (f" ~ {end_date_str}" if end_date_str != start_date_str else "")
            + ")",
            f"新增：{summary['created']}｜更新：{summary['updated']}｜略過：{summary['skipped']}",
        ]
        for item in summary["synced_items"][:10]:
            lines.append(f"• [{item['project']}] {item['task']} ({item['action']})")
        if summary["unbound"]:
            tags = sorted({u["tag"] for u in summary["unbound"]})
            lines.append(f"⚠️ 發現尚未綁定的 Select 標籤：{', '.join(tags)}")
            lines.append("可使用 --add-project 或 /daily-integrate bind 快速綁定新專案。")
        if summary["errors"]:
            lines.append(f"❌ 失敗筆數：{len(summary['errors'])}（請檢查 logs）")
        send_line_notify("\n".join(lines))

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Sync *_daily inline task rows into project-specific Notion Table Databases."
    )
    parser.add_argument("--date", help="Single target date YYYY-MM-DD (default: yesterday)")
    parser.add_argument("--start", help="Start date YYYY-MM-DD (inclusive)")
    parser.add_argument("--end", help="End date YYYY-MM-DD (inclusive)")
    parser.add_argument("--use-llm", action="store_true", help="Optionally polish task details with local LM Studio")
    parser.add_argument("--model", help="Override local LLM model ID when --use-llm is enabled")
    parser.add_argument("--dry-run", action="store_true", help="Preview routing without writing to Notion")
    parser.add_argument("--force", action="store_true", help="Re-sync tasks even if unchanged since last sync")
    parser.add_argument("--no-notify", action="store_true", help="Skip LINE notification")
    parser.add_argument("--list-projects", action="store_true", help="List configured Select tag -> project routes")
    parser.add_argument(
        "--add-project",
        nargs=2,
        metavar=("TAG_NAME", "PAGE_URL_OR_ID"),
        help="Bind a new Select tag to a Notion project page (auto-creates inline Table Database if missing)",
    )
    parser.add_argument("--db-title", default="Daily Progress Log", help="Inline database title when using --add-project")
    parser.add_argument(
        "--use-existing-db",
        action="store_true",
        help="When using --add-project, reuse the first existing inline database on that page",
    )
    args = parser.parse_args()

    if args.list_projects:
        routes = load_routes().get("projects") or {}
        print(f"已設定 {len(routes)} 個專案分流規則（{ROUTES_PATH}）：")
        for tag, cfg in routes.items():
            print(f"- Select='{tag}' -> {cfg.get('project_name')} | DB={cfg.get('target_database_id')} ({cfg.get('database_title')})")
        return 0

    if args.add_project:
        tag_name, page_ref = args.add_project
        add_project_route(
            tag_name,
            page_ref,
            db_title=args.db_title,
            use_existing_db=args.use_existing_db,
        )
        return 0

    if args.start or args.end:
        end_str = args.end or datetime.now().strftime("%Y-%m-%d")
        start_str = args.start or end_str
    else:
        target = args.date or (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        start_str = target
        end_str = target

    res = run_daily_integrate(
        start_str,
        end_str,
        use_llm=args.use_llm,
        model_name=args.model,
        dry_run=args.dry_run,
        force=args.force,
        notify=not args.no_notify,
    )
    return 1 if res.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
