import os
import requests
from dotenv import load_dotenv

load_dotenv()

LOCAL_LLM_BASE_URL = os.getenv("LOCAL_LLM_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
LOCAL_LLM_MODEL = os.getenv("LOCAL_LLM_MODEL", "meta/muse-glimmer-1.5")
LOCAL_LLM_API_KEY = os.getenv("LOCAL_LLM_API_KEY", "lm-studio")
LOCAL_LLM_TIMEOUT = int(os.getenv("LOCAL_LLM_TIMEOUT") or 300)
LOCAL_LLM_MAX_TOKENS = int(os.getenv("LOCAL_LLM_MAX_TOKENS") or 4096)


def get_default_model_name():
    return LOCAL_LLM_MODEL


def list_local_models(base_url=None, api_key=None):
    """Query the local OpenAI-compatible server for available chat models."""
    url = (base_url or LOCAL_LLM_BASE_URL).rstrip("/")
    token = api_key or LOCAL_LLM_API_KEY
    headers = {"Authorization": f"Bearer {token}"}
    try:
        resp = requests.get(f"{url}/models", headers=headers, timeout=5)
        resp.raise_for_status()
        models = [
            m.get("id")
            for m in resp.json().get("data", [])
            if m.get("id") and "embedding" not in m.get("id", "").lower()
        ]
        if LOCAL_LLM_MODEL in models:
            models.remove(LOCAL_LLM_MODEL)
            models.insert(0, LOCAL_LLM_MODEL)
        return models or [LOCAL_LLM_MODEL]
    except requests.RequestException:
        return [LOCAL_LLM_MODEL]


class LLMProcessor:
    """Client for a local OpenAI-compatible LLM server (e.g., LM Studio)."""

    def __init__(self, model_name=None, base_url=None, api_key=None, timeout=None, max_tokens=None):
        self.model_name = model_name or LOCAL_LLM_MODEL
        self.base_url = (base_url or LOCAL_LLM_BASE_URL).rstrip("/")
        self.api_key = api_key or LOCAL_LLM_API_KEY
        self.timeout = timeout or LOCAL_LLM_TIMEOUT
        self.max_tokens = max_tokens or LOCAL_LLM_MAX_TOKENS

    def check_connection(self):
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            resp = requests.get(f"{self.base_url}/models", headers=headers, timeout=10)
            resp.raise_for_status()
            model_ids = [m.get("id") for m in resp.json().get("data", [])]
            if model_ids and self.model_name not in model_ids:
                print(
                    f"[Warn] Model '{self.model_name}' not listed in {self.base_url}/models. "
                    f"Available: {model_ids}"
                )
        except requests.RequestException as e:
            raise RuntimeError(
                f"無法連線至地端 LLM 伺服器 ({self.base_url})，請確認 LM Studio Local Server 已啟動。詳細錯誤: {e}"
            ) from e

    def generate_summary(self, daily_records, task_type, theme=""):
        self.check_connection()

        context_text = ""
        for record in daily_records:
            context_text += f"\n--- Date: {record['date']} ---\n{record['content']}\n"

        sys_prompt = (
            "你是一個專業的助理，擅長分析和整理個人的工作日誌與生活紀錄。\n"
            "目前的背景資訊：\n"
            "使用者在 acer 從事癌症疫苗相關的開發工作與生物資訊研究。\n"
            "身兼生物資訊工程師、資料科學家和機器學習工程師，工作範圍也包含管理兩台 server。\n"
            "請「務必」以繁體中文撰寫所有回應，並將最後的結果排版為 Markdown 格式。"
        )

        if task_type == "Weekly":
            user_prompt = (
                "請幫我分析以下這幾天的日誌紀錄，並產生一份「週報告」。\n"
                "請務必將內容嚴格區分為兩大類別：【工作內容】與【Side Project】。\n\n"
                "【工作內容】需要包含（例如 acer 開發相關、生資處理、server 管理等日常工作事項）：\n"
                "- 本週進度總結與每天大概做了哪些事項。\n"
                "- 列出完成了哪些項目，以及完成到什麼程度（提供細項）。\n"
                "- 未來可以持續怎麼做或優化。\n"
                "- 下週預計要完成的目標。\n\n"
                "【Side Project】需要包含（非日常工作的個人專案，例如 portrait、notion_integrator 等）：\n"
                "- 目前特定專案進行到什麼程度。\n"
                "- 有哪些可能的發想可以繼續進行。\n"
                "- 假設要持續往後開發，未來該怎麼優化、應學習哪些新東西，或是推薦可能需要閱讀什麼文獻。\n\n"
                "請完全以繁體中文 (Traditional Chinese) 和 Markdown 格式輸出。\n\n"
                f"日誌內容：\n{context_text}"
            )
        elif task_type == "Standup":
            user_prompt = (
                "請幫我分析昨天的日誌紀錄，並產生一份「敏捷開發戰會報告 (Daily Standup Report)」。\n"
                "請務必包含以下三個段落：\n"
                "1. **昨日完成事項 (Yesterday)**：根據日誌總結昨天完成了哪些進度。\n"
                "2. **今日預計事項 (Today)**：根據昨天的進度與未完成項目進行合理推斷與規劃。\n"
                "3. **目前阻礙 (Blockers)**：是否有遇到什麼困難或需要協助的地方 (如果沒有請寫無)。\n\n"
                "請限定使用繁體中文，並以 Markdown 格式輸出。\n\n"
                f"日誌內容：\n{context_text}"
            )
        elif task_type == "Monthly":
            user_prompt = (
                "請幫我分析以下這個月的日誌紀錄，並產生一份「月報告」。"
                "請限定使用繁體中文，以宏觀的角度總結這個月的重點成就與趨勢，並以 Markdown 格式呈現。\n\n"
                f"日誌內容：\n{context_text}"
            )
        elif task_type == "Custom":
            user_prompt = (
                f"請幫我分析以下的日誌紀錄，並專注於「{theme}」這個特定主題進行總結與報告。"
                "請限定使用繁體中文，並以 Markdown 格式呈現。\n\n"
                f"日誌內容：\n{context_text}"
            )
        else:
            user_prompt = f"請限定使用繁體中文總結以下資料，並以 Markdown 格式呈現：\n{context_text}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": self.max_tokens,
        }
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]
