"""Integration tests for the /meetings API, with the AI + integration layer mocked."""
from unittest.mock import patch

from src.schemas import ActionItemExtract, MeetingAnalysis


def _fake_analysis(**overrides):
    base = dict(
        title="Weekly Sync",
        executive_summary="Team reviewed progress and next steps.",
        key_decisions=["Ship v2 by Friday"],
        action_items=[ActionItemExtract(description="Update the changelog", owner="Priya", due_date=None, priority="medium")],
        confidence=0.9,
        flagged_for_review=False,
    )
    base.update(overrides)
    return MeetingAnalysis(**base)


def test_upload_requires_api_key(client):
    resp = client.post("/meetings/upload", json={"transcript_text": "x" * 30})
    assert resp.status_code == 401


def test_upload_and_process_success(client):
    headers = {"x-api-key": "test-internal-key"}
    with patch("src.services.pipeline.analyze_transcript", return_value=_fake_analysis()), \
         patch("src.services.pipeline.notion_service.create_meeting_page", return_value="https://notion.so/fake-page"), \
         patch("src.services.pipeline.slack_service.send_approval_request", return_value={"ts": "123.456", "channel": "C123"}):
        resp = client.post(
            "/meetings/upload",
            json={"title": "Weekly Sync", "transcript_text": "Alice: let's ship v2 by Friday. " * 3},
            headers=headers,
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("received", "pending_approval", "completed")  # background task may or may not have run yet

    # Fetch it back
    meeting_id = body["id"]
    get_resp = client.get(f"/meetings/{meeting_id}")
    assert get_resp.status_code == 200


def test_upload_idempotent_on_duplicate_content(client):
    headers = {"x-api-key": "test-internal-key"}
    payload = {"title": "Standup", "transcript_text": "Same transcript text repeated for hashing. " * 3,
               "external_meeting_id": "dup-1"}
    with patch("src.services.pipeline.analyze_transcript", return_value=_fake_analysis()), \
         patch("src.services.pipeline.notion_service.create_meeting_page", return_value="https://notion.so/x"), \
         patch("src.services.pipeline.slack_service.send_approval_request", return_value={}):
        r1 = client.post("/meetings/upload", json=payload, headers=headers)
        r2 = client.post("/meetings/upload", json=payload, headers=headers)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]  # same meeting, not duplicated

    all_meetings = client.get("/meetings").json()
    matching = [m for m in all_meetings if m["id"] == r1.json()["id"]]
    assert len(matching) == 1


def test_meeting_not_found(client):
    resp = client.get("/meetings/does-not-exist")
    assert resp.status_code == 404


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
