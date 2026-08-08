"""Jira Cloud task adapter (REST API v3)."""
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.services.task_adapters.base import CreatedTask, TaskAdapter

_PRIORITY_MAP = {"low": "Low", "medium": "Medium", "high": "High"}


class JiraAdapter(TaskAdapter):
    def __init__(self):
        settings = get_settings()
        if not all([settings.jira_base_url, settings.jira_email, settings.jira_api_token, settings.jira_project_key]):
            raise RuntimeError("Jira integration not fully configured")
        self.base_url = settings.jira_base_url.rstrip("/")
        self.auth = (settings.jira_email, settings.jira_api_token)
        self.project_key = settings.jira_project_key

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
    def create_task(self, description: str, owner: str | None, due_date: str | None, priority: str) -> CreatedTask:
        payload = {
            "fields": {
                "project": {"key": self.project_key},
                "summary": description[:255],
                "description": {
                    "type": "doc", "version": 1,
                    "content": [{"type": "paragraph", "content": [{"type": "text", "text": description}]}],
                },
                "issuetype": {"name": "Task"},
            }
        }
        if due_date:
            payload["fields"]["duedate"] = due_date
        with httpx.Client(timeout=20) as client:
            resp = client.post(f"{self.base_url}/rest/api/3/issue", auth=self.auth, json=payload)
            resp.raise_for_status()
            key = resp.json()["key"]
            return CreatedTask(task_id=key, task_url=f"{self.base_url}/browse/{key}")
