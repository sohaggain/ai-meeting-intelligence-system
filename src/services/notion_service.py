"""
Notion integration — creates a summary page per meeting.

This is treated as a lower-risk, append-only write (creating a new page,
never mutating existing content), so it runs automatically as part of the
pipeline without requiring human approval — unlike external task creation
(Jira/Asana), which is gated behind approval. See ApprovalRequest.

Failures here are logged and do NOT block Slack notification or the rest
of the pipeline (independent failure modes).
"""
import logging

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings

logger = logging.getLogger(__name__)

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


class NotionServiceError(Exception):
    pass


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def create_meeting_page(
    title: str,
    executive_summary: str,
    key_decisions: list[str],
    action_items: list[dict],
) -> str:
    """Creates a Notion page under the configured database. Returns the page URL."""
    settings = get_settings()
    if not settings.notion_api_key or not settings.notion_database_id:
        raise NotionServiceError("Notion integration not configured (NOTION_API_KEY / NOTION_DATABASE_ID)")

    children = [
        {"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"text": {"content": "Summary"}}]}},
        {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"text": {"content": executive_summary}}]}},
    ]
    if key_decisions:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"text": {"content": "Key Decisions"}}]}})
        for d in key_decisions:
            children.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"text": {"content": d}}]}})
    if action_items:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"text": {"content": "Action Items"}}]}})
        for item in action_items:
            label = f"{item['description']} (owner: {item.get('owner') or 'unassigned'}, due: {item.get('due_date') or 'n/a'})"
            children.append({"object": "block", "type": "to_do", "to_do": {"rich_text": [{"text": {"content": label}}], "checked": False}})

    payload = {
        "parent": {"database_id": settings.notion_database_id},
        "properties": {"Name": {"title": [{"text": {"content": title[:200]}}]}},
        "children": children,
    }
    headers = {
        "Authorization": f"Bearer {settings.notion_api_key}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=20) as client:
        resp = client.post(f"{NOTION_API_BASE}/pages", headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("url", "")
