"""Asana task adapter (REST API)."""
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.services.task_adapters.base import CreatedTask, TaskAdapter

ASANA_API_BASE = "https://app.asana.com/api/1.0"


class AsanaAdapter(TaskAdapter):
    def __init__(self):
        settings = get_settings()
        if not all([settings.asana_access_token, settings.asana_project_gid]):
            raise RuntimeError("Asana integration not fully configured")
        self.token = settings.asana_access_token
        self.project_gid = settings.asana_project_gid

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
    def create_task(self, description: str, owner: str | None, due_date: str | None, priority: str) -> CreatedTask:
        body = {
            "data": {
                "name": description[:255],
                "notes": f"Priority: {priority}\nOwner (from meeting): {owner or 'unassigned'}",
                "projects": [self.project_gid],
            }
        }
        if due_date:
            body["data"]["due_on"] = due_date
        headers = {"Authorization": f"Bearer {self.token}"}
        with httpx.Client(timeout=20) as client:
            resp = client.post(f"{ASANA_API_BASE}/tasks", headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()["data"]
            return CreatedTask(task_id=data["gid"], task_url=f"https://app.asana.com/0/{self.project_gid}/{data['gid']}")
