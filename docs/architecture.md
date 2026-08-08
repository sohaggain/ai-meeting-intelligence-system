# Architecture

## Overview

The system is a single FastAPI service backed by PostgreSQL. It is intentionally NOT built as an autonomous multi-step agent — the control flow (`src/services/pipeline.py`) is plain, deterministic Python. The only AI call in the entire system is one Claude request per meeting, scoped strictly to extraction.

## Components

| Component | Responsibility |
|---|---|
| `routers/webhooks.py` | Receives and verifies Zoom + Slack webhook events |
| `routers/meetings.py` | Manual transcript upload, meeting retrieval |
| `routers/approvals.py` | Programmatic approve/reject (alternative to Slack buttons) |
| `services/ai_processor.py` | The only module allowed to call Claude; validates output |
| `services/transcription.py` | VTT parsing (Zoom) + Whisper fallback (uploaded audio) |
| `services/notion_service.py` | Creates Notion summary pages |
| `services/task_adapters/*` | Jira/Asana adapters behind a common interface |
| `services/slack_service.py` | Approval requests + notifications |
| `services/pipeline.py` | Orchestrates the above deterministically |
| `models.py` | SQLAlchemy ORM: Meeting, ActionItem, ApprovalRequest, ProcessingLog |

## Why this shape

- **LLM scope containment**: Claude is a pure function — transcript in, structured JSON out. It cannot trigger writes to any external system directly.
- **Fail-safe defaults**: any AI failure or low-confidence result routes to `needs_review` rather than propagating uncertain output into Notion/Jira/Slack.
- **Idempotency**: content-hash dedup at the meeting level, item-hash dedup at the action-item level, so webhook redelivery or manual retries never duplicate side effects.
- **Independent failure modes**: each integration step is wrapped and logged independently; a Notion outage does not prevent the Slack approval request from going out.
- **Human-in-the-loop**: the one genuinely consequential, hard-to-reverse action (creating tickets in Jira/Asana) requires explicit human approval.

## Sequence: happy path

```mermaid
sequenceDiagram
    participant Zoom
    participant API as FastAPI
    participant Claude
    participant Notion
    participant Slack
    participant Human
    participant Jira

    Zoom->>API: recording.completed webhook (signed)
    API->>API: verify signature, dedup by content_hash
    API->>Claude: transcript (extraction only)
    Claude-->>API: structured JSON (validated as MeetingAnalysis)
    API->>Notion: create summary page
    API->>Slack: approval request (Approve/Reject)
    Human->>Slack: click Approve
    Slack->>API: interaction webhook (signed)
    API->>Jira: create task per action item (idempotent)
    API->>Slack: completion notification
```
