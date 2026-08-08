"""
Idempotency helpers.

Two layers of dedup are used:
1. Meeting-level: content_hash = sha256(external_meeting_id + transcript_text)
   prevents reprocessing the same recording/transcript twice (e.g. Zoom
   redelivering a webhook, or a user re-uploading the same file).
2. Action-item-level: item_hash = sha256(description + owner) prevents
   creating duplicate external tasks if the pipeline is retried after
   partially completing (e.g. Notion push succeeded, Jira push crashed,
   and the step is retried).
"""
import hashlib


def content_hash(external_id: str | None, transcript_text: str) -> str:
    raw = f"{external_id or ''}::{transcript_text.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def action_item_hash(description: str, owner: str | None) -> str:
    raw = f"{description.strip().lower()}::{(owner or '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
