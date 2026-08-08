"""Tests for the human-in-the-loop approval flow and task-creation idempotency."""
from unittest.mock import patch

from src.core.idempotency import action_item_hash, content_hash
from src.models import ActionItem, ApprovalRequest, ApprovalStatus, Meeting, MeetingStatus
from src.services.pipeline import apply_approval
from src.services.task_adapters.base import CreatedTask


def _meeting_with_action_item(db):
    m = Meeting(
        source="manual", content_hash=content_hash(None, "transcript text"),
        transcript_text="transcript text", transcript_source="manual",
        status=MeetingStatus.PENDING_APPROVAL, title="Test Meeting",
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    item = ActionItem(
        meeting_id=m.id, item_hash=action_item_hash("Do the thing", "Alice"),
        description="Do the thing", owner="Alice", priority="medium",
    )
    db.add(item)
    db.add(ApprovalRequest(meeting_id=m.id, status=ApprovalStatus.PENDING))
    db.commit()
    db.refresh(m)
    return m


def test_approval_creates_external_task(db_session):
    meeting = _meeting_with_action_item(db_session)
    fake_task = CreatedTask(task_id="JIRA-1", task_url="https://jira.example.com/JIRA-1")
    with patch("src.services.pipeline.create_external_task", return_value=fake_task), \
         patch("src.services.pipeline.slack_service.send_completion_notification"):
        result = apply_approval(db_session, meeting, approved=True, decided_by="manager1")

    assert result.status == MeetingStatus.COMPLETED
    assert result.action_items[0].external_task_id == "JIRA-1"


def test_rejection_does_not_create_tasks(db_session):
    meeting = _meeting_with_action_item(db_session)
    with patch("src.services.pipeline.create_external_task") as mock_create:
        result = apply_approval(db_session, meeting, approved=False, decided_by="manager1")
    mock_create.assert_not_called()
    assert result.status == MeetingStatus.COMPLETED
    assert result.action_items[0].external_task_id is None


def test_approval_is_idempotent_skips_already_created_tasks(db_session):
    meeting = _meeting_with_action_item(db_session)
    meeting.action_items[0].external_task_id = "ALREADY-DONE"
    db_session.commit()

    with patch("src.services.pipeline.create_external_task") as mock_create, \
         patch("src.services.pipeline.slack_service.send_completion_notification"):
        apply_approval(db_session, meeting, approved=True, decided_by="manager1")

    mock_create.assert_not_called()  # already had a task -> skipped, no duplicate creation
