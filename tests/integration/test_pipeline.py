"""Integration tests for the pipeline orchestrator directly (bypassing HTTP)."""
from unittest.mock import patch

from src.core.idempotency import content_hash
from src.models import Meeting, MeetingStatus
from src.schemas import ActionItemExtract, MeetingAnalysis
from src.services.ai_processor import AIProcessingError
from src.services.pipeline import process_meeting


def _make_meeting(db, transcript="Some transcript text about the sprint. " * 3):
    m = Meeting(
        source="manual", content_hash=content_hash(None, transcript),
        transcript_text=transcript, transcript_source="manual", status=MeetingStatus.RECEIVED,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


def test_pipeline_fails_closed_on_ai_error(db_session):
    meeting = _make_meeting(db_session)
    with patch("src.services.pipeline.analyze_transcript", side_effect=AIProcessingError("boom")), \
         patch("src.services.pipeline._safe_slack_failure"):
        result = process_meeting(db_session, meeting)
    assert result.status == MeetingStatus.NEEDS_REVIEW


def test_pipeline_flags_low_confidence_for_review(db_session):
    meeting = _make_meeting(db_session)
    low_conf = MeetingAnalysis(
        title="Unclear", executive_summary="Hard to tell what happened.",
        key_decisions=[], action_items=[], confidence=0.2, flagged_for_review=True,
    )
    with patch("src.services.pipeline.analyze_transcript", return_value=low_conf), \
         patch("src.services.pipeline._safe_slack_failure"):
        result = process_meeting(db_session, meeting)
    assert result.status == MeetingStatus.NEEDS_REVIEW


def test_pipeline_notion_failure_does_not_block_approval_request(db_session):
    meeting = _make_meeting(db_session)
    analysis = MeetingAnalysis(
        title="Sync", executive_summary="Discussed roadmap.",
        key_decisions=[], action_items=[ActionItemExtract(description="Follow up with client", priority="high")],
        confidence=0.85, flagged_for_review=False,
    )
    with patch("src.services.pipeline.analyze_transcript", return_value=analysis), \
         patch("src.services.pipeline.notion_service.create_meeting_page", side_effect=RuntimeError("Notion down")), \
         patch("src.services.pipeline.slack_service.send_approval_request", return_value={"ts": "1", "channel": "C1"}):
        result = process_meeting(db_session, meeting)

    assert result.notion_page_url is None  # Notion failed
    assert result.status == MeetingStatus.PENDING_APPROVAL  # but pipeline still reached approval step
    assert len(result.action_items) == 1


def test_pipeline_no_action_items_completes_without_approval(db_session):
    meeting = _make_meeting(db_session)
    analysis = MeetingAnalysis(
        title="FYI update", executive_summary="Informational only, no follow-ups.",
        key_decisions=[], action_items=[], confidence=0.95, flagged_for_review=False,
    )
    with patch("src.services.pipeline.analyze_transcript", return_value=analysis), \
         patch("src.services.pipeline.notion_service.create_meeting_page", return_value="https://notion.so/x"):
        result = process_meeting(db_session, meeting)
    assert result.status == MeetingStatus.COMPLETED
    assert result.action_items == []
