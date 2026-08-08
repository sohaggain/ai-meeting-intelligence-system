"""
Pipeline orchestrator.

This is the deterministic control-flow layer described in the AI
architecture docs: Claude is invoked once, for extraction only, and every
subsequent action (Notion write, approval request, Slack notify, task
creation) is plain Python driven off VALIDATED Pydantic data — the LLM
never decides what gets written where.

Step outcomes are recorded independently in ProcessingLog so a failure in
one integration is visible without masking success in another.
"""
import logging

from sqlalchemy.orm import Session

from src.core.idempotency import action_item_hash
from src.models import ActionItem, ApprovalRequest, ApprovalStatus, Meeting, MeetingStatus, ProcessingLog
from src.services import notion_service, slack_service
from src.services.ai_processor import AIProcessingError, analyze_transcript
from src.services.task_service import create_external_task

logger = logging.getLogger(__name__)


def _log(db: Session, meeting: Meeting, step: str, status: str, detail: str = "") -> None:
    db.add(ProcessingLog(meeting_id=meeting.id, step=step, status=status, detail=detail[:2000]))
    db.commit()


def process_meeting(db: Session, meeting: Meeting) -> Meeting:
    """
    Runs AI extraction -> Notion push -> approval request.
    Fails closed: any AI failure marks the meeting NEEDS_REVIEW and stops.
    """
    meeting.status = MeetingStatus.PROCESSING
    db.commit()

    # Step 1: AI extraction (the only step allowed to call Claude)
    try:
        analysis = analyze_transcript(meeting.transcript_text, meeting.title)
        _log(db, meeting, "ai_extraction", "success", f"confidence={analysis.confidence}")
    except AIProcessingError as exc:
        meeting.status = MeetingStatus.NEEDS_REVIEW
        db.commit()
        _log(db, meeting, "ai_extraction", "failed", str(exc))
        _safe_slack_failure(meeting.title or meeting.id, f"AI extraction failed: {exc}")
        return meeting

    if analysis.flagged_for_review or analysis.confidence < 0.5:
        meeting.status = MeetingStatus.NEEDS_REVIEW
        meeting.executive_summary = analysis.executive_summary
        meeting.key_decisions = analysis.key_decisions
        meeting.ai_confidence = analysis.confidence
        db.commit()
        _log(db, meeting, "ai_extraction", "flagged", "Low confidence or self-flagged by model")
        _safe_slack_failure(meeting.title or meeting.id, "Low-confidence extraction flagged for manual review")
        return meeting

    meeting.title = meeting.title or analysis.title
    meeting.executive_summary = analysis.executive_summary
    meeting.key_decisions = analysis.key_decisions
    meeting.ai_confidence = analysis.confidence
    db.commit()

    # Persist action items (deduped by item_hash so retries don't duplicate rows)
    for item in analysis.action_items:
        ih = action_item_hash(item.description, item.owner)
        exists = db.query(ActionItem).filter_by(meeting_id=meeting.id, item_hash=ih).first()
        if exists:
            continue
        db.add(ActionItem(
            meeting_id=meeting.id, item_hash=ih, description=item.description,
            owner=item.owner, due_date=item.due_date, priority=item.priority,
        ))
    db.commit()

    # Step 2: Notion push (independent failure — does not block approval request)
    try:
        url = notion_service.create_meeting_page(
            title=meeting.title,
            executive_summary=meeting.executive_summary,
            key_decisions=meeting.key_decisions or [],
            action_items=[{"description": a.description, "owner": a.owner, "due_date": a.due_date} for a in meeting.action_items],
        )
        meeting.notion_page_url = url
        db.commit()
        _log(db, meeting, "notion_push", "success", url)
    except Exception as exc:  # noqa: BLE001 - integration failure must not crash the pipeline
        _log(db, meeting, "notion_push", "failed", str(exc))
        logger.warning("Notion push failed for meeting %s: %s", meeting.id, exc)

    # Step 3: Human-in-the-loop approval request before ANY external task creation
    if meeting.action_items:
        meeting.status = MeetingStatus.PENDING_APPROVAL
        db.commit()
        approval = ApprovalRequest(meeting_id=meeting.id, status=ApprovalStatus.PENDING)
        db.add(approval)
        db.commit()
        try:
            resp = slack_service.send_approval_request(
                meeting_id=meeting.id, title=meeting.title,
                action_item_count=len(meeting.action_items), notion_url=meeting.notion_page_url,
            )
            approval.slack_message_ts = resp.get("ts")
            approval.slack_channel = resp.get("channel")
            db.commit()
            _log(db, meeting, "slack_approval_request", "success")
        except Exception as exc:  # noqa: BLE001
            _log(db, meeting, "slack_approval_request", "failed", str(exc))
            logger.warning("Slack approval request failed for meeting %s: %s", meeting.id, exc)
    else:
        meeting.status = MeetingStatus.COMPLETED
        db.commit()

    from datetime import datetime
    meeting.processed_at = datetime.utcnow()
    db.commit()
    return meeting


def _safe_slack_failure(title: str, reason: str) -> None:
    try:
        slack_service.send_failure_notification(title, reason)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to send Slack failure notification: %s", exc)


def apply_approval(db: Session, meeting: Meeting, approved: bool, decided_by: str) -> Meeting:
    """
    Executes (or rejects) task creation after a human decision. Idempotent:
    action items that already have an external_task_id are skipped.
    """
    from datetime import datetime

    from src.models import ApprovalStatus, TaskSystem

    approval = (
        db.query(ApprovalRequest)
        .filter_by(meeting_id=meeting.id, status=ApprovalStatus.PENDING)
        .order_by(ApprovalRequest.requested_at.desc())
        .first()
    )
    if approval:
        approval.status = ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED
        approval.resolved_at = datetime.utcnow()
        approval.resolved_by = decided_by
        db.commit()

    if not approved:
        meeting.status = MeetingStatus.COMPLETED
        db.commit()
        _log(db, meeting, "approval", "rejected", f"by {decided_by}")
        return meeting

    created_urls = []
    for item in meeting.action_items:
        if item.external_task_id:
            continue  # idempotent skip
        try:
            created = create_external_task(item.description, item.owner, item.due_date, item.priority)
            item.external_task_id = created.task_id
            item.external_task_url = created.task_url
            from src.config import get_settings
            item.external_task_system = TaskSystem(get_settings().task_system)
            db.commit()
            created_urls.append(created.task_url)
            _log(db, meeting, "task_creation", "success", created.task_url)
        except Exception as exc:  # noqa: BLE001
            _log(db, meeting, "task_creation", "failed", f"{item.description[:80]}: {exc}")
            logger.warning("Task creation failed for action item %s: %s", item.id, exc)

    meeting.status = MeetingStatus.COMPLETED
    db.commit()

    try:
        slack_service.send_completion_notification(meeting.title or meeting.id, created_urls)
        _log(db, meeting, "slack_completion", "success")
    except Exception as exc:  # noqa: BLE001
        _log(db, meeting, "slack_completion", "failed", str(exc))

    return meeting
