"""
Slack integration.

Two responsibilities:
1. Send the human-in-the-loop approval request (interactive message with
   Approve/Reject buttons) before action items are pushed to Jira/Asana.
2. Send completion/failure notifications.

Failures here are logged but never raise into the main pipeline — a Slack
outage should not prevent Notion/Jira/Asana steps from completing
(independent failure modes).
"""
import logging

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings

logger = logging.getLogger(__name__)
SLACK_API_BASE = "https://slack.com/api"


class SlackServiceError(Exception):
    pass


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=6), reraise=True)
def _post_message(channel: str, blocks: list[dict], text_fallback: str) -> dict:
    settings = get_settings()
    if not settings.slack_bot_token:
        raise SlackServiceError("Slack integration not configured (SLACK_BOT_TOKEN)")
    headers = {"Authorization": f"Bearer {settings.slack_bot_token}", "Content-Type": "application/json"}
    payload = {"channel": channel, "blocks": blocks, "text": text_fallback}
    with httpx.Client(timeout=15) as client:
        resp = client.post(f"{SLACK_API_BASE}/chat.postMessage", headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            raise SlackServiceError(f"Slack API error: {data.get('error')}")
        return data


def send_approval_request(meeting_id: str, title: str, action_item_count: int, notion_url: str | None) -> dict:
    settings = get_settings()
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*New meeting analyzed:* {title}\n{action_item_count} action item(s) found."}},
    ]
    if notion_url:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"<{notion_url}|View summary in Notion>"}})
    blocks.append({
        "type": "actions",
        "block_id": f"approval:{meeting_id}",
        "elements": [
            {"type": "button", "text": {"type": "plain_text", "text": "Approve & create tasks"}, "style": "primary",
             "action_id": "approve_tasks", "value": meeting_id},
            {"type": "button", "text": {"type": "plain_text", "text": "Reject"}, "style": "danger",
             "action_id": "reject_tasks", "value": meeting_id},
        ],
    })
    return _post_message(settings.slack_notification_channel, blocks, f"Meeting analyzed: {title}")


def send_completion_notification(title: str, created_task_urls: list[str]) -> dict:
    settings = get_settings()
    lines = [f"*Tasks created for:* {title}"] + [f"• {u}" for u in created_task_urls]
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)}}]
    return _post_message(settings.slack_notification_channel, blocks, f"Tasks created for {title}")


def send_failure_notification(title: str, reason: str) -> dict:
    settings = get_settings()
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": f"⚠️ *Meeting needs review:* {title}\nReason: {reason}"}}]
    return _post_message(settings.slack_notification_channel, blocks, f"Meeting needs review: {title}")
