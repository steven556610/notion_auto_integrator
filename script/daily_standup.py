import argparse
import os
import sys
from datetime import datetime, timedelta

# 添加 root path 確保可以 import utils
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.notion_api import fetch_daily_pages, create_summary_page
from utils.llm_processor import LLMProcessor, get_default_model_name
from utils.db_manager import save_report, init_db
from utils.notifier import send_notifications


def run_daily_standup_workflow(target_date_str=None, model_name=None, dry_run=False):
    init_db()

    target_date_str = target_date_str or (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    print(f"[*] Fetching Notion pages for {target_date_str}...")
    pages = fetch_daily_pages(target_date_str, target_date_str)

    if not pages:
        print(f"[!] No pages found for {target_date_str}. Exiting.")
        return

    print(f"[*] Found {len(pages)} daily pages. Processing with Local LLM for Standup Report...")

    selected_model = model_name or get_default_model_name()
    processor = LLMProcessor(model_name=selected_model)
    print(f"    [Model] Using {processor.model_name} @ {processor.base_url}")

    summary = processor.generate_summary(pages, task_type="Standup")

    if dry_run:
        print("\n=== DRY RUN: GENERATED STANDUP REPORT ===\n")
        print(summary)
        print("\n[*] Dry run complete (not pushed to Notion or saved to DB).")
        return

    print("[*] Summary generated. Pushing to Notion...")
    today_str = datetime.now().strftime("%Y%m%d")
    title = f"{today_str}_standup"
    notion_url = create_summary_page(title, summary, end_date_str=datetime.now().strftime("%Y-%m-%d"))

    print(f"[*] Pushed to Notion. URL: {notion_url}")

    if notion_url:
        print("[*] Sending notifications...")
        send_notifications(title, notion_url)

    print("[*] Saving to local database...")
    save_report(
        task_type="Standup",
        start_date=target_date_str,
        end_date=target_date_str,
        theme="Agile Daily Standup",
        summary_content=summary,
        notion_url=notion_url,
    )
    print("[*] Workflow complete!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate daily standup report from Notion daily logs.")
    parser.add_argument("--date", dest="target_date", help="Target date in YYYY-MM-DD format (default: yesterday)")
    parser.add_argument("--model", dest="model_name", help="Local LLM model ID override")
    parser.add_argument("--dry-run", action="store_true", help="Print summary without pushing to Notion")
    args = parser.parse_args()

    run_daily_standup_workflow(
        target_date_str=args.target_date,
        model_name=args.model_name,
        dry_run=args.dry_run,
    )
