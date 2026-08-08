import pytest
from pydantic import ValidationError

from src.schemas import ActionItemExtract, MeetingAnalysis


def test_meeting_analysis_valid():
    analysis = MeetingAnalysis(
        title="Sprint Planning",
        executive_summary="Team discussed sprint goals and assigned owners.",
        key_decisions=["Adopt new sprint cadence"],
        action_items=[{"description": "Update backlog", "owner": "Sam", "due_date": None, "priority": "high"}],
        confidence=0.92,
        flagged_for_review=False,
    )
    assert analysis.confidence == 0.92
    assert analysis.action_items[0].owner == "Sam"


def test_meeting_analysis_rejects_out_of_range_confidence():
    with pytest.raises(ValidationError):
        MeetingAnalysis(
            title="X", executive_summary="Y", key_decisions=[], action_items=[],
            confidence=1.5, flagged_for_review=False,
        )


def test_meeting_analysis_rejects_missing_required_fields():
    with pytest.raises(ValidationError):
        MeetingAnalysis(title="X")  # missing executive_summary, confidence


def test_action_item_invalid_priority_rejected():
    with pytest.raises(ValidationError):
        ActionItemExtract(description="Do the thing", priority="urgent-ish")


def test_action_item_strips_whitespace():
    item = ActionItemExtract(description="  Do the thing  ", priority="low")
    assert item.description == "Do the thing"


def test_meeting_analysis_rejects_malformed_action_items_list():
    with pytest.raises(ValidationError):
        MeetingAnalysis(
            title="X", executive_summary="Y", key_decisions=[],
            action_items=["not a dict"], confidence=0.8, flagged_for_review=False,
        )
