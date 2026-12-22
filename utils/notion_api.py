import os
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

NOTION_TOKEN = os.getenv("NOTION_API_KEY", "")
DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")
REQUEST_TIMEOUT = 30

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28",
}

TEXT_BLOCK_TYPES = {
    "paragraph",
    "bulleted_list_item",
    "numbered_list_item",
    "heading_1",
    "heading_2",
    "heading_3",
    "to_do",
    "toggle",
    "quote",
    "callout",
    "code",
}


def check_config():
    placeholders = {"", "ntn_your_api_key_here", "your_notion_api_key_here"}
    if NOTION_TOKEN.strip() in placeholders:
        raise ValueError("Please provide a valid NOTION_API_KEY in .env")
    if DATABASE_ID.strip() in {"", "your_database_id_here"}:
        raise ValueError("Please provide a valid NOTION_DATABASE_ID in .env")


def get_page_content(page_id):
    """Fetch all text blocks from a Notion page (with pagination support)."""
    url = f"https://api.notion.com/v1/blocks/{page_id}/children"
    text_lines = []
    start_cursor = None

    while True:
        params = {"page_size": 100}
        if start_cursor:
            params["start_cursor"] = start_cursor

        response = requests.get(url, headers=HEADERS, params=params, timeout=REQUEST_TIMEOUT)
        if response.status_code != 200:
            print(f"Error fetching page blocks ({page_id}): {response.text}")
            break

        payload = response.json()
        for block in payload.get("results", []):
            block_type = block.get("type")
            if block_type in TEXT_BLOCK_TYPES:
                rich_texts = block.get(block_type, {}).get("rich_text", [])
                line = "".join(rt.get("plain_text", "") for rt in rich_texts)
                if block_type == "to_do":
                    checked = block.get("to_do", {}).get("checked", False)
                    prefix = "[x] " if checked else "[ ] "
                    line = prefix + line
                if line:
                    text_lines.append(line)

        if not payload.get("has_more"):
            break
        start_cursor = payload.get("next_cursor")

    return "\n".join(text_lines) + ("\n" if text_lines else "")


def fetch_daily_pages(start_date_str, end_date_str):
    """Fetch all *_daily Notion pages within [start_date_str, end_date_str]."""
    check_config()
    url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"

    end_date_obj = datetime.strptime(end_date_str, "%Y-%m-%d")
    next_day_str = (end_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")

    results = []
    start_cursor = None

    while True:
        query_data = {
            "filter": {
                "and": [
                    {"property": "Date", "date": {"on_or_after": start_date_str}},
                    {"property": "Date", "date": {"before": next_day_str}},
                ]
            },
            "page_size": 100,
        }
        if start_cursor:
            query_data["start_cursor"] = start_cursor

        response = requests.post(url, headers=HEADERS, json=query_data, timeout=REQUEST_TIMEOUT)
        if response.status_code != 200:
            print(f"Error fetching from Notion: {response.text}")
            return []

        payload = response.json()
        results.extend(payload.get("results", []))
        if not payload.get("has_more"):
            break
        start_cursor = payload.get("next_cursor")

    daily_records = []
    for page in results:
        try:
            title = page["properties"]["Name"]["title"][0]["plain_text"]
        except (KeyError, IndexError):
            title = "Untitled"

        if "_daily" not in title.lower():
            continue

        content = get_page_content(page["id"])

        try:
            page_date = page["properties"]["Date"]["date"]["start"]
        except Exception:
            page_date = "Unknown Date"

        daily_records.append(
            {
                "title": title,
                "date": page_date,
                "content": content,
                "url": page["url"],
            }
        )

    return sorted(daily_records, key=lambda x: x["date"])


def create_summary_page(title, content_text, end_date_str=None):
    """Create a summary page in the configured Notion database."""
    check_config()
    url = "https://api.notion.com/v1/pages"

    paragraphs = content_text.split("\n\n")
    blocks = []
    chunk_len = 2000
    for p in paragraphs:
        if not p.strip():
            continue
        for i in range(0, len(p), chunk_len):
            chunk = p[i : i + chunk_len]
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"text": {"content": chunk}}]},
                }
            )

    blocks = blocks[:100]
    date_str = end_date_str if end_date_str else datetime.now().strftime("%Y-%m-%d")

    new_page_data = {
        "parent": {"database_id": DATABASE_ID},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Date": {"date": {"start": date_str}},
        },
        "children": blocks,
    }

    response = requests.post(url, headers=HEADERS, json=new_page_data, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200:
        return response.json().get("url", "")
    print(f"Error creating Notion page: {response.text}")
    return ""
