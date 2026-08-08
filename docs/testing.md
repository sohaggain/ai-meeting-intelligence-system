# Testing

## Running the suite
```bash
pip install -r requirements-dev.txt
pytest -v
```

## Structure
- `tests/unit/` — pure logic, no I/O: idempotency hashing (`test_idempotency.py`), Pydantic schema validation including the AI trust boundary (`test_schemas.py`), VTT-to-plain-text parsing (`test_transcription.py`).
- `tests/integration/` — FastAPI `TestClient` against an in-memory SQLite database, with Claude/Notion/Slack/Jira/Asana calls mocked via `unittest.mock.patch`:
  - `test_meetings_api.py` — upload auth, idempotent duplicate handling, 404s, health check.
  - `test_pipeline.py` — fail-closed behavior on AI error and low confidence; independent-failure-mode behavior (Notion failure does not block the Slack approval step); no-action-items short-circuit to `completed`.
  - `test_approvals.py` — approval creates tasks, rejection creates none, idempotent skip of already-created tasks.

## What is intentionally NOT covered yet
- No live calls to Zoom, Notion, Jira, Asana, Slack, or Anthropic are made in CI — all are mocked. This means the test suite verifies internal logic and contracts, not the real third-party API behavior. Before production use, a manual end-to-end run against real sandbox/test accounts for each integration is recommended.
- No load/performance testing.
- No test currently exercises the real Whisper transcription fallback end-to-end (only the VTT parser is unit-tested).

## Test commands reference
```bash
pytest -v                          # verbose run
pytest tests/unit -v                # unit only
pytest tests/integration -v         # integration only
pytest -k idempotency               # filter by keyword
ruff check .                        # lint
```

## Screenshot Plan
1. `01-swagger-api-docs.png` — `/docs` Swagger UI showing all endpoints
2. `02-slack-approval-message.png` — Slack approval message with Approve/Reject buttons
3. `03-notion-summary-page.png` — a generated Notion summary page
4. `04-created-jira-ticket.png` (or Asana equivalent) — a task created from an approved action item
5. `05-meeting-detail-response.png` — `GET /meetings/{id}` JSON response showing a completed meeting
6. `06-processing-log.png` — a `ProcessingLog` query result showing the per-step audit trail
7. `07-ci-passing.png` — GitHub Actions run showing lint + tests passing

## Demo Video Script (2–3 minutes)

**0:00–0:20 — Problem**: Meeting follow-through gets lost; notes and action items don't consistently make it into the team's tools.

**0:20–0:40 — Architecture**: Walk through the Mermaid diagram — Zoom → Claude (extraction only) → Notion (auto) → Slack approval → Jira/Asana (on approval).

**0:40–2:00 — Live demo**: Upload a sample transcript via `/docs`, show the meeting move from `received` → `pending_approval`, show the Notion page, click Approve in Slack, show the created Jira/Asana ticket and the completion Slack message.

**2:00–2:30 — Technology**: FastAPI, Claude structured extraction with Pydantic validation, idempotency design, human-in-the-loop gate.

**2:30–3:00 — Business value**: Consistent documentation and faster, more reliable follow-through without replacing human judgment on what becomes a ticket.
