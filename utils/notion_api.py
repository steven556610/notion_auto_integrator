import os
import re
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

NOTION_TOKEN = os.getenv("NOTION_API_KEY", "")
DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")
REQUEST_TIMEOUT = 30
MAX_RICH_TEXT_LEN = 1950
MAX_BLOCKS_PER_REQUEST = 100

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


def check_config(require_database_id=True):
    placeholders = {"", "ntn_your_api_key_here", "your_notion_api_key_here"}
    if NOTION_TOKEN.strip() in placeholders:
        raise ValueError("Please provide a valid NOTION_API_KEY in .env")
    if require_database_id and DATABASE_ID.strip() in {"", "your_database_id_here"}:
        raise ValueError("Please provide a valid NOTION_DATABASE_ID in .env")


def extract_notion_id(url_or_id):
    """Extract a 32-char Notion UUID (without dashes) from a Notion URL or raw ID."""
    text = (url_or_id or "").strip()
    matches = re.findall(r"[0-9a-fA-F]{32}", text.replace("-", ""))
    if matches:
        return matches[-1].lower()
    raise ValueError(f"無法從輸入解析有效的 Notion ID: {url_or_id}")


def _chunk_text(text, max_len=MAX_RICH_TEXT_LEN):
    if not text:
        return []
    return [text[i : i + max_len] for i in range(0, len(text), max_len)]


def _rich_text_to_plain(rich_text_list):
    return "".join(rt.get("plain_text", "") for rt in (rich_text_list or [])).strip()


def _append_blocks_in_batches(block_id, blocks):
    """Append Notion blocks in batches of MAX_BLOCKS_PER_REQUEST (100)."""
    for i in range(0, len(blocks), MAX_BLOCKS_PER_REQUEST):
        batch = blocks[i : i + MAX_BLOCKS_PER_REQUEST]
        resp = requests.patch(
            f"https://api.notion.com/v1/blocks/{block_id}/children",
            headers=HEADERS,
            json={"children": batch},
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Error appending Notion blocks ({resp.status_code}): {resp.text}")


def _list_block_children(block_id):
    url = f"https://api.notion.com/v1/blocks/{block_id}/children"
    blocks = []
    start_cursor = None

    while True:
        params = {"page_size": 100}
        if start_cursor:
            params["start_cursor"] = start_cursor

        response = requests.get(url, headers=HEADERS, params=params, timeout=REQUEST_TIMEOUT)
        if response.status_code != 200:
            print(f"Error fetching page blocks ({block_id}): {response.text}")
            break

        payload = response.json()
        blocks.extend(payload.get("results", []))
        if not payload.get("has_more"):
            break
        start_cursor = payload.get("next_cursor")

    return blocks


def query_database_rows(database_id, filter_obj=None, sorts=None):
    """Query all pages/rows in a Notion database with pagination."""
    check_config(require_database_id=False)
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    results = []
    start_cursor = None

    while True:
        body = {"page_size": 100}
        if filter_obj:
            body["filter"] = filter_obj
        if sorts:
            body["sorts"] = sorts
        if start_cursor:
            body["start_cursor"] = start_cursor

        response = requests.post(url, headers=HEADERS, json=body, timeout=REQUEST_TIMEOUT)
        if response.status_code != 200:
            raise RuntimeError(f"Error querying Notion database ({database_id}): {response.status_code} {response.text}")

        payload = response.json()
        results.extend(payload.get("results", []))
        if not payload.get("has_more"):
            break
        start_cursor = payload.get("next_cursor")

    return results


def retrieve_database(database_id):
    check_config(require_database_id=False)
    resp = requests.get(
        f"https://api.notion.com/v1/databases/{database_id}",
        headers=HEADERS,
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Error retrieving Notion database ({database_id}): {resp.status_code} {resp.text}")
    return resp.json()


def _parse_task_row(row, daily_page_id="", daily_page_title="", daily_page_url="", page_date=""):
    """Extract normalized task fields from a *_daily inline database row."""
    props = row.get("properties") or {}

    name = ""
    project_tag = ""
    status = ""
    text_val = ""
    feedback = ""

    # 1. Title column
    for key, val in props.items():
        if val.get("type") == "title":
            name = _rich_text_to_plain(val.get("title"))
            break

    # 2. Select / Project tag column
    for key, val in props.items():
        if val.get("type") == "select":
            kl = key.strip().lower()
            if kl in {"select", "project", "tag", "專案", "標籤"} or not project_tag:
                sel = val.get("select")
                if sel and sel.get("name"):
                    project_tag = sel["name"].strip()
                if kl in {"select", "project", "tag", "專案", "標籤"}:
                    break

    # 3. Status column
    for key, val in props.items():
        ptype = val.get("type")
        if ptype == "status" and val.get("status"):
            status = (val["status"].get("name") or "").strip()
            break
        if ptype == "select" and key.strip().lower() in {"status", "狀態"} and val.get("select"):
            status = (val["select"].get("name") or "").strip()
            break

    # 4. Text / Details and Feedback columns
    for key, val in props.items():
        if val.get("type") != "rich_text":
            continue
        kl = key.strip().lower()
        content = _rich_text_to_plain(val.get("rich_text"))
        if any(alias in kl for alias in ("feedback", "comment", "回饋", "備註")):
            feedback = content
        elif any(alias in kl for alias in ("text", "detail", "content", "description", "內容", "進度", "說明")) or not text_val:
            text_val = content

    return {
        "row_id": row["id"],
        "row_url": row.get("url", ""),
        "daily_page_id": daily_page_id,
        "daily_page_title": daily_page_title,
        "daily_page_url": daily_page_url,
        "date": page_date,
        "name": name or "Untitled Task",
        "project_tag": project_tag,
        "status": status,
        "text": text_val,
        "feedback": feedback,
    }


def get_page_content(page_id, include_child_databases=True):
    """Fetch all text blocks (and optional inline child_database rows) from a Notion page."""
    blocks = _list_block_children(page_id)
    text_lines = []

    for block in blocks:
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
        elif include_child_databases and block_type == "child_database":
            db_id = block.get("id")
            if not db_id:
                continue
            try:
                rows = query_database_rows(db_id)
            except Exception as exc:
                print(f"[Warn] Could not query child_database {db_id}: {exc}")
                continue
            for row in rows:
                task = _parse_task_row(row)
                tag_part = f"[{task['project_tag']}] " if task["project_tag"] else ""
                status_part = f" ({task['status']})" if task["status"] else ""
                line = f"- {tag_part}{task['name']}{status_part}"
                if task["text"]:
                    line += f"\n  內容：{task['text']}"
                if task["feedback"]:
                    line += f"\n  回饋/備註：{task['feedback']}"
                text_lines.append(line)

    return "\n".join(text_lines) + ("\n" if text_lines else "")


def fetch_daily_pages(start_date_str, end_date_str):
    """Fetch all *_daily Notion pages within [start_date_str, end_date_str]."""
    check_config()
    end_date_obj = datetime.strptime(end_date_str, "%Y-%m-%d")
    next_day_str = (end_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")

    filter_obj = {
        "and": [
            {"property": "Date", "date": {"on_or_after": start_date_str}},
            {"property": "Date", "date": {"before": next_day_str}},
        ]
    }
    try:
        results = query_database_rows(DATABASE_ID, filter_obj=filter_obj)
    except Exception as exc:
        print(f"Error fetching from Notion: {exc}")
        return []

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
                "id": page["id"],
                "title": title,
                "date": page_date,
                "content": content,
                "url": page["url"],
            }
        )

    return sorted(daily_records, key=lambda x: x["date"])


def fetch_daily_task_rows(start_date_str, end_date_str):
    """Fetch structured task rows from child_database tables inside *_daily pages."""
    check_config()
    end_date_obj = datetime.strptime(end_date_str, "%Y-%m-%d")
    next_day_str = (end_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")

    filter_obj = {
        "and": [
            {"property": "Date", "date": {"on_or_after": start_date_str}},
            {"property": "Date", "date": {"before": next_day_str}},
        ]
    }
    pages = query_database_rows(DATABASE_ID, filter_obj=filter_obj)
    tasks = []

    for page in pages:
        try:
            title = page["properties"]["Name"]["title"][0]["plain_text"]
        except (KeyError, IndexError):
            title = "Untitled"

        if "_daily" not in title.lower():
            continue

        try:
            page_date = page["properties"]["Date"]["date"]["start"]
        except Exception:
            page_date = start_date_str

        blocks = _list_block_children(page["id"])
        for block in blocks:
            if block.get("type") != "child_database":
                continue
            db_id = block["id"]
            rows = query_database_rows(db_id)
            for row in rows:
                task = _parse_task_row(
                    row,
                    daily_page_id=page["id"],
                    daily_page_title=title,
                    daily_page_url=page.get("url", ""),
                    page_date=page_date,
                )
                # Skip completely empty placeholder rows
                if task["name"] == "Untitled Task" and not task["project_tag"] and not task["text"]:
                    continue
                task["row_body"] = get_page_content(row["id"], include_child_databases=False).strip()
                tasks.append(task)

    return sorted(tasks, key=lambda t: (t["date"], t["name"]))


def find_child_databases(page_id):
    """Return list of {id, title} for all inline child_database blocks under a page."""
    blocks = _list_block_children(page_id)
    found = []
    for block in blocks:
        if block.get("type") == "child_database":
            found.append(
                {
                    "id": block["id"],
                    "title": (block.get("child_database") or {}).get("title", ""),
                }
            )
    return found


def create_inline_progress_database(parent_page_id, title="Daily Progress Log"):
    """Create a standardized inline Table Database inside a project page."""
    check_config(require_database_id=False)
    payload = {
        "parent": {"type": "page_id", "page_id": parent_page_id},
        "title": [{"type": "text", "text": {"content": title}}],
        "is_inline": True,
        "properties": {
            "Name": {"title": {}},
            "Date": {"date": {}},
            "Status": {
                "select": {
                    "options": [
                        {"name": "need to prepare", "color": "pink"},
                        {"name": "Not started", "color": "default"},
                        {"name": "keep modify", "color": "yellow"},
                        {"name": "In progress", "color": "blue"},
                        {"name": "Done", "color": "green"},
                    ]
                }
            },
            "Details": {"rich_text": {}},
            "Feedback": {"rich_text": {}},
            "Source_Daily": {"url": {}},
        },
    }
    resp = requests.post(
        "https://api.notion.com/v1/databases",
        headers=HEADERS,
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Error creating inline database ({resp.status_code}): {resp.text}")
    return resp.json()


def build_project_task_properties(props_schema, task, details_override=None):
    """Dynamically map a daily task dict onto a target project database's schema."""
    properties = {}
    used = set()

    title_key = next((k for k, v in props_schema.items() if v.get("type") == "title"), None)
    if not title_key:
        raise ValueError("Target project database has no title property.")
    properties[title_key] = {"title": [{"text": {"content": task["name"][:MAX_RICH_TEXT_LEN]}}]}
    used.add(title_key)

    def _find_prop(prop_type, aliases):
        for k, v in props_schema.items():
            if k in used or v.get("type") != prop_type:
                continue
            if k.strip().lower() in aliases:
                return k
        for k, v in props_schema.items():
            if k in used or v.get("type") != prop_type:
                continue
            kl = k.strip().lower()
            if any(a in kl for a in aliases):
                return k
        return None

    # Date
    if task.get("date") and re.match(r"^\d{4}-\d{2}-\d{2}", task["date"]):
        date_key = _find_prop("date", {"date", "日期"})
        if date_key:
            properties[date_key] = {"date": {"start": task["date"][:10]}}
            used.add(date_key)

    # Status (supports both Notion `status` and `select` types)
    if task.get("status"):
        status_key = _find_prop("status", {"status", "狀態"})
        if status_key:
            valid_opts = [o.get("name", "") for o in (props_schema[status_key].get("status") or {}).get("options", [])]
            matched = next((o for o in valid_opts if o.lower() == task["status"].lower()), None)
            if matched:
                properties[status_key] = {"status": {"name": matched}}
                used.add(status_key)
        else:
            sel_status_key = _find_prop("select", {"status", "狀態"})
            if sel_status_key:
                properties[sel_status_key] = {"select": {"name": task["status"].replace(",", "")[:80]}}
                used.add(sel_status_key)

    # Details / Text
    details_text = details_override if details_override is not None else task.get("text", "")
    if details_text:
        det_key = _find_prop("rich_text", {"details", "text", "content", "description", "內容", "進度", "說明"})
        if det_key:
            properties[det_key] = {"rich_text": [{"text": {"content": details_text[:MAX_RICH_TEXT_LEN]}}]}
            used.add(det_key)

    # Feedback
    if task.get("feedback"):
        fb_key = _find_prop("rich_text", {"feedback", "feedback and comment", "comment", "回饋", "備註"})
        if fb_key:
            properties[fb_key] = {"rich_text": [{"text": {"content": task["feedback"][:MAX_RICH_TEXT_LEN]}}]}
            used.add(fb_key)

    # Source URL
    source_url = task.get("row_url") or task.get("daily_page_url") or ""
    if source_url.startswith(("http://", "https://")):
        url_key = _find_prop("url", {"source_daily", "source daily", "source", "daily", "url", "link", "來源"})
        if url_key:
            properties[url_key] = {"url": source_url}
            used.add(url_key)

    return properties


def build_project_task_blocks(task, polished_details=None):
    """Build full Notion blocks for a synced project progress entry."""
    meta_lines = [
        f"日期：{task.get('date') or 'N/A'}",
        f"專案標籤：{task.get('project_tag') or 'N/A'}",
        f"狀態：{task.get('status') or 'N/A'}",
        f"來源日誌：{task.get('daily_page_title') or 'N/A'}",
    ]
    if task.get("row_url"):
        meta_lines.append(f"來源連結：{task['row_url']}")

    blocks = [
        {
            "object": "block",
            "type": "callout",
            "callout": {
                "icon": {"type": "emoji", "emoji": "📌"},
                "rich_text": [{"type": "text", "text": {"content": "\n".join(meta_lines)[:MAX_RICH_TEXT_LEN]}}],
            },
        }
    ]

    if polished_details:
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": "AI 整理摘要"}}]},
            }
        )
        for chunk in _chunk_text(polished_details):
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]},
                }
            )

    if task.get("text"):
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": "當日執行內容"}}]},
            }
        )
        for para in task["text"].split("\n"):
            if not para.strip():
                continue
            for chunk in _chunk_text(para):
                blocks.append(
                    {
                        "object": "block",
                        "type": "paragraph",
                        "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]},
                    }
                )

    if task.get("feedback"):
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": "Feedback / 備註"}}]},
            }
        )
        for chunk in _chunk_text(task["feedback"]):
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]},
                }
            )

    if task.get("row_body"):
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": "延伸子筆記"}}]},
            }
        )
        for chunk in _chunk_text(task["row_body"]):
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]},
                }
            )

    return blocks


def find_existing_project_task(database_id, props_schema, source_url):
    """Find an already-synced task row in target project database by Source_Daily URL."""
    if not source_url or not source_url.startswith(("http://", "https://")):
        return None
    url_key = next(
        (
            k
            for k, v in props_schema.items()
            if v.get("type") == "url" and k.strip().lower() in {"source_daily", "source daily", "source", "url", "來源"}
        ),
        None,
    )
    if not url_key:
        return None
    try:
        rows = query_database_rows(database_id, filter_obj={"property": url_key, "url": {"equals": source_url}})
        if rows:
            return {"id": rows[0]["id"], "url": rows[0].get("url", "")}
    except Exception:
        return None
    return None


def upsert_project_task(database_id, task, existing_target_page_id=None, polished_details=None):
    """Create or update a task row inside a target project's inline database."""
    db_info = retrieve_database(database_id)
    props_schema = db_info.get("properties") or {}
    properties = build_project_task_properties(props_schema, task, details_override=polished_details)

    target_page_id = existing_target_page_id
    if not target_page_id:
        source_url = task.get("row_url") or task.get("daily_page_url") or ""
        found = find_existing_project_task(database_id, props_schema, source_url)
        if found:
            target_page_id = found["id"]

    if target_page_id:
        resp = requests.patch(
            f"https://api.notion.com/v1/pages/{target_page_id}",
            headers=HEADERS,
            json={"properties": properties},
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code == 200:
            data = resp.json()
            return {"page_id": data["id"], "url": data.get("url", ""), "action": "updated"}
        if resp.status_code != 404:
            raise RuntimeError(f"Error updating project task ({resp.status_code}): {resp.text}")

    blocks = build_project_task_blocks(task, polished_details=polished_details)
    first_batch = blocks[:MAX_BLOCKS_PER_REQUEST]
    remaining = blocks[MAX_BLOCKS_PER_REQUEST:]

    resp = requests.post(
        "https://api.notion.com/v1/pages",
        headers=HEADERS,
        json={
            "parent": {"database_id": database_id},
            "properties": properties,
            "children": first_batch,
        },
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Error creating project task ({resp.status_code}): {resp.text}")

    created = resp.json()
    page_id = created["id"]
    if remaining:
        _append_blocks_in_batches(page_id, remaining)
    return {"page_id": page_id, "url": created.get("url", ""), "action": "created"}


def create_summary_page(title, content_text, end_date_str=None):
    """Create a summary page in the configured Notion database (supports >100 blocks via batch append)."""
    check_config()
    url = "https://api.notion.com/v1/pages"

    paragraphs = content_text.split("\n\n")
    blocks = []
    for p in paragraphs:
        if not p.strip():
            continue
        for chunk in _chunk_text(p, max_len=2000):
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"text": {"content": chunk}}]},
                }
            )

    first_batch = blocks[:MAX_BLOCKS_PER_REQUEST]
    remaining = blocks[MAX_BLOCKS_PER_REQUEST:]
    date_str = end_date_str if end_date_str else datetime.now().strftime("%Y-%m-%d")

    new_page_data = {
        "parent": {"database_id": DATABASE_ID},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Date": {"date": {"start": date_str}},
        },
        "children": first_batch,
    }

    response = requests.post(url, headers=HEADERS, json=new_page_data, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        print(f"Error creating Notion page: {response.text}")
        return ""

    created = response.json()
    page_id = created["id"]
    if remaining:
        try:
            _append_blocks_in_batches(page_id, remaining)
        except Exception as exc:
            print(f"[Warn] Summary page created ({page_id}), but failed to append remaining blocks: {exc}")

    return created.get("url", "")
