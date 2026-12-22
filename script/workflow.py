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


def run_weekly_report_workflow(days=5, start_date_str=None, end_date_str=None, model_name=None, dry_run=False):
    init_db()

    end_date = datetime.strptime(end_date_str, "%Y-%m-%d") if end_date_str else datetime.now()
    start_date = (
        datetime.strptime(start_date_str, "%Y-%m-%d")
        if start_date_str
        else (end_date - timedelta(days=days))
    )

    start_date_str = start_date.strftime("%Y-%m-%d")
    end_date_str = end_date.strftime("%Y-%m-%d")

    print(f"[*] Fetching Notion pages from {start_date_str} to {end_date_str}...")
    pages = fetch_daily_pages(start_date_str, end_date_str)

    if not pages:
        print("[!] No pages found in the specified date range. Exiting.")
        return

    print(f"[*] Found {len(pages)} daily pages. Processing with Local LLM...")

    selected_model = model_name or get_default_model_name()
    processor = LLMProcessor(model_name=selected_model)
    print(f"    [Model] Using {processor.model_name} @ {processor.base_url}")

    summary = processor.generate_summary(pages, task_type="Weekly")

    if dry_run:
        print("\n=== DRY RUN: GENERATED WEEKLY SUMMARY ===\n")
        print(summary)
        print("\n[*] Dry run complete (not pushed to Notion or saved to DB).")
        return

    print("[*] Summary generated. Pushing to Notion...")
    title = f"{end_date.strftime('%Y%m%d')}_weekly"
    notion_url = create_summary_page(title, summary, end_date_str=end_date_str)

    print(f"[*] Pushed to Notion. URL: {notion_url}")

    if notion_url:
        print("[*] Sending notifications...")
        send_notifications(title, notion_url)

    print("[*] Saving to local database...")
    save_report(
        task_type="Weekly",
        start_date=start_date_str,
        end_date=end_date_str,
        theme="",
        summary_content=summary,
        notion_url=notion_url,
    )
    print("[*] Workflow complete!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate weekly summary report from Notion daily logs.")
    parser.add_argument("--days", type=int, default=5, help="Number of past days to include (default: 5)")
    parser.add_argument("--start", dest="start_date", help="Start date in YYYY-MM-DD format")
    parser.add_argument("--end", dest="end_date", help="End date in YYYY-MM-DD format")
    parser.add_argument("--model", dest="model_name", help="Local LLM model ID override")
    parser.add_argument("--dry-run", action="store_true", help="Print summary without pushing to Notion")
    args = parser.parse_args()

    run_weekly_report_workflow(
        days=args.days,
        start_date_str=args.start_date,
        end_date_str=args.end_date,
        model_name=args.model_name,
        dry_run=args.dry_run,
    )
