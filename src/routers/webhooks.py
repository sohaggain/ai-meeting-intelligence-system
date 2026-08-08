"""Zoom and Slack webhook receivers."""
import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.idempotency import content_hash
from src.core.security import verify_slack_signature, verify_zoom_signature
from src.database import get_db
from src.models import Meeting, MeetingStatus
from src.services.pipeline import apply_approval, process_meeting
from src.services.transcription import fetch_zoom_transcript

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/zoom")
async def zoom_webhook(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    body = await verify_zoom_signature(request)
    event = json.loads(body)

    # Zoom URL validation handshake (required when configuring the webhook endpoint)
    if event.get("event") == "endpoint.url_validation":
        settings = get_settings()
        import hashlib
        import hmac
        plain_token = event["payload"]["plainToken"]
        encrypted = hmac.new(settings.zoom_webhook_secret_token.encode(), plain_token.encode(), hashlib.sha256).hexdigest()
        return {"plainToken": plain_token, "encryptedToken": encrypted}

    if event.get("event") != "recording.completed":
        return {"status": "ignored", "reason": f"unhandled event: {event.get('event')}"}

    payload = event["payload"]["object"]
    meeting_uuid = payload.get("uuid")
    topic = payload.get("topic")
    recording_files = payload.get("recording_files", [])
    transcript_file = next((f for f in recording_files if f.get("file_type") == "TRANSCRIPT"), None)

    if not transcript_file:
        logger.info("Zoom recording %s completed with no transcript file yet; ignoring", meeting_uuid)
        return {"status": "ignored", "reason": "no transcript available"}

    # Note: fetching the download requires a Zoom OAuth access token obtained
    # via server-to-server OAuth (account_id/client_id/client_secret) — that
    # token exchange is not implemented in this MVP; download_token from the
    # webhook payload (Zoom's short-lived recording access token) is used here.
    download_token = payload.get("download_token", "")
    transcript_text = await fetch_zoom_transcript(
        f"{transcript_file['download_url']}?access_token={download_token}", access_token=download_token
    )

    chash = content_hash(meeting_uuid, transcript_text)
    existing = db.query(Meeting).filter_by(content_hash=chash).first()
    if existing:
        return {"status": "duplicate_ignored", "meeting_id": existing.id}

    meeting = Meeting(
        source="zoom", external_meeting_id=meeting_uuid, content_hash=chash,
        title=topic, transcript_text=transcript_text, transcript_source="zoom_transcript",
        status=MeetingStatus.RECEIVED,
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)

    background_tasks.add_task(_process_in_background, meeting.id)
    return {"status": "accepted", "meeting_id": meeting.id}


def _process_in_background(meeting_id: str) -> None:
    from src.database import SessionLocal
    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting:
            process_meeting(db, meeting)
    finally:
        db.close()


@router.post("/slack/interactions")
async def slack_interactions(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    body = await verify_slack_signature(request)
    form = dict(x.split("=", 1) for x in body.decode().split("&") if "=" in x)
    from urllib.parse import unquote_plus
    payload = json.loads(unquote_plus(form.get("payload", "{}")))

    action = payload["actions"][0]
    action_id = action["action_id"]
    meeting_id = action["value"]
    user = payload.get("user", {}).get("username", "unknown")

    meeting = db.get(Meeting, meeting_id)
    if not meeting:
        return {"status": "ignored", "reason": "meeting not found"}

    approved = action_id == "approve_tasks"
    background_tasks.add_task(_apply_approval_bg, meeting_id, approved, user)
    return {"status": "accepted"}


def _apply_approval_bg(meeting_id: str, approved: bool, decided_by: str) -> None:
    from src.database import SessionLocal
    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting:
            apply_approval(db, meeting, approved, decided_by)
    finally:
        db.close()
