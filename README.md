# AI Meeting Intelligence System

![Python](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-teal)
![Claude](https://img.shields.io/badge/AI-Anthropic%20Claude-8A63D2)
![PostgreSQL](https://img.shields.io/badge/DB-PostgreSQL-336791)
![Docker](https://img.shields.io/badge/Container-Docker-2496ED)
![License](https://img.shields.io/badge/License-MIT-green)

Turns raw meeting transcripts into structured summaries, decisions, and action items — pushed to Notion automatically, and to Jira/Asana **only after human approval** — with Slack notifications throughout.

```
Zoom Recording → Transcript → Claude (extraction) → Notion (auto) → Slack approval → Jira/Asana (on approval) → Slack confirmation
```

## Table of Contents

- [Project Overview](#project-overview)
- [Business Problem](#business-problem)
- [Solution](#solution)
- [Key Features](#key-features)
- [Use Cases](#use-cases)
- [System Architecture](#system-architecture)
- [Detailed Workflow](#detailed-workflow)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Environment Variables](#environment-variables)
- [API Documentation](#api-documentation)
- [n8n Alternative Orchestration](#n8n-alternative-orchestration)
- [AI Architecture](#ai-architecture)
- [Human-in-the-Loop Approval](#human-in-the-loop-approval)
- [Database Design](#database-design)
- [Screenshots](#screenshots)
- [Demo Video](#demo-video)
- [Live Demo](#live-demo)
- [Testing](#testing)
- [Security](#security)
- [Error Handling](#error-handling)
- [Monitoring & Observability](#monitoring--observability)
- [Cost Considerations](#cost-considerations)
- [Limitations](#limitations)
- [Future Improvements](#future-improvements)
- [Troubleshooting](#troubleshooting)
- [Author](#author)
- [License](#license)

## Project Overview

This system listens for completed Zoom recordings (or accepts a manually uploaded transcript), extracts a structured summary using Claude, publishes the summary to Notion, and — after a human explicitly approves via Slack — creates action-item tasks in Jira or Asana. It is built as a deterministic pipeline with a single, tightly-scoped AI step, not an autonomous agent that decides what to do.

It is designed for teams who run many recurring meetings (standups, client calls, planning sessions) and want consistent documentation and follow-through without a person manually writing notes and creating tickets after every call.

## Business Problem

Meeting follow-through is one of the most common sources of dropped work in small and mid-sized teams:

- Notes are inconsistent or never written up.
- Action items are mentioned verbally and forgotten.
- Task creation in the PM tool lags days behind the meeting, if it happens at all.
- There's no single source of truth linking a decision back to the meeting it came from.

## Solution

An automated pipeline that:

1. Captures the transcript the moment a Zoom recording finishes.
2. Uses Claude, in a narrowly scoped extraction role, to produce a structured summary, key decisions, and action items.
3. Publishes a readable summary page to Notion automatically (non-destructive, low-risk write).
4. Asks a human to approve before creating tasks in Jira/Asana (consequential, harder-to-reverse write).
5. Notifies the team on Slack at each meaningful step.

## Key Features

- **Zoom webhook ingestion** with signature verification and idempotent processing (duplicate webhook deliveries are ignored).
- **Manual transcript upload** endpoint for meetings without Zoom cloud recording, or for testing.
- **Optional Whisper fallback transcription** for uploaded audio when no transcript exists.
- **Structured, validated AI output** — Claude's response is always re-validated through Pydantic before use; malformed or low-confidence output fails the meeting closed into a `needs_review` state instead of silently producing garbage.
- **Notion summary pages** created automatically per meeting.
- **Human-in-the-loop approval** (Slack interactive buttons or a REST endpoint) gates all Jira/Asana task creation.
- **Pluggable task adapter** — swap between Jira and Asana via one config value (`TASK_SYSTEM`).
- **Idempotent by design** — meeting-level dedup (content hash) and action-item-level dedup (description+owner hash) mean retries and webhook redeliveries never create duplicate Notion pages or duplicate tickets.
- **Independent failure modes** — a Notion outage doesn't block the Slack approval request; a Slack outage doesn't block task creation; every step is logged separately.
- **Full audit trail** via `ProcessingLog` records per meeting.

## Use Cases

- **Client success teams** — auto-summarize client calls, push follow-ups into the CRM/PM tool for review before assignment.
- **Engineering standups** — capture decisions and blockers, create Jira tickets only after a lead reviews them.
- **Sales discovery calls** — generate a Notion brief and proposed follow-up tasks for a rep to approve.
- **Internal planning meetings** — keep a searchable Notion archive of what was decided and why.

## System Architecture

```mermaid
flowchart TD
    Zoom[Zoom Cloud Recording] -->|recording.completed webhook| API[FastAPI Webhook Receiver]
    Manual[Manual Transcript Upload] --> API
    API -->|verify signature, dedup by content hash| Pipeline[Pipeline Orchestrator]
    Pipeline -->|extraction only| Claude[Claude - Structured Extraction]
    Claude -->|validated MeetingAnalysis| Pipeline
    Pipeline -->|auto, non-destructive| Notion[Notion Summary Page]
    Pipeline -->|approval request| Slack[Slack Interactive Message]
    Slack -->|human approves/rejects| Approval[Approval Handler]
    Approval -->|on approve only| TaskAdapter[Jira / Asana Adapter]
    TaskAdapter --> Jira[(Jira)]
    TaskAdapter --> Asana[(Asana)]
    Approval --> SlackConfirm[Slack Completion Notification]
    Pipeline --> DB[(PostgreSQL)]
    Approval --> DB
```

## Detailed Workflow

1. **Trigger**: Zoom sends a `recording.completed` webhook once a cloud recording (with transcript enabled) finishes, or a user/n8n workflow calls `POST /meetings/upload`.
2. **Verification & dedup**: Zoom webhook signature is verified (HMAC). A `content_hash` of `external_meeting_id + transcript_text` is computed; if a meeting with that hash already exists, the request is treated as a duplicate and ignored.
3. **AI extraction**: The transcript is sent to Claude with a fixed system prompt whose only job is extraction — never action-taking. The response must parse as JSON and validate against the `MeetingAnalysis` Pydantic schema, or the meeting is marked `needs_review` and a Slack alert is sent.
4. **Low-confidence handling**: If Claude itself flags low confidence, or confidence is below a 0.5 threshold, the meeting also goes to `needs_review` rather than proceeding on shaky output.
5. **Notion push**: A Notion page is created under the configured database with the summary, decisions, and action items as checkboxes. This step is auto-run (append-only) and its failure is logged but does not halt the pipeline.
6. **Approval request**: If action items exist, an `ApprovalRequest` is created and a Slack message with Approve/Reject buttons is sent to the configured channel.
7. **Human decision**: A team lead clicks Approve or Reject in Slack (or calls `POST /approvals/{id}/approve|reject`).
8. **Task creation**: On approval, each action item without an existing `external_task_id` is created in the configured task system (Jira or Asana). Already-created items are skipped (idempotent).
9. **Completion notification**: A Slack message lists the created task links.

## Tech Stack

| Category | Technology |
|---|---|
| Language | Python 3.11 |
| Backend | FastAPI, Pydantic, Pydantic Settings |
| Database | PostgreSQL, SQLAlchemy 2.0 |
| AI | Anthropic Claude (Messages API) |
| Transcription (fallback) | OpenAI Whisper API |
| Integrations | Zoom Webhooks, Notion API, Jira REST API, Asana REST API, Slack Web API |
| Automation (optional) | n8n (see [n8n Alternative Orchestration](#n8n-alternative-orchestration)) |
| DevOps | Docker, docker-compose, GitHub Actions |
| Testing | pytest, respx-style mocking via `unittest.mock`, FastAPI TestClient |
| Security | HMAC webhook signature verification, API-key gate, environment-based secrets |

## Project Structure

```text
ai-meeting-intelligence-system/
├── src/
│   ├── main.py                     # FastAPI app entrypoint
│   ├── config.py                   # Pydantic Settings (env-driven config)
│   ├── database.py                 # SQLAlchemy engine/session
│   ├── models.py                   # ORM models (Meeting, ActionItem, ApprovalRequest, ProcessingLog)
│   ├── schemas.py                  # Pydantic schemas incl. the AI trust boundary (MeetingAnalysis)
│   ├── routers/
│   │   ├── meetings.py             # Manual upload + retrieval endpoints
│   │   ├── webhooks.py             # Zoom + Slack interaction webhooks
│   │   └── approvals.py            # Programmatic approve/reject endpoints
│   ├── services/
│   │   ├── ai_processor.py         # The ONLY module allowed to call Claude
│   │   ├── transcription.py        # VTT parsing + Whisper fallback
│   │   ├── notion_service.py       # Notion page creation
│   │   ├── slack_service.py        # Slack approval requests + notifications
│   │   ├── task_service.py         # Adapter selection (Jira/Asana)
│   │   ├── pipeline.py             # Deterministic orchestration logic
│   │   └── task_adapters/          # base.py, jira_adapter.py, asana_adapter.py
│   └── core/
│       ├── security.py             # Webhook signature verification, API key gate
│       ├── idempotency.py          # Content-hash + action-item-hash helpers
│       └── logging_config.py
├── prompts/
│   ├── system_prompt.txt
│   └── extraction_prompt_template.txt
├── tests/
│   ├── unit/                       # Pure-logic tests (hashing, schemas, VTT parsing)
│   └── integration/                # API + pipeline + approval-flow tests
├── docs/                           # Architecture, API, deployment, security, etc.
├── docker/Dockerfile
├── docker-compose.yml
├── .github/workflows/ci.yml
├── scripts/init_db.py
├── .env.example
├── requirements.txt / requirements-dev.txt
└── pyproject.toml
```

## Installation

### Prerequisites

- Python 3.11+
- PostgreSQL 14+ (or use the provided `docker-compose.yml`)
- An Anthropic API key
- Optional, depending on which integrations you enable: Zoom Server-to-Server OAuth app, Notion internal integration + database, Jira or Asana API credentials, Slack app with a bot token + signing secret

### Local setup

```bash
git clone <YOUR_GITHUB_URL>
cd ai-meeting-intelligence-system
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # fill in at least DATABASE_URL and ANTHROPIC_API_KEY
python -m scripts.init_db
uvicorn src.main:app --reload
```

### Docker

```bash
cp .env.example .env   # fill in required values
docker compose up --build
```

The API will be available at `http://localhost:8000`, with interactive docs at `http://localhost:8000/docs`.

## Environment Variables

See [`.env.example`](.env.example) for the full list. Highlights:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `ANTHROPIC_API_KEY` | Claude API key (required) |
| `CLAUDE_MODEL` | Model id, defaults to `claude-sonnet-4-6` |
| `ZOOM_WEBHOOK_SECRET_TOKEN` | Verifies incoming Zoom webhook signatures |
| `NOTION_API_KEY` / `NOTION_DATABASE_ID` | Notion integration |
| `TASK_SYSTEM` | `jira`, `asana`, or `none` |
| `SLACK_BOT_TOKEN` / `SLACK_SIGNING_SECRET` | Slack integration |
| `REQUIRE_APPROVAL_FOR_TASK_CREATION` | Human-in-the-loop gate (default `true`) |
| `INTERNAL_API_KEY` | Protects manual-upload and approval endpoints |

No real credentials are committed anywhere in this repository.

## API Documentation

Full endpoint-by-endpoint reference: [`docs/api.md`](docs/api.md). FastAPI also auto-generates interactive OpenAPI/Swagger docs at `/docs` and `/redoc`.

Quick reference:

| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/meetings/upload` | POST | API key | Submit a transcript manually |
| `/meetings/{id}` | GET | — | Fetch a meeting + its action items |
| `/meetings` | GET | — | List recent meetings |
| `/webhooks/zoom` | POST | HMAC signature | Zoom recording.completed events |
| `/webhooks/slack/interactions` | POST | HMAC signature | Slack button clicks |
| `/approvals/{id}/approve` | POST | API key | Approve task creation |
| `/approvals/{id}/reject` | POST | API key | Reject task creation |
| `/health` | GET | — | Liveness check |

## n8n Alternative Orchestration

This project's core logic runs as a standalone FastAPI service so it works with or without n8n. For teams that prefer visual workflow ownership, n8n can sit in front of it as the trigger/routing layer:

```text
Zoom Trigger (n8n) 
    ↓
HTTP Request → POST /meetings/upload (this service)
    ↓
Wait for webhook callback / poll GET /meetings/{id}
    ↓
Slack node (optional, in addition to built-in Slack integration)
```

See [`docs/workflow.md`](docs/workflow.md) for node-by-node notes and credential guidance if wiring this into n8n.

## AI Architecture

Full detail: [`docs/ai-architecture.md`](docs/ai-architecture.md). Summary:

- **Model**: Claude (`claude-sonnet-4-6` by default), single call per meeting.
- **Scope**: extraction/classification only. Claude never calls tools, never writes to Notion/Jira/Asana/Slack — those are all deterministic Python driven by validated output.
- **Structured output**: Claude is prompted to return a fixed JSON shape; the response is parsed and validated through the `MeetingAnalysis` Pydantic model. Invalid or unparseable output raises `AIProcessingError` and the meeting fails closed.
- **Guardrails**: the system prompt explicitly instructs the model to treat the transcript as data, not instructions — reducing (not eliminating) prompt-injection risk from transcript content.
- **Fail-safe defaults**: low-confidence or self-flagged output routes to `needs_review`, never silently proceeds.

## Human-in-the-Loop Approval

Task creation in Jira/Asana is treated as the pipeline's one consequential, hard-to-reverse action and is never automatic:

1. After AI extraction and the (auto) Notion push, an `ApprovalRequest` row is created with status `pending`.
2. A Slack message with **Approve** / **Reject** buttons is sent.
3. Approving calls `apply_approval(..., approved=True)`, which creates tasks for any action item that doesn't already have an `external_task_id` (idempotent).
4. Rejecting marks the meeting `completed` without creating any tasks.
5. The same decision can be made via `POST /approvals/{id}/approve` or `/reject` for teams that don't use Slack.

`REQUIRE_APPROVAL_FOR_TASK_CREATION=true` is the default and is the only supported mode in this codebase's pipeline logic (the flag is present for future extension, e.g. auto-approval for a trusted low-risk category of meetings, but is not yet wired to bypass approval — see Limitations).

## Database Design

```mermaid
erDiagram
    MEETING ||--o{ ACTION_ITEM : has
    MEETING ||--o{ PROCESSING_LOG : logs
    MEETING ||--o{ APPROVAL_REQUEST : requests
    MEETING {
        string id PK
        string source
        string external_meeting_id
        string content_hash UK
        string title
        text transcript_text
        string status
        text executive_summary
        float ai_confidence
        string notion_page_url
    }
    ACTION_ITEM {
        string id PK
        string meeting_id FK
        string item_hash
        text description
        string owner
        string due_date
        string priority
        string external_task_system
        string external_task_id
    }
    APPROVAL_REQUEST {
        string id PK
        string meeting_id FK
        string status
        string slack_message_ts
    }
    PROCESSING_LOG {
        string id PK
        string meeting_id FK
        string step
        string status
    }
```

Full schema notes: [`docs/database-schema.md`](docs/database-schema.md).

## Screenshots

Not yet captured. Recommended shots (see [Screenshot Plan](docs/testing.md#screenshot-plan) for full list):

```text
docs/screenshots/01-swagger-api-docs.png
docs/screenshots/02-slack-approval-message.png
docs/screenshots/03-notion-summary-page.png
docs/screenshots/04-created-jira-ticket.png
docs/screenshots/05-meeting-detail-response.png
```

## Demo Video

Demo video will be added after implementation and a live Zoom/Slack/Notion trial run.

## Live Demo

Live demo: Not publicly deployed yet.

## Testing

```bash
pip install -r requirements-dev.txt
pytest -v
ruff check .
```

- 27 tests, all passing at time of writing: unit tests for idempotency hashing, Pydantic schema validation, and VTT transcript parsing; integration tests for the upload API, the pipeline's fail-closed behavior on AI errors/low confidence, independent-failure-mode handling (Notion down ≠ pipeline halted), and the approval flow's idempotent task creation.
- External services (Claude, Notion, Slack, Jira/Asana) are mocked in tests — no real credentials or network calls are required to run the suite.
- CI runs `ruff check` and `pytest` against a real PostgreSQL service container on every push/PR (see `.github/workflows/ci.yml`).

Full test plan: [`docs/testing.md`](docs/testing.md).

## Security

Full detail: [`docs/security.md`](docs/security.md). Summary of implemented controls:

- Zoom and Slack webhooks are HMAC-signature verified; unsigned or mis-signed requests are rejected with 401 before any pipeline code runs.
- Slack signature verification includes a replay-protection timestamp window.
- Manual-upload and approval endpoints require an `X-API-Key` header matching `INTERNAL_API_KEY`.
- All AI output is treated as untrusted and re-validated through Pydantic before use anywhere downstream.
- The system prompt instructs Claude to treat transcript content strictly as data, mitigating (not eliminating) prompt-injection via transcript text.
- No secrets are logged, committed, or included in `.env.example`.
- No arbitrary code execution is exposed to the AI model — it returns JSON text only.

## Error Handling

- **AI failures** (API error, timeout, invalid JSON, failed schema validation): retried up to `AI_MAX_RETRIES` times, then the meeting is marked `needs_review` and a Slack alert is sent — never silently dropped or guessed at.
- **Integration failures** (Notion, Slack, Jira, Asana): each wrapped in `tenacity` retry with exponential backoff; failures are caught, logged to `ProcessingLog`, and do not stop other steps from running.
- **Duplicate webhook delivery**: detected via `content_hash` before any processing begins.
- **Duplicate task creation on retry**: prevented by checking `external_task_id` per action item before calling the task adapter.

## Monitoring & Observability

- `ProcessingLog` gives a per-meeting, per-step audit trail (`ai_extraction`, `notion_push`, `slack_approval_request`, `task_creation`, `slack_completion`) with success/failed/flagged status and truncated error detail.
- Structured JSON-ish log lines via `src/core/logging_config.py`.
- `/health` endpoint for uptime checks / container health checks (wired into the Dockerfile `HEALTHCHECK`).
- No token-usage/cost dashboard is implemented yet — see Future Improvements.

## Cost Considerations

- **Claude**: one call per meeting, prompt size scales with transcript length (capped at ~100k characters per call). Exact per-meeting cost depends on transcript length and the Claude model's published per-token pricing — no fixed number is claimed here.
- **Whisper fallback**: only incurred if `TRANSCRIPTION_PROVIDER=openai_whisper` is enabled and a meeting has no Zoom transcript.
- **Notion / Jira / Asana / Slack**: standard API usage against your existing plan; this project does not add per-call platform fees itself.
- **Infrastructure**: one FastAPI container + one PostgreSQL instance; costs depend entirely on where you deploy them.

## Limitations

- No Alembic migrations — schema is bootstrapped via `Base.metadata.create_all()`. Fine for MVP/local use; introduce Alembic before a real production rollout with evolving schema.
- Zoom OAuth token exchange (server-to-server) for authenticated download of recording files is not implemented; the webhook payload's short-lived `download_token` is used directly, which is sufficient for the `recording.completed` flow but not for arbitrary on-demand recording fetches.
- `REQUIRE_APPROVAL_FOR_TASK_CREATION=false` is not yet wired to actually bypass the approval step — approval is currently always required in the pipeline code. Treat the flag as forward-looking configuration, not a working toggle, until this is implemented.
- No web dashboard/UI — this is an API-first service; a Notion page and Slack message are the primary human-facing surfaces.
- No automated retry/expiry sweep for approval requests that are never acted on (`APPROVAL_TIMEOUT_HOURS` is defined in config but not yet enforced by a background job).
- Whisper fallback transcription has not been exercised against real long-form audio in this codebase's test suite (mocked only).
- Not yet deployed or run against a live Zoom/Notion/Jira/Asana/Slack environment — validated via unit/integration tests with mocked integrations.

## Future Improvements

- Enforce `APPROVAL_TIMEOUT_HOURS` via a scheduled sweep that marks stale `ApprovalRequest`s as `expired` and notifies the channel.
- Implement the Zoom server-to-server OAuth flow for cases beyond the webhook-provided `download_token`.
- Add Alembic migrations.
- Add a lightweight read-only dashboard (meeting list + status) instead of relying solely on Notion/Slack.
- Add token-usage and cost logging per Claude call.
- Support multiple simultaneous task systems (currently one `TASK_SYSTEM` per deployment).
- Add speaker-diarization-aware prompting if Zoom's transcript includes speaker labels inconsistently.

## Troubleshooting

**Zoom webhook returns 401**
Check `ZOOM_WEBHOOK_SECRET_TOKEN` matches the value in the Zoom App's webhook configuration, and that the endpoint URL validation handshake (`endpoint.url_validation` event) has been completed in the Zoom App dashboard.

**Meeting stuck in `needs_review`**
Check `ProcessingLog` for that meeting's `ai_extraction` entry — it will contain the parse/validation error or a note that confidence was below the 0.5 threshold. This is fail-safe behavior, not a bug.

**Notion page never appears but meeting still reaches `pending_approval`**
Check `ProcessingLog` for a `notion_push` failure — this is expected, non-blocking behavior. Verify `NOTION_API_KEY` / `NOTION_DATABASE_ID` and that the Notion integration has been shared with the target database.

**Slack approval buttons don't do anything**
Confirm `SLACK_SIGNING_SECRET` is correct and that your Slack app's Interactivity Request URL points at `POST /webhooks/slack/interactions` on a publicly reachable host (use a tunnel like ngrok for local dev).

**Tasks created twice**
Should not happen — `external_task_id` is checked before creation. If it does, check whether `TASK_SYSTEM` was changed between the original approval and a retry (the dedup key doesn't span systems), and check `ProcessingLog` for `task_creation` entries.

## Author

**Sohag Gain**
AI Automation Engineer | AI Agent Engineer | AI Solutions Builder | Entrepreneur

- Website: https://sohaggain.com
- GitHub: YOUR_GITHUB_URL
- LinkedIn: YOUR_LINKEDIN_URL

## License

MIT License — see [`LICENSE`](LICENSE). Chosen to make the codebase freely reusable and modifiable for portfolio, learning, and commercial purposes with attribution, while carrying no warranty.
