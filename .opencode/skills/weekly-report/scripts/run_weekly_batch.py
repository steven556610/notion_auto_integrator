"""Weekly-report batch runner for the weekly-report skill.

Spec format: DATA_START:DATA_END:STORE_DATE (YYYY-MM-DD), repeatable via --spec.
Example:
    conda run -n notion_integrator python \
        .opencode/skills/weekly-report/scripts/run_weekly_batch.py \
        --dry-run \
        --spec 2026-11-30:2026-12-04:2026-12-05 \
        --spec 2026-12-07:2026-12-11:2026-12-12

Per spec: wait for Notion connectivity -> skip if the store page already
exists -> fetch_daily_pages -> LLM Weekly summary -> (dry-run: print only)
create_summary_page with end_date_str=STORE_DATE -> save_report ->
send_notifications. Empty summaries are never written back.
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from pathlib import Path

# Locate the project root (the ancestor containing utils/notion_api.py),
# regardless of where this skill script is invoked from.
def _project_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "utils" / "notion_api.py").is_file():
            return parent
    raise RuntimeError("project root with utils/notion_api.py not found above skill script")

sys.path.insert(0, str(_project_root()))

import requests  # noqa: E402

from utils.notion_api import (  # noqa: E402
    DATABASE_ID,
    HEADERS,
    check_config,
    create_summary_page,
    fetch_daily_pages,
)
from utils.llm_processor import LLMProcessor, get_default_model_name  # noqa: E402
from utils.db_manager import init_db, save_report  # noqa: E402
from utils.notifier import send_notifications  # noqa: E402


def notion_reachable() -> bool:
    try:
        r = requests.get("https://api.notion.com/v1/users/me", headers=HEADERS, timeout=10)
        return r.status_code in (200, 401)  # any HTTP response means the path works
    except Exception as exc:
        print(f"  notion unreachable: {type(exc).__name__}", flush=True)
        return False


def existing_store_page(store_date: str):
    title = f"{store_date.replace('-', '')}_weekly"
    try:
        r = requests.post(
            f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
            headers=HEADERS,
            json={"filter": {"property": "Name", "title": {"contains": title}}, "page_size": 10},
            timeout=30,
        )
        if r.status_code != 200:
            return None
        for page in r.json().get("results", []):
            try:
                t = page["properties"]["Name"]["title"][0]["plain_text"]
            except Exception:
                continue
            if t == title:
                return page.get("url", "")
    except Exception as exc:
        print(f"  existing-page check failed ({type(exc).__name__}), continuing", flush=True)
    return None


def parse_spec(raw: str) -> tuple[str, str, str]:
    parts = raw.split(":")
    if len(parts) != 3 or any(not p for p in parts):
        raise ValueError(f"bad --spec {raw!r} (expected YYYY-MM-DD:YYYY-MM-DD:YYYY-MM-DD)")
    return parts[0], parts[1], parts[2]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate weekly reports with explicit store dates.")
    parser.add_argument("--spec", action="append", required=True,
                        help="DATA_START:DATA_END:STORE_DATE (repeatable)")
    parser.add_argument("--dry-run", action="store_true", help="Generate only; do not write/notify/save")
    parser.add_argument("--no-notify", action="store_true", help="Write pages but skip LINE/email notifications")
    parser.add_argument("--wait-minutes", type=int, default=60,
                        help="Max time to wait for api.notion.com connectivity (default: 60)")
    args = parser.parse_args(argv)

    specs = [parse_spec(s) for s in args.spec]
    init_db()

    print(f"[*] Waiting for api.notion.com (retry every 30s, up to {args.wait_minutes} min)...", flush=True)
    for attempt in range(args.wait_minutes * 2 + 1):
        if notion_reachable():
            print(f"[*] Notion reachable after {attempt} retries.", flush=True)
            break
        time.sleep(30)
    else:
        print("[!] Notion still unreachable. Aborting without changes.", flush=True)
        return 2

    check_config()
    processor = LLMProcessor(model_name=get_default_model_name())
    print(f"[*] Model: {processor.model_name} @ {processor.base_url}", flush=True)

    results = []
    for start, end, store in specs:
        title = f"{store.replace('-', '')}_weekly"
        print(f"\n=== {start}..{end} -> store {store} ({title}) ===", flush=True)
        try:
            existing = existing_store_page(store)
            if existing:
                print(f"  SKIP: already exists -> {existing}", flush=True)
                results.append((title, "skipped-existing", existing))
                continue
            pages = fetch_daily_pages(start, end)
            print(f"  fetched {len(pages)} daily pages", flush=True)
            if not pages:
                print("  FAIL: no daily pages", flush=True)
                results.append((title, "fail-no-pages", "")); continue
            summary = processor.generate_summary(pages, task_type="Weekly")
            print(f"  generated summary: {len(summary or '')} chars", flush=True)
            if not (summary and summary.strip()):
                print("  FAIL: empty summary (check LOCAL_LLM_MAX_TOKENS/timeout)", flush=True)
                results.append((title, "fail-empty-summary", "")); continue
            if args.dry_run:
                print("\n--- DRY RUN SUMMARY ---\n" + summary, flush=True)
                results.append((title, "dry-run", "")); continue
            url = create_summary_page(title, summary, end_date_str=store)
            print(f"  Notion URL: {url or '(EMPTY)'}", flush=True)
            if not url:
                results.append((title, "fail-create", "")); continue
            save_report(task_type="Weekly", start_date=start, end_date=end,
                        theme="", summary_content=summary, notion_url=url)
            if not args.no_notify:
                send_notifications(title, url)
            results.append((title, "OK", url))
        except Exception:
            traceback.print_exc()
            results.append((title, "exception", ""))

    print("\n===== SUMMARY =====", flush=True)
    for title, status, url in results:
        print(f"  {title}: {status} {url}", flush=True)
    return 0 if all(s in ("OK", "skipped-existing", "dry-run") for _, s, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
