import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from script.daily_integrate import compute_task_hash, resolve_project_route, run_daily_integrate
from utils import notion_api


class _FakeResp:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


class TestDailyIntegrateAndNotionApi(unittest.TestCase):
    def test_create_summary_page_appends_over_100_blocks(self):
        long_content = "\n\n".join(f"Paragraph {i}" for i in range(135))
        post_calls = []
        patch_calls = []

        def fake_post(url, headers=None, json=None, timeout=None):
            post_calls.append(json)
            return _FakeResp(200, {"id": "page-abc", "url": "https://notion.so/page-abc"})

        def fake_patch(url, headers=None, json=None, timeout=None):
            patch_calls.append((url, json))
            return _FakeResp(200, {"results": []})

        with patch.object(notion_api, "NOTION_TOKEN", "ntn_fake_valid"), \
             patch.object(notion_api, "DATABASE_ID", "db_fake_valid"), \
             patch.object(notion_api.requests, "post", side_effect=fake_post), \
             patch.object(notion_api.requests, "patch", side_effect=fake_patch):
            url = notion_api.create_summary_page("20261222_weekly", long_content, end_date_str="2026-12-22")

        self.assertEqual(url, "https://notion.so/page-abc")
        self.assertEqual(len(post_calls), 1)
        self.assertEqual(len(post_calls[0]["children"]), 100)
        self.assertEqual(len(patch_calls), 1)
        self.assertEqual(len(patch_calls[0][1]["children"]), 35)

    def test_build_project_task_properties_maps_status_and_select(self):
        schema = {
            "Name": {"type": "title"},
            "Date": {"type": "date"},
            "Status": {
                "type": "status",
                "status": {"options": [{"name": "need to prepare"}, {"name": "In progress"}, {"name": "Done"}]},
            },
            "Details": {"type": "rich_text"},
            "Feedback": {"type": "rich_text"},
            "Source_Daily": {"type": "url"},
        }
        task = {
            "name": "GTC demo 的狀況",
            "date": "2026-12-22",
            "status": "In progress",
            "text": "部署的模型需要準備",
            "feedback": "12/22 週會討論",
            "row_url": "https://app.notion.com/p/43ea243219e58079b745faa4e18cb52a",
        }
        props = notion_api.build_project_task_properties(schema, task)
        self.assertEqual(props["Name"]["title"][0]["text"]["content"], "GTC demo 的狀況")
        self.assertEqual(props["Date"]["date"]["start"], "2026-12-22")
        self.assertEqual(props["Status"]["status"]["name"], "In progress")
        self.assertEqual(props["Details"]["rich_text"][0]["text"]["content"], "部署的模型需要準備")
        self.assertEqual(props["Feedback"]["rich_text"][0]["text"]["content"], "12/22 週會討論")
        self.assertEqual(props["Source_Daily"]["url"], task["row_url"])

    def test_resolve_project_route_aliases_and_unbound(self):
        routes = {
            "projects": {
                "2027_GTC_demo": {"target_database_id": "db-gtc", "aliases": ["GTC_demo"]},
                "鴻海研究院": {"target_database_id": "db-hh", "aliases": []},
            }
        }
        key, cfg = resolve_project_route("gtc_demo", routes)
        self.assertEqual(key, "2027_GTC_demo")
        self.assertEqual(cfg["target_database_id"], "db-gtc")

        key2, cfg2 = resolve_project_route("BrandNewProject", routes)
        self.assertIsNone(key2)
        self.assertIsNone(cfg2)

    def test_run_daily_integrate_idempotent_upsert(self):
        with TemporaryDirectory() as tmp:
            routes_file = Path(tmp) / "routes.json"
            db_file = Path(tmp) / "history.db"
            routes_file.write_text(
                json.dumps(
                    {
                        "projects": {
                            "2027_GTC_demo": {
                                "project_name": "2027_GTC_demo",
                                "target_database_id": "db-gtc",
                                "aliases": ["2027_GTC_demo"],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            sample_tasks = [
                {
                    "row_id": "row-1",
                    "row_url": "https://app.notion.com/p/row1",
                    "daily_page_id": "daily-1",
                    "daily_page_title": "20261222_daily",
                    "daily_page_url": "https://app.notion.com/p/daily1",
                    "date": "2026-12-22",
                    "name": "GTC demo 的狀況",
                    "project_tag": "2027_GTC_demo",
                    "status": "In progress",
                    "text": "初始內容",
                    "feedback": "",
                    "row_body": "",
                },
                {
                    "row_id": "row-2",
                    "row_url": "https://app.notion.com/p/row2",
                    "daily_page_id": "daily-1",
                    "daily_page_title": "20261222_daily",
                    "daily_page_url": "https://app.notion.com/p/daily1",
                    "date": "2026-12-22",
                    "name": "新專案任務",
                    "project_tag": "UnmappedTag",
                    "status": "Not started",
                    "text": "尚未綁定",
                    "feedback": "",
                    "row_body": "",
                },
            ]

            upsert_calls = []

            def fake_upsert(db_id, task, existing_target_page_id=None, polished_details=None):
                upsert_calls.append((db_id, task["row_id"], existing_target_page_id))
                action = "updated" if existing_target_page_id else "created"
                return {"page_id": existing_target_page_id or "target-page-1", "url": "https://notion.so/t1", "action": action}

            with patch("script.daily_integrate.fetch_daily_task_rows", return_value=sample_tasks), \
                 patch("script.daily_integrate.upsert_project_task", side_effect=fake_upsert):
                # 1st run: creates row-1, flags row-2 unbound
                r1 = run_daily_integrate(
                    "2026-12-22", "2026-12-22", notify=False, routes_path=str(routes_file), db_path=str(db_file)
                )
                self.assertEqual((r1["created"], r1["updated"], r1["skipped"]), (1, 0, 0))
                self.assertEqual(len(r1["unbound"]), 1)

                # 2nd run (unchanged): skips row-1
                r2 = run_daily_integrate(
                    "2026-12-22", "2026-12-22", notify=False, routes_path=str(routes_file), db_path=str(db_file)
                )
                self.assertEqual((r2["created"], r2["updated"], r2["skipped"]), (0, 0, 1))

                # 3rd run (modified text): updates existing target-page-1
                sample_tasks[0]["text"] = "更新後的進度"
                r3 = run_daily_integrate(
                    "2026-12-22", "2026-12-22", notify=False, routes_path=str(routes_file), db_path=str(db_file)
                )
                self.assertEqual((r3["created"], r3["updated"], r3["skipped"]), (0, 1, 0))
                self.assertEqual(upsert_calls[-1], ("db-gtc", "row-1", "target-page-1"))


if __name__ == "__main__":
    unittest.main()
