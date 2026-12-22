import sqlite3
import os
from datetime import datetime

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DB_PATH = os.path.join(DB_DIR, "history.db")


def init_db(db_path=None):
    target_path = db_path or DB_PATH
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    conn = sqlite3.connect(target_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_type TEXT,
            start_date TEXT,
            end_date TEXT,
            theme TEXT,
            summary_content TEXT,
            notion_url TEXT,
            created_at TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS daily_sync_log (
            source_row_id TEXT NOT NULL,
            target_db_id TEXT NOT NULL,
            target_page_id TEXT NOT NULL,
            target_page_url TEXT,
            project_tag TEXT,
            task_date TEXT,
            task_name TEXT,
            content_hash TEXT,
            synced_at TEXT,
            PRIMARY KEY (source_row_id, target_db_id)
        )
    """)
    conn.commit()
    conn.close()


def save_report(task_type, start_date, end_date, theme, summary_content, notion_url="", db_path=None):
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    cursor = conn.cursor()
    created_at = datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO reports (task_type, start_date, end_date, theme, summary_content, notion_url, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (task_type, start_date, end_date, theme, summary_content, notion_url, created_at))
    conn.commit()
    conn.close()


def get_all_reports(db_path=None):
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM reports ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_synced_task(source_row_id, target_db_id, db_path=None):
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM daily_sync_log WHERE source_row_id = ? AND target_db_id = ?",
        (source_row_id, target_db_id),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def record_synced_task(
    source_row_id,
    target_db_id,
    target_page_id,
    target_page_url="",
    project_tag="",
    task_date="",
    task_name="",
    content_hash="",
    db_path=None,
):
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    cursor = conn.cursor()
    synced_at = datetime.now().isoformat()
    cursor.execute(
        """
        INSERT INTO daily_sync_log (
            source_row_id, target_db_id, target_page_id, target_page_url,
            project_tag, task_date, task_name, content_hash, synced_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_row_id, target_db_id) DO UPDATE SET
            target_page_id = excluded.target_page_id,
            target_page_url = excluded.target_page_url,
            project_tag = excluded.project_tag,
            task_date = excluded.task_date,
            task_name = excluded.task_name,
            content_hash = excluded.content_hash,
            synced_at = excluded.synced_at
        """,
        (
            source_row_id,
            target_db_id,
            target_page_id,
            target_page_url,
            project_tag,
            task_date,
            task_name,
            content_hash,
            synced_at,
        ),
    )
    conn.commit()
    conn.close()


def get_recent_synced_tasks(limit=50, db_path=None):
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM daily_sync_log ORDER BY synced_at DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]
