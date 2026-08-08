"""
Task-creation orchestrator.

Selects the configured adapter (Jira or Asana) via TASK_SYSTEM. Task
creation is idempotent at the ActionItem level (item_hash unique per
meeting) — callers should check for an existing external_task_id before
invoking this, so retries never create duplicate tickets.
"""
from src.config import get_settings
from src.services.task_adapters.asana_adapter import AsanaAdapter
from src.services.task_adapters.base import CreatedTask, TaskAdapter
from src.services.task_adapters.jira_adapter import JiraAdapter


def get_task_adapter() -> TaskAdapter | None:
    settings = get_settings()
    if settings.task_system == "jira":
        return JiraAdapter()
    if settings.task_system == "asana":
        return AsanaAdapter()
    return None


def create_external_task(description: str, owner: str | None, due_date: str | None, priority: str) -> CreatedTask:
    adapter = get_task_adapter()
    if adapter is None:
        raise RuntimeError("No task system configured (TASK_SYSTEM=none)")
    return adapter.create_task(description, owner, due_date, priority)
